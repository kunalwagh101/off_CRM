from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import re
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Any, Iterable, Iterator, Sequence

from ..campaigns import DEFAULT_KIND, assert_kind, assert_runnable, coerce_kind, kind_spec
from ..db import (
    Database,
    DatabaseBusy,
    DatabaseError,
    DatabaseUnavailable,
    is_postgres_url,
    open_database,
)
from ..db.schema import ensure_schema
from .models import (
    ContactInput,
    DraftContent,
    IncomingMessage,
    SendResult,
    clean_text,
    normalize_email,
    parse_datetime,
    to_utc_iso,
)
from .schema import CRM_TABLES, POST_MIGRATION_SQL, SCHEMA_SQL, SCHEMA_VERSION, _RELATIONSHIP_SCHEMA, _PIPELINE_LINK_SCHEMA, _EMAIL_WORKER_PROGRESS_SCHEMA

#: PostgreSQL's advisory lock for a CRM transaction asked for as `immediate`:
#: one writer at a time across processes, as `BEGIN IMMEDIATE` is on SQLite —
#: the web app and the email worker both claim delivery jobs (DD-72). Next to
#: `db/schema.py`'s 7_103_206_301, never equal to it.
_CRM_WRITE_LOCK = 7_103_206_302

#: How long a CRM transaction on PostgreSQL waits for a lock, as SQLite's
#: `busy_timeout = 5000` does.
_LOCK_WAIT_SECONDS = 5

#: A path part that is a URL's scheme: "postgresql:" is what `Path` leaves of
#: "postgresql://", folding the double slash (D-217). Two letters or more, so a
#: Windows drive ("C:") is never one; the whole part, so "crm 10:30" is not.
_SCHEME_PART = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]+:$")


def names_a_url(target: object) -> bool:
    """Whether `target` is a URL rather than a file, even after `Path` has
    folded its "://" — the one rule for what the CRM may open as a file."""
    return "://" in str(target) or any(_SCHEME_PART.match(part) for part in Path(str(target)).parts)


def _postgres_baseline(database: Database) -> None:
    # The whole schema as SQLite has it at version 9, in one step: no
    # PostgreSQL CRM is older than this, so there is no legacy shape to mend.
    # No FTS5 table — expert search takes the store's plain path there.
    database.executescript(SCHEMA_SQL)
    database.executescript(POST_MIGRATION_SQL)


#: The PostgreSQL CRM's schema steps, oldest first; see `schema.SCHEMA_VERSION`.
def _postgres_relationships(database: Database) -> None:
    # Additive step for existing PostgreSQL CRM installations. Fresh installs
    # already get these IF NOT EXISTS tables from the baseline SQL.
    database.executescript(_RELATIONSHIP_SCHEMA)


def _postgres_pipeline_links(database: Database) -> None:
    # Version-three additive migration; no new column on existing tables.
    database.executescript(_PIPELINE_LINK_SCHEMA)


def _postgres_worker_progress(database: Database) -> None:
    database.executescript(_EMAIL_WORKER_PROGRESS_SCHEMA)


_POSTGRES_STEPS = (
    _postgres_baseline, _postgres_relationships, _postgres_pipeline_links, _postgres_worker_progress,
)


class GuardedConnection:
    """A `sqlite3.Connection` that will not let two threads overlap on it.  `S-06.02.09`

    `check_same_thread=False` hands one connection to every thread and FastAPI
    runs most of its handlers in a threadpool, so concurrent access is the
    normal case rather than an edge one.

    `transaction()` was given a lock on 2026-09-08 and that removed the proven
    data loss between two transactions. It left a second hazard untouched: a
    **bare** statement, run outside any transaction, joins whatever transaction
    another thread happens to have open — and is then committed or rolled back
    with work it has nothing to do with. Demonstrated with two threads:

        thread A   BEGIN, INSERT 'holder', ... raise  -> ROLLBACK
        thread B   INSERT 'bystander'                 -> reported success
        surviving rows: []

    B's write was destroyed by A's failure. B was told it succeeded.

    Rather than migrate 155 call sites onto a new method, the object they all
    reach through is replaced. Every call site keeps its shape and becomes safe
    at once, which is both the smaller change and the one with nowhere left to
    forget. `db/connection.py` already guards its own methods this way; this
    module predates it.

    **What the lock does not cover, stated plainly.** It is held for the
    duration of each call, so a whole statement — every write — completes inside
    it. It is released before rows are fetched from a returned cursor, so a
    long `SELECT` iterated lazily can still span another thread's transaction.
    That is a read seeing in-flight state on a connection that has always shared
    one transaction context, not a lost write, and closing it would mean
    materialising every result set. The write hazard is the one that costs data.
    """

    __slots__ = ("_raw", "_lock")

    def __init__(self, raw: sqlite3.Connection, lock: "threading.RLock") -> None:
        object.__setattr__(self, "_raw", raw)
        object.__setattr__(self, "_lock", lock)

    # ── the statement surface, each one serialised ──────────────────────────

    def execute(self, sql: str, parameters: Any = (), /) -> sqlite3.Cursor:
        with self._lock:
            return self._raw.execute(sql, parameters)

    def executemany(self, sql: str, parameters: Any, /) -> sqlite3.Cursor:
        with self._lock:
            return self._raw.executemany(sql, parameters)

    def executescript(self, script: str, /) -> sqlite3.Cursor:
        with self._lock:
            return self._raw.executescript(script)

    def cursor(self, *args: Any, **kwargs: Any) -> sqlite3.Cursor:
        with self._lock:
            return self._raw.cursor(*args, **kwargs)

    def commit(self) -> None:
        with self._lock:
            self._raw.commit()

    def rollback(self) -> None:
        with self._lock:
            self._raw.rollback()

    def backup(self, target: Any, **kwargs: Any) -> None:
        with self._lock:
            self._raw.backup(getattr(target, "_raw", target), **kwargs)

    def close(self) -> None:
        with self._lock:
            self._raw.close()

    @property
    def raw(self) -> sqlite3.Connection:
        """The unguarded connection, for the few places that need the real type.

        Named rather than reachable by accident: anything using this is opting
        out of the guarantee above and should say why.
        """
        return self._raw

    # ── everything else forwards ────────────────────────────────────────────

    def __getattr__(self, name: str) -> Any:
        # Attributes such as `row_factory`, `total_changes` and `in_transaction`.
        # Reading one is a single interpreter-level access and needs no lock;
        # every method that *runs* a statement is named explicitly above, so
        # nothing that mutates the database arrives here.
        return getattr(object.__getattribute__(self, "_raw"), name)

    def __setattr__(self, name: str, value: Any) -> None:
        setattr(object.__getattribute__(self, "_raw"), name, value)


def validate_template_fields(item: dict[str, Any]) -> None:
    required = {"id", "name", "stage", "variant_id", "subject_template", "body_template"}
    missing = sorted(field for field in required if not clean_text(item.get(field)))
    if missing:
        raise ValueError("Template is missing: " + ", ".join(missing))


class OutreachStore:
    """The CRM: a SQLite file on the machine, or a PostgreSQL database that
    outlives it (`S-06.03.03`). The SQL is the same for both; only opening,
    transactions and the schema's first creation know which one this is."""

    def __init__(self, path: Path | str, *, namespace: str | None = None):
        if namespace is not None and not is_postgres_url(path):
            raise DatabaseError("A SQLite workspace uses its own file; a SQL namespace is invalid")
        self.namespace = namespace
        self.database: Database | None = None
        # What was opened, as the other stores name it: readiness probes a
        # store by its `target` (`api/production_runtime.py`). It may carry a
        # password; nothing prints it.
        self.target = str(path)
        if is_postgres_url(path):
            self.backend = "postgres"
            self._write_lock = threading.RLock()
            self.fts_enabled = False
            self.path: Path | None = None
            # `PostgresDatabase` already has the surface the CRM's callers use —
            # `execute` with `?`, rows read by name, `executescript`, `close` —
            # and holds its own lock across a whole transaction, so a bare
            # statement from another thread waits instead of joining one.
            self.database = open_database(str(path), namespace=namespace) if namespace is not None else open_database(str(path))
            self.connection = self.database
            self.integrity_error: type[BaseException] = self.database.integrity_error
            return
        if names_a_url(path):
            # It used to become a SQLite file named after the URL, password and
            # all — in the working folder, or under the data folder when it came
            # through `OFFSETX_OUTREACH_DB` — and the CRM looked saved (D-217).
            # Not repeated here: it may carry a password.
            raise DatabaseError(
                "The CRM's database must be a SQLite file path or a postgresql:// URL. "
                "The one given is neither, so nothing was opened or created."
            )
        self.backend = "sqlite"
        self.integrity_error = sqlite3.IntegrityError
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # `check_same_thread=False` hands one connection to every thread, and
        # FastAPI runs most of its handlers in a threadpool — so two requests
        # really do arrive on this object at once. `sqlite3.threadsafety` is 3,
        # which serialises one *statement*; it does nothing for a transaction
        # made of several, nor for a bare statement joining somebody else's.
        # The lock is what makes both safe; see `GuardedConnection`.
        self._write_lock = threading.RLock()
        self._savepoint = 0
        # `isolation_level=None` is autocommit, and it is the root of the bug
        # this guard exists for. Python's default silently opens a transaction
        # before any DML and leaves it open, so a bare INSERT was never bare —
        # it began a transaction that the next thread's BEGIN then collided
        # with ("cannot start a transaction within a transaction"), and whose
        # fate a later COMMIT or ROLLBACK decided.
        #
        # `db/connection.py` already opens this way and says the stores were
        # written against it: they open an explicit transaction when they need
        # one and otherwise expect a statement to be durable when it returns.
        # The Postgres backend has always behaved that way. SQLite was the odd
        # one out, and that difference was a silent data-loss bug on one backend
        # and not the other.
        self.connection = GuardedConnection(
            sqlite3.connect(self.path, check_same_thread=False, isolation_level=None),
            self._write_lock,
        )
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA journal_mode = WAL")
        self.connection.execute("PRAGMA synchronous = NORMAL")
        self.connection.execute("PRAGMA busy_timeout = 5000")
        self.fts_enabled = False

    def __enter__(self) -> "OutreachStore":
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def close(self) -> None:
        self.connection.close()

    @contextmanager
    def transaction(self, *, immediate: bool = False) -> Iterator[Any]:
        """One writer at a time, for the whole transaction rather than per statement.

        **The lock is the correctness, not an optimisation.** Without it two
        threads sharing this connection interleave their transactions, and the
        failure is not an exception you notice — it is silent loss. Reproduced
        with two threads writing forty rows each: one raised *"cannot start a
        transaction within a transaction"*, and **forty of the eighty rows were
        gone**, because the second thread's `commit()` and `rollback()` acted on
        the first thread's open transaction.

        `BEGIN IMMEDIATE` protects this database from other *processes* — it
        takes SQLite's file lock. It cannot protect a connection from itself.

        Reentrant because a few call sites open a transaction inside code that
        already holds one; with a plain `Lock` those would deadlock instead of
        proceeding, which trades silent loss for a silent hang.

        `db/connection.py` already does exactly this. This module predates it
        and never got the same treatment.

        On PostgreSQL, `PostgresDatabase.transaction` does all of it: a nested
        call is a savepoint, and its lock holds bare statements back. What
        `BEGIN IMMEDIATE` adds on SQLite — other processes wait — is an advisory
        lock there (DD-72).
        """
        if self.database is not None:
            with self._write_lock, self.database.transaction():
                # SQLite's busy_timeout, here: a lock wait ends after 5 s. It
                # waited for ever, holding the store's lock, so every other
                # request queued behind one stuck writer (review finding 3).
                self.database.execute(f"SET LOCAL lock_timeout = '{_LOCK_WAIT_SECONDS}s'")
                if immediate:
                    try:
                        self.database.execute("SELECT pg_advisory_xact_lock(?)", [_CRM_WRITE_LOCK])
                    except DatabaseUnavailable as exc:
                        # SQLSTATE 55P03, lock_not_available: PostgreSQL's
                        # stable name for it, not the driver's class name.
                        if getattr(exc.__cause__, "sqlstate", None) != "55P03":
                            raise
                        # Not "stopped answering": it answered, and was busy.
                        raise DatabaseBusy(
                            f"The CRM is busy: another writer held it for {_LOCK_WAIT_SECONDS} "
                            "seconds. Nothing was changed; try again."
                        ) from None
                yield self.connection
            return
        with self._write_lock:
            # "Reentrant" above was true of the lock and false of SQLite: a
            # second BEGIN inside an open transaction raised "cannot start a
            # transaction within a transaction" (D-117). A nested call is a
            # savepoint, so an inner failure undoes only the inner work and the
            # outer transaction keeps ownership until it commits.
            nested = self.connection.in_transaction
            self._savepoint += 1
            name = f"offcrm_{self._savepoint}"
            self.connection.execute(
                f"SAVEPOINT {name}" if nested else "BEGIN IMMEDIATE" if immediate else "BEGIN"
            )
            try:
                yield self.connection
                self.connection.execute(f"RELEASE SAVEPOINT {name}" if nested else "COMMIT")
            except BaseException:
                if self.connection.in_transaction:
                    self.connection.execute(
                        f"ROLLBACK TO SAVEPOINT {name}" if nested else "ROLLBACK"
                    )
                    if nested:
                        self.connection.execute(f"RELEASE SAVEPOINT {name}")
                raise

    def initialize(self) -> None:
        if self.database is not None:
            # Versioned and locked, so two instances starting together cannot
            # both create it, and a database moved between hosts is upgraded
            # from where it is (`db/schema.py`).
            ensure_schema(self.database, "crm", _POSTGRES_STEPS)
            return
        self.connection.executescript(SCHEMA_SQL)
        self._migrate_legacy_schema()
        self.connection.executescript(POST_MIGRATION_SQL)
        try:
            self.connection.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS expert_chunks_fts USING fts5(
                    chunk_id UNINDEXED,
                    document_name,
                    expert_name,
                    content,
                    tags
                )
                """
            )
            self.fts_enabled = True
        except sqlite3.OperationalError:
            self.fts_enabled = False
        self.connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        self.connection.commit()
        if not self.fts_enabled:
            self.fts_enabled = self._table_exists("expert_chunks_fts")

    def _migrate_legacy_schema(self) -> None:
        additions = {
            "contacts": {
                "recipient_timezone": "TEXT NOT NULL DEFAULT ''",
                "outcome_label": "TEXT NOT NULL DEFAULT ''",
            },
            "campaigns": {
                # Every row written before this column existed is an email
                # campaign, because nothing else existed. The column default
                # backfills them correctly with no data migration to get wrong.
                "kind": "TEXT NOT NULL DEFAULT 'email'",
                "send_window_start": "TEXT NOT NULL DEFAULT '00:00'",
                "send_window_end": "TEXT NOT NULL DEFAULT '00:00'",
                "send_weekdays_json": "TEXT NOT NULL DEFAULT '[0, 1, 2, 3, 4, 5, 6]'",
                "experiment_hypothesis": "TEXT NOT NULL DEFAULT ''",
                "experiment_metric": "TEXT NOT NULL DEFAULT 'reply_rate'",
                "experiment_min_sample": "INTEGER NOT NULL DEFAULT 40",
                "control_variant": "TEXT NOT NULL DEFAULT 'A'",
            },
            "campaign_contacts": {
                "checkbox": "INTEGER NOT NULL DEFAULT 0",
            },
            "drafts": {
                "sending_started_at": "TEXT",
                "send_error": "TEXT NOT NULL DEFAULT ''",
                "revision": "INTEGER NOT NULL DEFAULT 1",
                "scheduled_at": "TEXT",
                "generation_meta_json": "TEXT NOT NULL DEFAULT '{}'",
            },
            "messages": {
                "idempotency_key": "TEXT NOT NULL DEFAULT ''",
                "variant_id": "TEXT NOT NULL DEFAULT ''",
                "template_id": "TEXT NOT NULL DEFAULT ''",
                "draft_revision": "INTEGER NOT NULL DEFAULT 0",
                "ai_provider_profile_id": "TEXT NOT NULL DEFAULT ''",
            },
            "email_templates": {
                "provenance_json": "TEXT NOT NULL DEFAULT '{}'",
                "version_no": "INTEGER NOT NULL DEFAULT 1",
            },
            "expert_chunks": {
                "source_url": "TEXT NOT NULL DEFAULT ''",
                "source_type": "TEXT NOT NULL DEFAULT 'notes'",
                "rights_basis": "TEXT NOT NULL DEFAULT 'user_provided'",
            },
            "discovery_runs": {
                "objective_prompt": "TEXT NOT NULL DEFAULT ''",
                "plan_json": "TEXT NOT NULL DEFAULT '{}'",
                "target_count": "INTEGER NOT NULL DEFAULT 100",
            },
        }
        for table, columns in additions.items():
            if not self._table_exists(table):
                continue
            existing = {
                str(row["name"])
                for row in self.connection.execute(f"PRAGMA table_info({table})").fetchall()
            }
            for name, definition in columns.items():
                if name not in existing:
                    self.connection.execute(
                        f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
                    )

    def table_counts(self) -> dict[str, int]:
        """Rows in every CRM table, by name — what a copy must reconcile."""
        return {
            table: int(self.connection.execute(f"SELECT COUNT(*) AS count FROM {table}").fetchone()["count"])
            for table in sorted(CRM_TABLES)
        }

    def _table_exists(self, name: str) -> bool:
        row = self.connection.execute(
            "SELECT 1 FROM sqlite_master WHERE name = ? LIMIT 1", (name,)
        ).fetchone()
        return row is not None

    def _row(self, query: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
        # D-314: GuardedConnection locks execute(), but releases its lock
        # before fetchone(). A concurrent write/read may then invalidate or
        # alter the active SQLite cursor before a 201 response materialises.
        # Keep statement, fetch and row copying in one reentrant lock scope.
        with self._write_lock:
            row = self.connection.execute(query, tuple(params)).fetchone()
            return dict(row) if row else None

    def _rows(self, query: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self._write_lock:
            return [dict(row) for row in self.connection.execute(query, tuple(params)).fetchall()]

    @staticmethod
    def _like(value: str) -> str:
        escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return f"%{escaped}%"

    # Contacts and campaign membership

    def upsert_contact(self, contact: ContactInput) -> str:
        contact = contact.normalized()
        now = to_utc_iso()
        existing = None
        if contact.email:
            existing = self._row(
                "SELECT * FROM contacts WHERE lower(email) = ?", (contact.email,)
            )
        if not existing and contact.linkedin_url:
            existing = self._row(
                "SELECT * FROM contacts WHERE lower(rtrim(linkedin_url, '/')) = ?",
                (contact.linkedin_url.lower().split("?", 1)[0].rstrip("/"),),
            )
        if not existing:
            existing = self._row(
                "SELECT * FROM contacts WHERE identity_key = ?", (contact.identity_key,)
            )

        fields = {
            "full_name": contact.full_name,
            "first_name": contact.first_name,
            "last_name": contact.last_name,
            "email": contact.email,
            "company": contact.company,
            "title": contact.title,
            "category": contact.category,
            "route": contact.route,
            "linkedin_url": contact.linkedin_url,
            "public_hook": contact.public_hook,
            "hook_source": contact.hook_source,
            "hook_date": contact.hook_date,
            "tension": contact.tension,
            "identity_line": contact.identity_line,
            "contribution": contact.contribution,
            "questions_json": json.dumps(contact.questions, ensure_ascii=False),
            "notes": contact.notes,
            "source_ref": contact.source_ref,
            "source_json": json.dumps(contact.source_data, ensure_ascii=False, default=str),
            "recipient_timezone": contact.recipient_timezone,
            "outcome_label": contact.outcome_label,
        }
        if existing:
            contact_id = str(existing["id"])
            merged = {
                key: value if value not in ("", "[]", "{}") else existing.get(key, "")
                for key, value in fields.items()
            }
            assignments = ", ".join(f"{key} = ?" for key in merged)
            with self.transaction() as conn:
                conn.execute(
                    f"UPDATE contacts SET {assignments}, updated_at = ? WHERE id = ?",
                    (*merged.values(), now, contact_id),
                )
            return contact_id

        if not contact.full_name:
            raise ValueError("Contact full_name is required")
        contact_id = str(uuid.uuid4())
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO contacts (
                    id, identity_key, full_name, first_name, last_name, email, company,
                    title, category, route, linkedin_url, public_hook, hook_source,
                    hook_date, tension, identity_line, contribution, questions_json,
                    notes, source_ref, source_json, recipient_timezone, outcome_label,
                    created_at, updated_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                (contact_id, contact.identity_key, *fields.values(), now, now),
            )
        return contact_id

    def get_contact(self, contact_id: str) -> dict[str, Any] | None:
        return self._row("SELECT * FROM contacts WHERE id = ?", (contact_id,))

    @staticmethod
    def _check_timezone(value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
            raise ValueError("Enter a valid IANA timezone such as Asia/Kolkata") from exc
        return value

    def create_campaign(
        self,
        *,
        name: str,
        daily_send_limit: int,
        kind: str = DEFAULT_KIND,
        timezone_name: str = "Asia/Kolkata",
        followup1_working_days: int = 4,
        followup2_working_days: int = 6,
        approval_mode: str = "each_message",
        variants: Iterable[str] = ("A", "B"),
        send_window_start: str = "00:00",
        send_window_end: str = "00:00",
        send_weekdays: Iterable[int] = (0, 1, 2, 3, 4, 5, 6),
        experiment_hypothesis: str = "",
        experiment_metric: str = "reply_rate",
        experiment_min_sample: int = 40,
        control_variant: str = "A",
        initial_status: str = "active",
    ) -> str:
        # Before anything else: a kind nothing can run must not reach the table.
        # A row that looks alive in a list, has contacts attached and never
        # sends is a worse outcome than a refusal at creation.
        spec = assert_runnable(kind)
        timezone_name = self._check_timezone(timezone_name)
        if initial_status not in {"active", "paused"}:
            raise ValueError("New campaigns must begin active or paused")
        if daily_send_limit <= 0:
            raise ValueError("daily_send_limit must be positive")
        if approval_mode not in {"each_message", "whole_sequence"}:
            raise ValueError("approval_mode must be each_message or whole_sequence")
        if followup1_working_days < 1 or followup2_working_days < 1:
            raise ValueError("follow-up working days must be positive")
        normalized_variants = [clean_text(item) for item in variants if clean_text(item)]
        normalized_variants = list(dict.fromkeys(normalized_variants)) or ["A"]
        weekdays = sorted({int(day) for day in send_weekdays})
        if not weekdays or any(day < 0 or day > 6 for day in weekdays):
            raise ValueError("send_weekdays must contain values from 0 to 6")
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", send_window_start):
            raise ValueError("send_window_start must use HH:MM")
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", send_window_end):
            raise ValueError("send_window_end must use HH:MM")
        if control_variant not in normalized_variants:
            raise ValueError("control_variant must be one of the campaign variants")
        campaign_id = str(uuid.uuid4())
        now = to_utc_iso()
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO campaigns (
                    id, name, kind, daily_send_limit, timezone, followup1_working_days,
                    followup2_working_days, approval_mode, variants_json,
                    status, send_window_start, send_window_end, send_weekdays_json,
                    experiment_hypothesis, experiment_metric, experiment_min_sample,
                    control_variant, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    campaign_id,
                    clean_text(name),
                    spec.id,
                    daily_send_limit,
                    timezone_name,
                    followup1_working_days,
                    followup2_working_days,
                    approval_mode,
                    json.dumps(normalized_variants),
                    initial_status,
                    send_window_start,
                    send_window_end,
                    json.dumps(weekdays),
                    clean_text(experiment_hypothesis),
                    experiment_metric,
                    max(10, int(experiment_min_sample)),
                    control_variant,
                    now,
                    now,
                ),
            )
        self.add_event(campaign_id, "campaign_created", {"name": name, "kind": spec.id, "status": initial_status})
        return campaign_id

    def clone_campaign_settings(self, source_id: str, *, name: str) -> dict[str, Any]:
        """Reuse campaign configuration, never its contacts, drafts or messages.

        A clone must begin paused within the creation transaction: creating an
        active clone then immediately pausing it would leave an auto-send race.
        """
        source = self.get_campaign(source_id)
        clean_name = clean_text(name)
        if not clean_name or len(clean_name) > 120:
            raise ValueError("Campaign name must be 1–120 characters")
        with self.transaction():
            new_id = self.create_campaign(
                name=clean_name,
                kind=str(source["kind"]),
                daily_send_limit=int(source["daily_send_limit"]),
                timezone_name=str(source["timezone"]),
                followup1_working_days=int(source["followup1_working_days"]),
                followup2_working_days=int(source["followup2_working_days"]),
                approval_mode=str(source["approval_mode"]),
                variants=list(source["variants"]),
                send_window_start=str(source["send_window_start"]),
                send_window_end=str(source["send_window_end"]),
                send_weekdays=list(source["send_weekdays"]),
                experiment_hypothesis=str(source["experiment_hypothesis"]),
                experiment_metric=str(source["experiment_metric"]),
                experiment_min_sample=int(source["experiment_min_sample"]),
                control_variant=str(source["control_variant"]),
                initial_status="paused",
            )
            self.add_event(new_id, "campaign_cloned_settings", {"source_campaign_id": source_id})
        return self.get_campaign(new_id)

    def get_campaign(self, campaign_id: str) -> dict[str, Any]:
        row = self._row("SELECT * FROM campaigns WHERE id = ?", (campaign_id,))
        if not row:
            raise KeyError(f"Campaign not found: {campaign_id}")
        return self._decode_campaign(row)

    @staticmethod
    def _decode_campaign(row: dict[str, Any]) -> dict[str, Any]:
        """Normalise a campaign row, including the kind.

        ``coerce_kind`` fills in ``email`` for rows that predate the column and
        raises for a value that is present and unrecognised. Quietly calling an
        unknown kind ``email`` would hand it to the mail sender, which is the one
        outcome adding this column has to avoid.
        """
        row["variants"] = json.loads(row.get("variants_json") or "[]")
        row["send_weekdays"] = json.loads(row.get("send_weekdays_json") or "[]")
        row["kind"] = coerce_kind(row.get("kind"))
        return row

    def list_campaigns(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        status: str = "",
        search: str = "",
        kind: str = "",
    ) -> tuple[list[dict[str, Any]], int]:
        where: list[str] = []
        params: list[Any] = []
        if kind:
            where.append("c.kind = ?")
            params.append(kind_spec(kind).id)
        if status:
            where.append("c.status = ?")
            params.append(status)
        if search:
            where.append("lower(c.name) LIKE lower(?) ESCAPE '\\'")
            params.append(self._like(search))
        clause = " WHERE " + " AND ".join(where) if where else ""
        total_row = self.connection.execute(
            f"SELECT COUNT(*) AS count FROM campaigns c{clause}", params
        ).fetchone()
        rows = self._rows(
            f"""
            SELECT c.*,
                   (SELECT COUNT(*) FROM campaign_contacts cc
                    WHERE cc.campaign_id = c.id) AS contact_count,
                   (SELECT COUNT(*) FROM campaign_contacts cc
                    WHERE cc.campaign_id = c.id AND cc.status = 'replied') AS replied_count,
                   (SELECT COUNT(*) FROM messages m
                    JOIN campaign_contacts cc ON cc.id = m.campaign_contact_id
                    WHERE cc.campaign_id = c.id AND m.direction = 'outbound') AS sent_count
            FROM campaigns c
            {clause}
            ORDER BY c.updated_at DESC
            LIMIT ? OFFSET ?
            """,
            (*params, limit, offset),
        )
        for row in rows:
            self._decode_campaign(row)
            row["contact_count"] = int(row.get("contact_count") or 0)
            row["replied_count"] = int(row.get("replied_count") or 0)
            row["sent_count"] = int(row.get("sent_count") or 0)
        return rows, int(total_row["count"] if total_row else 0)

    def update_campaign(self, campaign_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        changes = dict(changes)
        if "kind" in changes:
            # Refused rather than dropped by the allowlist below. A campaign's
            # kind decides which runner owns it, and its contacts, drafts and
            # messages were all made under that assumption; converting one in
            # place would leave email drafts attached to an image campaign.
            raise ValueError(
                "A campaign's kind cannot be changed after it is created. "
                "Create a new campaign of the kind you want."
            )
        if "timezone" in changes and changes["timezone"] is not None:
            self._check_timezone(str(changes["timezone"]))
        if "send_weekdays" in changes:
            weekdays = sorted({int(day) for day in changes.pop("send_weekdays")})
            if not weekdays or any(day < 0 or day > 6 for day in weekdays):
                raise ValueError("send_weekdays must contain values from 0 to 6")
            changes["send_weekdays_json"] = json.dumps(weekdays)
        allowed = {
            "name",
            "daily_send_limit",
            "timezone",
            "followup1_working_days",
            "followup2_working_days",
            "approval_mode",
            "status",
            "send_window_start",
            "send_window_end",
            "send_weekdays_json",
            "experiment_hypothesis",
            "experiment_metric",
            "experiment_min_sample",
            "control_variant",
        }
        values = {key: value for key, value in changes.items() if key in allowed and value is not None}
        if not values:
            return self.get_campaign(campaign_id)
        if "status" in values and values["status"] not in {"active", "paused", "archived"}:
            raise ValueError("Invalid campaign status")
        if "approval_mode" in values and values["approval_mode"] not in {
            "each_message",
            "whole_sequence",
        }:
            raise ValueError("Invalid approval mode")
        if "daily_send_limit" in values and int(values["daily_send_limit"]) <= 0:
            raise ValueError("daily_send_limit must be positive")
        for field in ("send_window_start", "send_window_end"):
            if field in values and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", str(values[field])):
                raise ValueError(f"{field} must use HH:MM")
        if "experiment_min_sample" in values and int(values["experiment_min_sample"]) < 10:
            raise ValueError("experiment_min_sample must be at least 10")
        if "control_variant" in values:
            campaign = self.get_campaign(campaign_id)
            if values["control_variant"] not in campaign["variants"]:
                raise ValueError("control_variant must be one of the campaign variants")
        assignments = ", ".join(f"{key} = ?" for key in values)
        with self.transaction() as conn:
            cursor = conn.execute(
                f"UPDATE campaigns SET {assignments}, updated_at = ? WHERE id = ?",
                (*values.values(), to_utc_iso(), campaign_id),
            )
            if cursor.rowcount != 1:
                raise KeyError(f"Campaign not found: {campaign_id}")
        self.add_event(campaign_id, "campaign_updated", values)
        return self.get_campaign(campaign_id)

    def add_contact_to_campaign(self, campaign_id: str, contact_id: str) -> tuple[str, bool]:
        campaign = self.get_campaign(campaign_id)
        variants = campaign["variants"] or ["A"]
        bucket = int(
            hashlib.sha256(f"{campaign_id}:{contact_id}".encode()).hexdigest()[:12], 16
        )
        variant_id = str(variants[bucket % len(variants)])
        existing = self._row(
            "SELECT id FROM campaign_contacts WHERE campaign_id = ? AND contact_id = ?",
            (campaign_id, contact_id),
        )
        if existing:
            return str(existing["id"]), False
        row_id = str(uuid.uuid4())
        now = to_utc_iso()
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO campaign_contacts (
                    id, campaign_id, contact_id, variant_id, status,
                    next_action_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'new', ?, ?, ?)
                """,
                (row_id, campaign_id, contact_id, variant_id, now, now, now),
            )
        return row_id, True

    def create_manual_campaign_contact(self, campaign_id: str, contact: ContactInput) -> dict[str, Any]:
        """Link an existing email without overwriting its shared global profile.

        An explicit manual entry never creates a sendable draft or authorises a
        provider. Serialize the lookup/create/link so two callers cannot attach
        duplicate memberships after reading the same missing email.
        """
        contact = contact.normalized()
        if not contact.full_name or not contact.email or "@" not in contact.email:
            raise ValueError("A name and email are required")
        with self.transaction(immediate=True):
            assert_kind(self.get_campaign(campaign_id), "email", action="adding manual contacts")
            existing = self._row(
                "SELECT id FROM contacts WHERE lower(email) = ?",
                (contact.email,),
            )
            contact_id = str(existing["id"]) if existing else self.upsert_contact(contact)
            membership_id, added = self.add_contact_to_campaign(campaign_id, contact_id)
            if added:
                self.add_event(
                    campaign_id, "contact_added_manually",
                    {"reused_contact": bool(existing)},
                    campaign_contact_id=membership_id,
                )
            row = self.get_campaign_contact(campaign_id, membership_id)
            row["added"] = added
            row["reused_contact"] = bool(existing)
            return row

    def bulk_update_campaign_contacts(
        self, campaign_id: str, contact_ids: Sequence[str], action: str,
    ) -> dict[str, int | str]:
        """Atomic batch controls; 'stop' is never an implicit resume or send."""
        if action not in {"mark", "unmark", "stop"}:
            raise ValueError("Unknown contact action")
        ids = list(contact_ids)
        if not 1 <= len(ids) <= 100 or len(ids) != len(set(ids)) or any(not cid for cid in ids):
            raise ValueError("Choose 1 to 100 distinct campaign contact IDs")
        slots = ",".join("?" for _ in ids)
        with self.transaction(immediate=True) as conn:
            assert_kind(self.get_campaign(campaign_id), "email", action="updating outreach contacts")
            rows = self._rows(
                f"SELECT id, status, checkbox FROM campaign_contacts WHERE campaign_id = ? AND id IN ({slots})",
                (campaign_id, *ids),
            )
            if len(rows) != len(ids):
                raise KeyError("One or more contacts do not belong to the selected campaign")
            now = to_utc_iso()
            changed = 0
            for row in rows:
                old_status = str(row["status"])
                old_mark = bool(row["checkbox"])
                if action == "stop":
                    if old_status in {"replied", "completed", "stopped"}:
                        continue
                    conn.execute(
                        """UPDATE campaign_contacts
                           SET status = 'stopped', next_action_at = NULL, updated_at = ?
                           WHERE campaign_id = ? AND id = ?""",
                        (now, campaign_id, row["id"]),
                    )
                else:
                    new_mark = action == "mark"
                    if old_mark == new_mark:
                        continue
                    conn.execute(
                        """UPDATE campaign_contacts SET checkbox = ?, updated_at = ?
                           WHERE campaign_id = ? AND id = ?""",
                        (int(new_mark), now, campaign_id, row["id"]),
                    )
                changed += 1
            self.add_event(
                campaign_id, "contacts_bulk_updated",
                {"action": action, "requested": len(ids), "changed": changed},
            )
        return {"action": action, "requested": len(ids), "changed": changed}

    def get_campaign_contact(self, campaign_id: str, campaign_contact_id: str) -> dict[str, Any]:
        row = self._row(
            """
            SELECT cc.*, c.full_name, c.first_name, c.last_name, c.email, c.company,
                   c.title, c.category, c.route, c.linkedin_url, c.public_hook,
                   c.hook_source, c.hook_date, c.tension, c.identity_line,
                   c.contribution, c.questions_json, c.notes AS contact_notes, c.source_ref
                   , c.recipient_timezone, c.outcome_label
            FROM campaign_contacts cc
            JOIN contacts c ON c.id = cc.contact_id
            WHERE cc.campaign_id = ? AND cc.id = ?
            """,
            (campaign_id, campaign_contact_id),
        )
        if not row:
            raise KeyError(f"Campaign contact not found: {campaign_contact_id}")
        row["notes"] = row.pop("contact_notes", "")
        return row

    def list_campaign_contacts(
        self,
        campaign_id: str,
        *,
        limit: int = 100,
        offset: int = 0,
        search: str = "",
        status: str = "",
        category: str = "",
        variant_id: str = "",
        selected_only: bool = False,
    ) -> tuple[list[dict[str, Any]], int]:
        self.get_campaign(campaign_id)
        where = ["cc.campaign_id = ?"]
        params: list[Any] = [campaign_id]
        if search:
            value = self._like(search)
            where.append(
                "(lower(c.full_name) LIKE lower(?) ESCAPE '\\' OR lower(c.email) LIKE lower(?) ESCAPE '\\'"
                " OR lower(c.company) LIKE lower(?) ESCAPE '\\')"
            )
            params.extend([value, value, value])
        if status:
            where.append("cc.status = ?")
            params.append(status)
        if category:
            where.append("c.category = ?")
            params.append(category)
        if variant_id:
            where.append("cc.variant_id = ?")
            params.append(variant_id)
        if selected_only:
            where.append("cc.checkbox = 1")
        clause = " AND ".join(where)
        count_row = self.connection.execute(
            f"""
            SELECT COUNT(*) AS count FROM campaign_contacts cc
            JOIN contacts c ON c.id = cc.contact_id WHERE {clause}
            """,
            params,
        ).fetchone()
        rows = self._rows(
            f"""
            SELECT cc.*, c.full_name, c.first_name, c.last_name, c.email, c.company,
                   c.title, c.category, c.route, c.linkedin_url, c.public_hook,
                   c.hook_source, c.hook_date, c.tension, c.identity_line,
                   c.contribution, c.questions_json, c.notes AS contact_notes, c.source_ref,
                   c.recipient_timezone, c.outcome_label,
                   (SELECT COUNT(*) FROM messages m WHERE m.campaign_contact_id = cc.id AND m.direction = 'outbound') AS sent_count
            FROM campaign_contacts cc
            JOIN contacts c ON c.id = cc.contact_id
            WHERE {clause}
            ORDER BY c.full_name, c.email, cc.id
            LIMIT ? OFFSET ?
            """,
            (*params, limit, offset),
        )
        for row in rows:
            row["notes"] = row.pop("contact_notes", "")
            row["checkbox"] = bool(row.get("checkbox"))
            row["sent_count"] = int(row.get("sent_count") or 0)
        return rows, int(count_row["count"] if count_row else 0)

    def campaign_contact_facets(self, campaign_id: str) -> dict[str, list[str]]:
        """Only offer category and variant values present in this campaign."""
        self.get_campaign(campaign_id)
        rows = self._rows(
            """SELECT DISTINCT c.category, cc.variant_id FROM campaign_contacts cc
               JOIN contacts c ON c.id = cc.contact_id
               WHERE cc.campaign_id = ?""",
            (campaign_id,),
        )
        return {
            "categories": sorted({str(row["category"]) for row in rows if row.get("category")}),
            "variants": sorted({str(row["variant_id"]) for row in rows if row.get("variant_id")}),
        }

    def campaign_contacts(self, campaign_id: str) -> list[dict[str, Any]]:
        rows, _ = self.list_campaign_contacts(campaign_id, limit=100000)
        return rows

    def update_campaign_contact(
        self,
        campaign_id: str,
        campaign_contact_id: str,
        changes: dict[str, Any],
    ) -> dict[str, Any]:
        current = self.get_campaign_contact(campaign_id, campaign_contact_id)
        contact_fields = {
            "full_name",
            "first_name",
            "last_name",
            "email",
            "company",
            "title",
            "category",
            "route",
            "linkedin_url",
            "public_hook",
            "hook_source",
            "hook_date",
            "tension",
            "identity_line",
            "contribution",
            "notes",
            "recipient_timezone",
            "outcome_label",
        }
        membership_fields = {"checkbox", "poi_response", "meeting_transcript", "status"}
        contact_values = {
            key: clean_text(value) if key != "email" else normalize_email(value)
            for key, value in changes.items()
            if key in contact_fields and value is not None
        }
        membership_values = {
            key: int(bool(value)) if key == "checkbox" else clean_text(value)
            for key, value in changes.items()
            if key in membership_fields and value is not None
        }
        now = to_utc_iso()
        with self.transaction() as conn:
            if contact_values:
                assignments = ", ".join(f"{key} = ?" for key in contact_values)
                conn.execute(
                    f"UPDATE contacts SET {assignments}, updated_at = ? WHERE id = ?",
                    (*contact_values.values(), now, current["contact_id"]),
                )
            if membership_values:
                assignments = ", ".join(f"{key} = ?" for key in membership_values)
                conn.execute(
                    f"UPDATE campaign_contacts SET {assignments}, updated_at = ? WHERE id = ?",
                    (*membership_values.values(), now, campaign_contact_id),
                )
        self.add_event(
            campaign_id,
            "campaign_contact_updated",
            {"fields": sorted(set(contact_values) | set(membership_values))},
            campaign_contact_id=campaign_contact_id,
        )
        return self.get_campaign_contact(campaign_id, campaign_contact_id)

    # Draft lifecycle

    #: A draft in these states is part of a send, or its send outcome is
    #: still being reviewed. Regeneration never rewrites it (D-576).
    DRAFT_STATES_NEVER_REGENERATED = frozenset(
        {"queued", "sending", "sent", "send_failed_review", "cancelled_reply"}
    )

    def save_draft(
        self, campaign_contact_id: str, draft: DraftContent, *, replace_owner_work: bool = False
    ) -> tuple[str, str]:
        """Write a generated draft. Return its id and what happened to it.

        The outcome is "written", "kept" (an owner-edited or approved draft,
        left as it is unless `replace_owner_work`) or "in_flight" (queued,
        sending, sent, under send review, or changed while this ran). A bulk
        regeneration replaced every edit and approval, and rewrote drafts the
        email worker had already queued (D-576).
        """
        existing = self._row(
            "SELECT * FROM drafts WHERE campaign_contact_id = ? AND stage = ?",
            (campaign_contact_id, draft.stage),
        )
        now = to_utc_iso()
        if existing:
            draft_id = str(existing["id"])
            status = str(existing.get("approval_status") or "")
            if existing.get("sent_at") or status in self.DRAFT_STATES_NEVER_REGENERATED:
                return draft_id, "in_flight"
            try:
                meta = json.loads(existing.get("generation_meta_json") or "{}")
            except (TypeError, ValueError):
                meta = {}
            owner_work = status == "approved" or (
                isinstance(meta, dict) and meta.get("last_modified_by") == "human"
            )
            if owner_work and not replace_owner_work:
                return draft_id, "kept"
            protected = ",".join("?" for _ in self.DRAFT_STATES_NEVER_REGENERATED)
            with self.transaction() as conn:
                # Only the revision read above: a worker that queued it, or an
                # owner who edited it, since then wins (compare-and-set).
                changed = conn.execute(
                    f"""
                    UPDATE drafts SET variant_id = ?, template_id = ?, subject = ?, body = ?,
                        quality_score = ?, sendable = ?, audit_json = ?, retrieval_refs_json = ?,
                        generation_meta_json = ?,
                        approval_status = 'pending', approved_at = NULL, sending_started_at = NULL,
                        send_error = '', revision = revision + 1, updated_at = ?
                    WHERE id = ? AND revision = ? AND sent_at IS NULL
                      AND approval_status NOT IN ({protected})
                    """,
                    (
                        draft.variant_id,
                        draft.template_id,
                        draft.subject,
                        draft.body,
                        draft.audit.score,
                        int(draft.audit.sendable),
                        draft.audit.to_json(),
                        json.dumps(draft.retrieval_refs),
                        json.dumps(draft.generation_meta, ensure_ascii=False, default=str),
                        now,
                        draft_id,
                        int(existing["revision"]),
                        *sorted(self.DRAFT_STATES_NEVER_REGENERATED),
                    ),
                ).rowcount
            return draft_id, ("written" if changed == 1 else "in_flight")
        draft_id = str(uuid.uuid4())
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO drafts (
                    id, campaign_contact_id, stage, variant_id, template_id, subject,
                    body, quality_score, sendable, audit_json, retrieval_refs_json,
                    generation_meta_json, approval_status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
                """,
                (
                    draft_id,
                    campaign_contact_id,
                    draft.stage,
                    draft.variant_id,
                    draft.template_id,
                    draft.subject,
                    draft.body,
                    draft.audit.score,
                    int(draft.audit.sendable),
                    draft.audit.to_json(),
                    json.dumps(draft.retrieval_refs),
                    json.dumps(draft.generation_meta, ensure_ascii=False, default=str),
                    now,
                    now,
                ),
            )
            conn.execute(
                """
                UPDATE campaign_contacts SET status = 'drafted', updated_at = ?
                WHERE id = ? AND status NOT IN ('replied', 'stopped', 'completed')
                """,
                (now, campaign_contact_id),
            )
        return draft_id, "written"

    def get_draft(self, campaign_contact_id: str, stage: str) -> dict[str, Any] | None:
        return self._row(
            "SELECT * FROM drafts WHERE campaign_contact_id = ? AND stage = ?",
            (campaign_contact_id, stage),
        )

    def get_draft_by_id(self, campaign_id: str, draft_id: str) -> dict[str, Any]:
        row = self._row(
            """
            SELECT d.*, cc.campaign_id, cc.contact_id, cc.status AS contact_status,
                   cc.variant_id AS assigned_variant, c.full_name, c.email, c.company,
                   c.category, c.route, c.public_hook, c.hook_source
            FROM drafts d
            JOIN campaign_contacts cc ON cc.id = d.campaign_contact_id
            JOIN contacts c ON c.id = cc.contact_id
            WHERE cc.campaign_id = ? AND d.id = ?
            """,
            (campaign_id, draft_id),
        )
        if not row:
            raise KeyError(f"Draft not found: {draft_id}")
        return self._decode_draft(row)

    @staticmethod
    def _decode_draft(row: dict[str, Any]) -> dict[str, Any]:
        row = dict(row)
        try:
            row["audit"] = json.loads(row.get("audit_json") or "{}")
        except json.JSONDecodeError:
            row["audit"] = {}
        try:
            row["retrieval_refs"] = json.loads(row.get("retrieval_refs_json") or "[]")
        except json.JSONDecodeError:
            row["retrieval_refs"] = []
        try:
            row["generation_meta"] = json.loads(row.get("generation_meta_json") or "{}")
        except json.JSONDecodeError:
            row["generation_meta"] = {}
        row["sendable"] = bool(row.get("sendable"))
        return row

    def list_drafts(
        self,
        campaign_id: str,
        *,
        limit: int = 100,
        offset: int = 0,
        stage: str = "",
        approval_status: str = "",
        sendable: bool | None = None,
        search: str = "",
    ) -> tuple[list[dict[str, Any]], int]:
        self.get_campaign(campaign_id)
        where = ["cc.campaign_id = ?"]
        params: list[Any] = [campaign_id]
        if stage:
            where.append("d.stage = ?")
            params.append(stage)
        if approval_status:
            where.append("d.approval_status = ?")
            params.append(approval_status)
        if sendable is not None:
            where.append("d.sendable = ?")
            params.append(int(sendable))
        if search:
            value = self._like(search)
            where.append(
                "(lower(c.full_name) LIKE lower(?) ESCAPE '\\' OR lower(c.email) LIKE lower(?) ESCAPE '\\'"
                " OR lower(c.company) LIKE lower(?) ESCAPE '\\')"
            )
            params.extend([value, value, value])
        clause = " AND ".join(where)
        count_row = self.connection.execute(
            f"""
            SELECT COUNT(*) AS count FROM drafts d
            JOIN campaign_contacts cc ON cc.id = d.campaign_contact_id
            JOIN contacts c ON c.id = cc.contact_id
            WHERE {clause}
            """,
            params,
        ).fetchone()
        rows = self._rows(
            f"""
            SELECT d.*, c.full_name, c.email, c.company, c.category, c.route,
                   cc.status AS contact_status, cc.variant_id AS assigned_variant
            FROM drafts d
            JOIN campaign_contacts cc ON cc.id = d.campaign_contact_id
            JOIN contacts c ON c.id = cc.contact_id
            WHERE {clause}
            ORDER BY
                CASE d.stage WHEN 'initial' THEN 1 WHEN 'followup1' THEN 2 ELSE 3 END,
                c.full_name
            LIMIT ? OFFSET ?
            """,
            (*params, limit, offset),
        )
        return [self._decode_draft(row) for row in rows], int(
            count_row["count"] if count_row else 0
        )

    def update_draft_content(self, draft_id: str, draft: DraftContent) -> None:
        with self.transaction() as conn:
            cursor = conn.execute(
                """
                UPDATE drafts SET subject = ?, body = ?, quality_score = ?, sendable = ?,
                    audit_json = ?, retrieval_refs_json = ?, approval_status = 'pending',
                    generation_meta_json = ?, approved_at = NULL, send_error = '',
                    revision = revision + 1, updated_at = ?
                WHERE id = ? AND sent_at IS NULL
                  AND approval_status NOT IN ('queued', 'sending')
                """,
                (
                    draft.subject,
                    draft.body,
                    draft.audit.score,
                    int(draft.audit.sendable),
                    draft.audit.to_json(),
                    json.dumps(draft.retrieval_refs),
                    json.dumps(draft.generation_meta, ensure_ascii=False, default=str),
                    to_utc_iso(),
                    draft_id,
                ),
            )
            if cursor.rowcount != 1:
                raise ValueError("A sent, queued, or missing draft cannot be edited")

    def schedule_drafts(
        self,
        campaign_id: str,
        *,
        draft_ids: Iterable[str],
        scheduled_at: datetime | None,
    ) -> dict[str, int]:
        ids = list(dict.fromkeys(draft_ids))
        if not ids:
            return {"scheduled": 0}
        placeholders = ",".join("?" for _ in ids)
        with self.transaction() as conn:
            cursor = conn.execute(
                f"""
                UPDATE drafts SET scheduled_at = ?, updated_at = ?
                WHERE id IN ({placeholders}) AND sent_at IS NULL
                  AND approval_status NOT IN ('queued', 'sending')
                  AND campaign_contact_id IN (
                      SELECT id FROM campaign_contacts WHERE campaign_id = ?
                  )
                """,
                (
                    to_utc_iso(scheduled_at) if scheduled_at else None,
                    to_utc_iso(),
                    *ids,
                    campaign_id,
                ),
            )
        return {"scheduled": cursor.rowcount}

    def approve_drafts(
        self,
        campaign_id: str,
        *,
        stages: Iterable[str] = (),
        draft_ids: Iterable[str] = (),
    ) -> dict[str, int]:
        stage_list = list(dict.fromkeys(stages))
        id_list = list(dict.fromkeys(draft_ids))
        where = [
            "cc.campaign_id = ?",
            "d.sent_at IS NULL",
            "d.approval_status NOT IN ('queued', 'sending')",
        ]
        params: list[Any] = [campaign_id]
        selectors: list[str] = []
        if stage_list:
            selectors.append("d.stage IN (" + ",".join("?" for _ in stage_list) + ")")
            params.extend(stage_list)
        if id_list:
            selectors.append("d.id IN (" + ",".join("?" for _ in id_list) + ")")
            params.extend(id_list)
        if not selectors:
            return {"approved": 0, "blocked": 0}
        where.append("(" + " OR ".join(selectors) + ")")
        rows = self._rows(
            f"""
            SELECT d.id, d.sendable FROM drafts d
            JOIN campaign_contacts cc ON cc.id = d.campaign_contact_id
            WHERE {' AND '.join(where)}
            """,
            params,
        )
        approved_ids = [str(row["id"]) for row in rows if int(row["sendable"]) == 1]
        now = to_utc_iso()
        if approved_ids:
            placeholders = ",".join("?" for _ in approved_ids)
            with self.transaction() as conn:
                conn.execute(
                    f"""
                    UPDATE drafts SET approval_status = 'approved', approved_at = ?,
                        sending_started_at = NULL, send_error = '', updated_at = ?
                    WHERE id IN ({placeholders})
                    """,
                    (now, now, *approved_ids),
                )
        return {"approved": len(approved_ids), "blocked": len(rows) - len(approved_ids)}

    def claim_draft_for_send(self, draft_id: str, now: datetime) -> bool:
        with self.transaction(immediate=True) as conn:
            cursor = conn.execute(
                """
                UPDATE drafts SET approval_status = 'sending', sending_started_at = ?, updated_at = ?
                WHERE id = ? AND approval_status = 'approved' AND sendable = 1 AND sent_at IS NULL
                """,
                (to_utc_iso(now), to_utc_iso(now), draft_id),
            )
        return cursor.rowcount == 1

    def mark_send_failed(self, draft_id: str, error: str) -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                UPDATE drafts SET approval_status = 'send_failed_review', send_error = ?,
                    sending_started_at = NULL, updated_at = ? WHERE id = ? AND sent_at IS NULL
                """,
                (clean_text(error)[:1000], to_utc_iso(), draft_id),
            )

    def get_message_by_idempotency(self, idempotency_key: str) -> dict[str, Any] | None:
        if not idempotency_key:
            return None
        return self._row(
            "SELECT * FROM messages WHERE idempotency_key = ?", (idempotency_key,)
        )

    def recover_stale_sending(self, campaign_id: str, *, before: datetime) -> int:
        """Move abandoned send claims to manual review, never to automatic retry."""
        with self.transaction(immediate=True) as conn:
            cursor = conn.execute(
                """
                UPDATE drafts SET approval_status = 'send_failed_review',
                    send_error = 'Stale send claim. Confirm provider state before retrying.',
                    sending_started_at = NULL, updated_at = ?
                WHERE id IN (
                    SELECT d.id FROM drafts d
                    JOIN campaign_contacts cc ON cc.id = d.campaign_contact_id
                    WHERE cc.campaign_id = ? AND d.approval_status = 'sending'
                      AND d.sending_started_at < ? AND d.sent_at IS NULL
                )
                """,
                (to_utc_iso(), campaign_id, to_utc_iso(before)),
            )
        return cursor.rowcount

    # Messages, replies, and queue state

    def last_outgoing(self, campaign_contact_id: str) -> dict[str, Any] | None:
        return self._row(
            """
            SELECT * FROM messages WHERE campaign_contact_id = ? AND direction = 'outbound'
            ORDER BY sent_at DESC, created_at DESC LIMIT 1
            """,
            (campaign_contact_id,),
        )

    def sent_messages(self, campaign_id: str, *, limit: int = 100000) -> list[dict[str, Any]]:
        """Outbound messages for a campaign, plus the contact's structural fields.

        The ``direction = 'outbound'`` filter is part of the query, not a caller's
        responsibility: received mail is mailbox content, and the recall index
        must have no way to ask for it even by passing the wrong argument.
        """
        return self._rows(
            """
            SELECT m.*, c.category AS contact_category, c.route AS contact_route
            FROM messages m
            JOIN campaign_contacts cc ON cc.id = m.campaign_contact_id
            JOIN contacts c ON c.id = cc.contact_id
            WHERE cc.campaign_id = ? AND m.direction = 'outbound'
            ORDER BY m.sent_at DESC
            LIMIT ?
            """,
            (campaign_id, int(limit)),
        )

    def sent_count_between(
        self, campaign_id: str, start_utc: datetime, end_utc: datetime
    ) -> int:
        row = self.connection.execute(
            """
            SELECT COUNT(*) AS count FROM messages m
            JOIN campaign_contacts cc ON cc.id = m.campaign_contact_id
            WHERE cc.campaign_id = ? AND m.direction = 'outbound'
              AND m.sent_at >= ? AND m.sent_at < ?
            """,
            (campaign_id, to_utc_iso(start_utc), to_utc_iso(end_utc)),
        ).fetchone()
        return int(row["count"] if row else 0)

    def record_sent(
        self,
        *,
        campaign_contact_id: str,
        draft: dict[str, Any],
        result: SendResult,
        to_email: str,
        sent_at: datetime,
        next_action_at: datetime | None,
        final_status: str,
        idempotency_key: str,
        sent_subject: str | None = None,
        sent_body: str | None = None,
    ) -> str:
        message_id = str(uuid.uuid4())
        sent_iso = to_utc_iso(sent_at)
        now = to_utc_iso()
        with self.transaction(immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO messages (
                    id, campaign_contact_id, draft_id, stage, direction,
                    provider_message_id, thread_id, internet_message_id, idempotency_key,
                    to_email, subject, body, sent_at, variant_id, template_id,
                    draft_revision, ai_provider_profile_id, raw_json, created_at
                ) VALUES (?, ?, ?, ?, 'outbound', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message_id,
                    campaign_contact_id,
                    draft["id"],
                    draft["stage"],
                    result.provider_message_id,
                    result.thread_id,
                    result.internet_message_id,
                    idempotency_key,
                    normalize_email(to_email),
                    draft["subject"] if sent_subject is None else sent_subject,
                    draft["body"] if sent_body is None else sent_body,
                    sent_iso,
                    draft.get("variant_id", ""),
                    draft.get("template_id", ""),
                    int(draft.get("revision") or 0),
                    str((draft.get("generation_meta") or {}).get("provider_profile_id", "")),
                    json.dumps(result.raw, ensure_ascii=False, default=str),
                    now,
                ),
            )
            conn.execute(
                """
                UPDATE drafts SET approval_status = 'sent', sent_at = ?, sending_started_at = NULL,
                    send_error = '', updated_at = ? WHERE id = ?
                """,
                (sent_iso, now, draft["id"]),
            )
            conn.execute(
                """
                UPDATE campaign_contacts SET status = ?, current_stage = ?,
                    next_action_at = ?, updated_at = ? WHERE id = ?
                """,
                (
                    final_status,
                    draft["stage"],
                    to_utc_iso(next_action_at) if next_action_at else None,
                    now,
                    campaign_contact_id,
                ),
            )
        return message_id

    def record_reply(self, campaign_id: str, incoming: IncomingMessage) -> list[str]:
        # A mailbox's text arrives as it was sent. NUL means nothing in it, and
        # PostgreSQL refuses it: the error escaped reply sync, and that
        # campaign's runs failed while the reply stayed in the window (review
        # finding 7). The raw JSON keeps it, escaped as \u0000.
        incoming = dataclasses.replace(incoming, **{
            name: str(getattr(incoming, name)).replace("\x00", "")
            for name in (
                "provider_message_id", "thread_id", "from_email", "subject",
                "body_preview", "internet_message_id",
            )
        })
        if incoming.provider_message_id:
            duplicate = self._row(
                "SELECT id FROM messages WHERE provider_message_id = ?",
                (incoming.provider_message_id,),
            )
            if duplicate:
                return []
        candidates: list[dict[str, Any]] = []
        if incoming.thread_id:
            candidates = self._rows(
                """
                SELECT DISTINCT m.campaign_contact_id FROM messages m
                JOIN campaign_contacts cc ON cc.id = m.campaign_contact_id
                WHERE m.thread_id = ? AND m.direction = 'outbound' AND cc.campaign_id = ?
                """,
                (incoming.thread_id, campaign_id),
            )
        if not candidates and incoming.from_email:
            candidates = self._rows(
                """
                SELECT cc.id AS campaign_contact_id FROM campaign_contacts cc
                JOIN contacts c ON c.id = cc.contact_id
                WHERE cc.campaign_id = ? AND lower(c.email) = ?
                  AND cc.status NOT IN ('replied', 'stopped', 'completed')
                ORDER BY cc.updated_at DESC LIMIT 1
                """,
                (campaign_id, normalize_email(incoming.from_email)),
            )
        updated: list[str] = []
        for candidate in candidates:
            campaign_contact_id = str(candidate["campaign_contact_id"])
            message_id = str(uuid.uuid4())
            received_iso = to_utc_iso(incoming.received_at)
            now = to_utc_iso()
            try:
                with self.transaction(immediate=True) as conn:
                    conn.execute(
                        """
                        INSERT INTO messages (
                            id, campaign_contact_id, stage, direction, provider_message_id,
                            thread_id, internet_message_id, from_email, subject, body,
                            received_at, raw_json, created_at
                        ) VALUES (?, ?, 'reply', 'inbound', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            message_id,
                            campaign_contact_id,
                            incoming.provider_message_id,
                            incoming.thread_id,
                            incoming.internet_message_id,
                            normalize_email(incoming.from_email),
                            incoming.subject,
                            incoming.body_preview,
                            received_iso,
                            json.dumps(incoming.raw, ensure_ascii=False, default=str),
                            now,
                        ),
                    )
                    conn.execute(
                        """
                        UPDATE campaign_contacts SET status = 'replied', replied_at = ?,
                            next_action_at = NULL, stopped_reason = 'reply_received',
                            poi_response = ?, updated_at = ? WHERE id = ?
                        """,
                        (received_iso, incoming.body_preview, now, campaign_contact_id),
                    )
                    conn.execute(
                        """
                        UPDATE drafts SET approval_status = 'cancelled_reply', updated_at = ?
                        WHERE campaign_contact_id = ? AND sent_at IS NULL
                          AND approval_status IN (
                              'pending', 'approved', 'queued', 'send_failed_review'
                          )
                        """,
                        (now, campaign_contact_id),
                    )
                    conn.execute(
                        """
                        UPDATE email_send_jobs SET status = 'cancelled',
                            lease_expires_at = NULL, last_error = 'reply_received',
                            finished_at = ?, updated_at = ?
                        WHERE campaign_contact_id = ?
                          AND status IN ('queued', 'retry_wait')
                        """,
                        (now, now, campaign_contact_id),
                    )
                updated.append(campaign_contact_id)
            except self.integrity_error:
                continue
        return updated

    def earliest_outgoing_at(self, campaign_id: str) -> datetime | None:
        row = self.connection.execute(
            """
            SELECT MIN(m.sent_at) AS earliest FROM messages m
            JOIN campaign_contacts cc ON cc.id = m.campaign_contact_id
            WHERE cc.campaign_id = ? AND m.direction = 'outbound'
            """,
            (campaign_id,),
        ).fetchone()
        return parse_datetime(row["earliest"]) if row and row["earliest"] else None

    def send_queue(
        self, campaign_id: str, *, now: datetime,
        only_ids: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        self.get_campaign(campaign_id)
        # The sender retains its whole-campaign behaviour. The UI reads only
        # the explicitly selected IDs so a 10k-contact campaign does not send
        # 10k names and message metadata over the wire to draw one page.
        if only_ids is not None and not only_ids:
            return []
        where = "cc.campaign_id = ?"
        params: list[Any] = [campaign_id]
        if only_ids is not None:
            where += " AND cc.id IN (" + ",".join("?" for _ in only_ids) + ")"
            params.extend(only_ids)
        rows = self._rows(
            f"""
            SELECT cc.id AS campaign_contact_id, cc.status, cc.current_stage,
                   cc.next_action_at, cc.variant_id, c.full_name, c.email, c.company,
                   d.id AS draft_id, d.stage AS draft_stage, d.approval_status,
                   d.quality_score, d.sendable, d.scheduled_at, d.generation_meta_json
            FROM campaign_contacts cc
            JOIN contacts c ON c.id = cc.contact_id
            LEFT JOIN drafts d ON d.campaign_contact_id = cc.id AND d.stage =
                CASE cc.current_stage
                    WHEN '' THEN 'initial'
                    WHEN 'initial' THEN 'followup1'
                    WHEN 'followup1' THEN 'followup2'
                    ELSE 'none'
                END
            WHERE {where}
            ORDER BY COALESCE(cc.next_action_at, cc.created_at), c.full_name, cc.id
            """,
            params,
        )
        for row in rows:
            due_at = parse_datetime(row.get("next_action_at"))
            scheduled_at = parse_datetime(row.get("scheduled_at"))
            effective_due = max(
                (value for value in (due_at, scheduled_at) if value is not None),
                default=None,
            )
            row["effective_due_at"] = to_utc_iso(effective_due) if effective_due else None
            row["is_due"] = bool(not effective_due or effective_due <= now)
            row["sendable"] = bool(row.get("sendable"))
            try:
                row["generation_meta"] = json.loads(row.get("generation_meta_json") or "{}")
            except json.JSONDecodeError:
                row["generation_meta"] = {}
        return rows

    def send_queue_view(
        self,
        campaign_id: str,
        *,
        now: datetime,
        limit: int = 100,
        offset: int = 0,
        view: str = "all",
    ) -> dict[str, Any]:
        """Bound the UI payload, but compute truthful counts over every contact.

        Only queue-control metadata is scanned across the campaign. The names,
        email addresses and provider generation metadata are loaded for the
        requested page alone. Timestamp evaluation deliberately uses the same
        Python rule as the existing sender; string SQL comparisons across
        timezone offsets could mark a message due before it really is.
        """
        if view not in {"all", "ready", "approval", "replied"}:
            raise ValueError("Unknown queue view")
        if not 1 <= limit <= 200 or offset < 0:
            raise ValueError("Invalid queue page")
        self.get_campaign(campaign_id)
        summary = self._rows(
            """
            SELECT cc.id, cc.status, cc.next_action_at,
                   d.approval_status, d.sendable, d.scheduled_at
            FROM campaign_contacts cc
            JOIN contacts c ON c.id = cc.contact_id
            LEFT JOIN drafts d ON d.campaign_contact_id = cc.id AND d.stage =
                CASE cc.current_stage
                    WHEN '' THEN 'initial'
                    WHEN 'initial' THEN 'followup1'
                    WHEN 'followup1' THEN 'followup2'
                    ELSE 'none'
                END
            WHERE cc.campaign_id = ?
            ORDER BY COALESCE(cc.next_action_at, cc.created_at), c.full_name, cc.id
            """,
            (campaign_id,),
        )
        counts = {"all": len(summary), "ready": 0, "approval": 0, "replied": 0}
        filtered_ids: list[str] = []
        for row in summary:
            status = str(row.get("status") or "")
            due_at = parse_datetime(row.get("next_action_at"))
            scheduled_at = parse_datetime(row.get("scheduled_at"))
            effective = max(
                (date for date in (due_at, scheduled_at) if date is not None),
                default=None,
            )
            due = effective is None or effective <= now
            active = status not in {"replied", "completed", "stopped"}
            ready = active and due and row.get("approval_status") == "approved" and bool(row.get("sendable"))
            approval = active and due and row.get("approval_status") != "approved"
            replied = status == "replied"
            if ready:
                counts["ready"] += 1
            if approval:
                counts["approval"] += 1
            if replied:
                counts["replied"] += 1
            if view == "all" or (view == "ready" and ready) or (view == "approval" and approval) or (view == "replied" and replied):
                filtered_ids.append(str(row["id"]))
        page_ids = filtered_ids[offset:offset + limit]
        records = self.send_queue(campaign_id, now=now, only_ids=page_ids)
        by_id = {str(row["campaign_contact_id"]): row for row in records}
        return {
            "items": [by_id[key] for key in page_ids if key in by_id],
            "total": len(filtered_ids),
            "limit": limit,
            "offset": offset,
            "counts": counts,
        }

    # Events, reporting, and idempotency

    def add_event(
        self,
        campaign_id: str,
        event_type: str,
        payload: dict[str, Any] | None = None,
        campaign_contact_id: str | None = None,
    ) -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO campaign_events (
                    id, campaign_id, campaign_contact_id, event_type, payload_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    campaign_id,
                    campaign_contact_id,
                    event_type,
                    json.dumps(payload or {}, ensure_ascii=False, default=str),
                    to_utc_iso(),
                ),
            )

    def event_types(self, campaign_id: str) -> list[dict[str, Any]]:
        """Distinct event facets from only the selected campaign."""
        self.get_campaign(campaign_id)
        return self._rows(
            """SELECT event_type, COUNT(*) AS count FROM campaign_events
               WHERE campaign_id = ? GROUP BY event_type ORDER BY event_type""",
            (campaign_id,),
        )

    def list_events(
        self, campaign_id: str, *, limit: int = 100, offset: int = 0,
        event_type: str = "",
    ) -> tuple[list[dict[str, Any]], int]:
        self.get_campaign(campaign_id)
        where = "campaign_id = ?"
        params: list[Any] = [campaign_id]
        if event_type:
            where += " AND event_type = ?"
            params.append(event_type)
        total = self.connection.execute(
            f"SELECT COUNT(*) AS count FROM campaign_events WHERE {where}",
            params,
        ).fetchone()
        rows = self._rows(
            f"""SELECT * FROM campaign_events WHERE {where}
                ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?""",
            (*params, limit, offset),
        )
        for row in rows:
            try:
                row["payload"] = json.loads(row.get("payload_json") or "{}")
            except json.JSONDecodeError:
                row["payload"] = {}
        return rows, int(total["count"] if total else 0)

    def export_event_log(self, campaign_id: str) -> list[dict[str, Any]]:
        rows, _ = self.list_events(campaign_id, limit=100000)
        return list(reversed(rows))

    def campaign_performance(self, campaign_id: str) -> dict[str, Any]:
        """Counts from source-of-truth memberships, drafts and outbound messages.

        Reply rate is replies divided by unique contacts who received at least
        one outbound email, not replies divided by every imported contact.
        """
        campaign = self.get_campaign(campaign_id)
        base = self.connection.execute(
            """SELECT
                COUNT(*) AS contacts,
                SUM(CASE WHEN cc.status = 'replied' THEN 1 ELSE 0 END) AS replied,
                SUM(CASE WHEN cc.status = 'replied' AND EXISTS (
                    SELECT 1 FROM messages m WHERE m.campaign_contact_id = cc.id
                    AND m.direction = 'outbound'
                ) THEN 1 ELSE 0 END) AS replied_contacted,
                SUM(CASE WHEN cc.status = 'completed' THEN 1 ELSE 0 END) AS completed,
                SUM(CASE WHEN cc.status = 'stopped' THEN 1 ELSE 0 END) AS stopped
               FROM campaign_contacts cc WHERE cc.campaign_id = ?""",
            (campaign_id,),
        ).fetchone()
        sent = self.connection.execute(
            """SELECT COUNT(*) AS messages_sent, COUNT(DISTINCT m.campaign_contact_id) AS contacted
               FROM messages m
               JOIN campaign_contacts cc ON cc.id = m.campaign_contact_id
               WHERE cc.campaign_id = ? AND m.direction = 'outbound'""",
            (campaign_id,),
        ).fetchone()
        drafts = self._rows(
            """SELECT d.approval_status, COUNT(*) AS total FROM drafts d
               JOIN campaign_contacts cc ON cc.id = d.campaign_contact_id
               WHERE cc.campaign_id = ?
               GROUP BY d.approval_status""",
            (campaign_id,),
        )
        contacts = int(base["contacts"] or 0)
        contacted = int(sent["contacted"] or 0)
        replied = int(base["replied"] or 0)
        replied_contacted = int(base["replied_contacted"] or 0)
        return {
            "campaign_id": campaign_id,
            "kind": campaign["kind"],
            "contacts": contacts,
            "contacted": contacted,
            "messages_sent": int(sent["messages_sent"] or 0),
            "replied": replied,
            "replied_contacted": replied_contacted,
            "completed": int(base["completed"] or 0),
            "stopped": int(base["stopped"] or 0),
            "awaiting_first_contact": max(0, contacts - contacted),
            "reply_rate": round(replied_contacted / contacted * 100, 1) if contacted else 0.0,
            "reply_rate_denominator": "unique_contacts_sent",
            "draft_status": {str(row["approval_status"]): int(row["total"]) for row in drafts},
        }

    def campaign_summary(self, campaign_id: str) -> dict[str, Any]:
        campaign = self.get_campaign(campaign_id)
        status_rows = self._rows(
            "SELECT status, COUNT(*) AS count FROM campaign_contacts WHERE campaign_id = ? GROUP BY status",
            (campaign_id,),
        )
        stage_rows = self._rows(
            """
            SELECT m.stage, COUNT(*) AS count FROM messages m
            JOIN campaign_contacts cc ON cc.id = m.campaign_contact_id
            WHERE cc.campaign_id = ? AND m.direction = 'outbound' GROUP BY m.stage
            """,
            (campaign_id,),
        )
        draft_rows = self._rows(
            """
            SELECT d.approval_status, COUNT(*) AS count FROM drafts d
            JOIN campaign_contacts cc ON cc.id = d.campaign_contact_id
            WHERE cc.campaign_id = ? GROUP BY d.approval_status
            """,
            (campaign_id,),
        )
        return {
            "campaign": campaign,
            "contacts": sum(int(row["count"]) for row in status_rows),
            "contact_status": {row["status"]: int(row["count"]) for row in status_rows},
            "messages_by_stage": {row["stage"]: int(row["count"]) for row in stage_rows},
            "draft_status": {
                row["approval_status"]: int(row["count"]) for row in draft_rows
            },
        }

    def dashboard_summary(self) -> dict[str, Any]:
        row = self.connection.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM campaigns WHERE status = 'active') AS active_campaigns,
                (SELECT COUNT(*) FROM campaign_contacts) AS total_contacts,
                (SELECT COUNT(*) FROM campaign_contacts WHERE status = 'replied') AS replies,
                (SELECT COUNT(*) FROM messages WHERE direction = 'outbound') AS sent,
                (SELECT COUNT(*) FROM drafts WHERE approval_status = 'pending') AS pending_review,
                (SELECT COUNT(*) FROM campaign_contacts
                    WHERE status NOT IN ('replied', 'stopped', 'completed')
                      AND next_action_at IS NOT NULL AND next_action_at <= ?) AS due_now
            """,
            (to_utc_iso(),),
        ).fetchone()
        values = dict(row) if row else {}
        values = {key: int(value or 0) for key, value in values.items()}
        values["reply_rate"] = round(
            (values["replies"] / values["total_contacts"] * 100)
            if values["total_contacts"]
            else 0.0,
            1,
        )
        return values

    def ab_report(self, campaign_id: str) -> list[dict[str, Any]]:
        campaign = self.get_campaign(campaign_id)
        rows = self._rows(
            """
            SELECT cc.variant_id,
                   COUNT(*) AS contacts,
                   SUM(CASE WHEN cc.status = 'replied' THEN 1 ELSE 0 END) AS replies,
                   SUM(CASE WHEN EXISTS (
                       SELECT 1 FROM messages m WHERE m.campaign_contact_id = cc.id
                       AND m.direction = 'outbound' AND m.stage = 'initial'
                   ) THEN 1 ELSE 0 END) AS initial_sent
            FROM campaign_contacts cc WHERE cc.campaign_id = ?
            GROUP BY cc.variant_id ORDER BY cc.variant_id
            """,
            (campaign_id,),
        )
        for row in rows:
            contacts = int(row.get("contacts") or 0)
            replies = int(row.get("replies") or 0)
            initial_sent = int(row.get("initial_sent") or 0)
            row["contacts"] = contacts
            row["replies"] = replies
            row["initial_sent"] = initial_sent
            row["reply_rate"] = round(replies / initial_sent * 100, 1) if initial_sent else 0.0
            if initial_sent:
                probability = replies / initial_sent
                z = 1.96
                denominator = 1 + z * z / initial_sent
                centre = (probability + z * z / (2 * initial_sent)) / denominator
                margin = z * math.sqrt(
                    probability * (1 - probability) / initial_sent
                    + z * z / (4 * initial_sent * initial_sent)
                ) / denominator
                row["ci_low"] = round(max(0.0, centre - margin) * 100, 1)
                row["ci_high"] = round(min(1.0, centre + margin) * 100, 1)
            else:
                row["ci_low"] = 0.0
                row["ci_high"] = 0.0
        control = next(
            (row for row in rows if row["variant_id"] == campaign.get("control_variant")),
            rows[0] if rows else None,
        )
        control_rate = float(control.get("reply_rate") or 0.0) if control else 0.0
        minimum = int(campaign.get("experiment_min_sample") or 40)
        for row in rows:
            rate = float(row["reply_rate"])
            row["control_variant"] = campaign.get("control_variant", "A")
            row["lift_percentage_points"] = round(rate - control_rate, 1)
            row["relative_lift"] = (
                round((rate - control_rate) / control_rate * 100, 1) if control_rate else None
            )
            row["minimum_sample"] = minimum
            row["sample_status"] = "ready" if int(row["initial_sent"]) >= minimum else "collecting"
            row["hypothesis"] = campaign.get("experiment_hypothesis", "")
            row["primary_metric"] = campaign.get("experiment_metric", "reply_rate")
        return rows

    def get_idempotency(self, scope: str, request_key: str) -> dict[str, Any] | None:
        row = self._row(
            "SELECT response_json FROM idempotency_records WHERE scope = ? AND request_key = ?",
            (scope, request_key),
        )
        if not row:
            return None
        try:
            return json.loads(row["response_json"])
        except json.JSONDecodeError:
            return None

    def save_idempotency(self, scope: str, request_key: str, response: dict[str, Any]) -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO idempotency_records (
                    scope, request_key, response_json, created_at
                ) VALUES (?, ?, ?, ?)
                ON CONFLICT (scope, request_key) DO UPDATE SET
                    response_json = excluded.response_json, created_at = excluded.created_at
                """,
                (scope, request_key, json.dumps(response, default=str), to_utc_iso()),
            )

    # Provider observability and reusable local memory

    def record_provider_call(
        self,
        *,
        profile_id: str,
        provider_type: str,
        model: str,
        data_policy: str,
        status: str,
        request_payload: dict[str, Any] | None = None,
        response_payload: dict[str, Any] | None = None,
        error: str = "",
        duration_ms: int = 0,
        workspace_id: str = "local",
    ) -> str:
        call_id = str(uuid.uuid4())
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO provider_calls (
                    id, workspace_id, profile_id, provider_type, model, data_policy,
                    status, request_json, response_json, error, duration_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    call_id,
                    workspace_id,
                    profile_id,
                    provider_type,
                    model,
                    data_policy,
                    status,
                    json.dumps(request_payload or {}, ensure_ascii=False, default=str),
                    json.dumps(response_payload or {}, ensure_ascii=False, default=str),
                    clean_text(error)[:2000],
                    max(0, int(duration_ms)),
                    to_utc_iso(),
                ),
            )
        return call_id

    def list_provider_calls(
        self,
        *,
        limit: int = 100,
        offset: int = 0,
        profile_id: str = "",
        status: str = "",
        workspace_id: str = "",
    ) -> tuple[list[dict[str, Any]], int]:
        """Recorded provider calls, newest first; one workspace's when named."""
        where: list[str] = []
        params: list[Any] = []
        if workspace_id:
            where.append("workspace_id = ?")
            params.append(workspace_id)
        if profile_id:
            where.append("profile_id = ?")
            params.append(profile_id)
        if status:
            where.append("status = ?")
            params.append(status)
        clause = " WHERE " + " AND ".join(where) if where else ""
        total_row = self._row(f"SELECT COUNT(*) AS count FROM provider_calls{clause}", params)
        rows = self._rows(
            f"SELECT * FROM provider_calls{clause} ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (*params, limit, offset),
        )
        for row in rows:
            for source, target in (("request_json", "request"), ("response_json", "response")):
                try:
                    row[target] = json.loads(row.get(source) or "{}")
                except json.JSONDecodeError:
                    row[target] = {}
        return rows, int(total_row["count"] if total_row else 0)

    def add_memory_item(
        self,
        *,
        kind: str,
        content: str,
        scope: str = "global",
        tags: Iterable[str] = (),
        metadata: dict[str, Any] | None = None,
        confidence: float = 0.5,
        approved: bool = False,
        source_type: str = "observation",
        workspace_id: str = "local",
    ) -> str:
        normalized = clean_text(content)
        if not normalized:
            raise ValueError("Memory content is required")
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        now = to_utc_iso()
        existing = self._row(
            """
            SELECT id, confidence, approved FROM memory_items
            WHERE workspace_id = ? AND scope = ? AND kind = ? AND content_sha256 = ?
            """,
            (workspace_id, scope, kind, digest),
        )
        if existing:
            with self.transaction() as conn:
                conn.execute(
                    """
                    UPDATE memory_items SET confidence = ?, approved = ?, tags_json = ?,
                        metadata_json = ?, source_type = ?, updated_at = ? WHERE id = ?
                    """,
                    (
                        max(float(existing["confidence"]), min(1.0, max(0.0, confidence))),
                        int(bool(existing["approved"]) or approved),
                        json.dumps(list(dict.fromkeys(tags)), ensure_ascii=False),
                        json.dumps(metadata or {}, ensure_ascii=False, default=str),
                        source_type,
                        now,
                        existing["id"],
                    ),
                )
            return str(existing["id"])
        memory_id = str(uuid.uuid4())
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO memory_items (
                    id, workspace_id, scope, kind, content, content_sha256, tags_json,
                    metadata_json, confidence, approved, source_type, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    memory_id,
                    workspace_id,
                    scope,
                    kind,
                    normalized,
                    digest,
                    json.dumps(list(dict.fromkeys(tags)), ensure_ascii=False),
                    json.dumps(metadata or {}, ensure_ascii=False, default=str),
                    min(1.0, max(0.0, confidence)),
                    int(approved),
                    source_type,
                    now,
                    now,
                ),
            )
        return memory_id

    @staticmethod
    def _decode_memory(row: dict[str, Any]) -> dict[str, Any]:
        result = dict(row)
        for source, target, fallback in (
            ("tags_json", "tags", []),
            ("metadata_json", "metadata", {}),
        ):
            try:
                result[target] = json.loads(result.get(source) or json.dumps(fallback))
            except json.JSONDecodeError:
                result[target] = fallback
        result["approved"] = bool(result.get("approved"))
        result["confidence"] = float(result.get("confidence") or 0.0)
        return result

    def search_memory_items(
        self,
        query: str = "",
        *,
        scope: str = "",
        include_global: bool = True,
        kind: str = "",
        approved_only: bool = False,
        workspace_id: str = "local",
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        where = ["workspace_id = ?"]
        params: list[Any] = [workspace_id]
        if scope:
            where.append("scope IN ('global', ?)" if include_global else "scope = ?")
            params.append(scope)
        if kind:
            where.append("kind = ?")
            params.append(kind)
        if approved_only:
            where.append("approved = 1")
        # Rank and page in SQL. The former query loaded only the newest
        # 1,000 rows before computing relevance, so offsets above 1,000 and
        # older but relevant facts disappeared while total was undercounted.
        # SQL applies the same score and workspace predicates before LIMIT.
        tokens = sorted(set(re.findall(r"[a-z0-9]{3,}", query.lower())))
        haystack_sql = (
            "LOWER(COALESCE(content, '') || ' ' || COALESCE(tags_json, '')"
            " || ' ' || COALESCE(kind, ''))"
        )
        search_params = [f"%{token}%" for token in tokens]
        if tokens:
            where.append("(" + " OR ".join(
                f"{haystack_sql} LIKE ?" for _ in tokens
            ) + ")")
            params.extend(search_params)
        where_sql = " AND ".join(where)
        count = self._row(
            f"SELECT COUNT(*) AS total FROM memory_items WHERE {where_sql}",
            params,
        )
        total = int(count["total"]) if count else 0
        if not total or limit <= 0:
            return [], total

        fixed_score = (
            "(COALESCE(confidence, 0) * 0.25)"
            " + (CASE WHEN approved = 1 THEN 0.2 ELSE 0 END)"
        )
        if tokens:
            matched = " + ".join(
                f"(CASE WHEN {haystack_sql} LIKE ? THEN 1 ELSE 0 END)"
                for _ in tokens
            )
            score_sql = f"(({matched}) * {1.0 / len(tokens):.17g}) + {fixed_score}"
        else:
            score_sql = fixed_score
        # Placeholder order matters: SELECT's relevance expression precedes
        # WHERE's workspace and keyword predicates.
        rows = self._rows(
            f"SELECT *, ({score_sql}) AS _memory_rank FROM memory_items "
            f"WHERE {where_sql} "
            "ORDER BY _memory_rank DESC, updated_at DESC LIMIT ? OFFSET ?",
            [*search_params, *params, limit, offset],
        )
        result: list[dict[str, Any]] = []
        for row in rows:
            decoded = self._decode_memory(row)
            decoded.pop("_memory_rank", None)
            haystack = " ".join([
                decoded.get("content", ""),
                " ".join(decoded.get("tags", [])),
                decoded.get("kind", ""),
            ]).lower()
            matched = sum(1 for token in tokens if token in haystack)
            score = (
                matched / max(1, len(tokens))
                + decoded["confidence"] * 0.25
                + (0.2 if decoded["approved"] else 0)
            )
            decoded["relevance_score"] = round(score, 4)
            result.append(decoded)
        return result, total

    def get_memory_item(
        self, memory_id: str, *, workspace_id: str = "local",
    ) -> dict[str, Any] | None:
        """Exact workspace-scoped receipt, independent of ranked search limits.

        A successful save cannot rely on the first 1,000 relevance-ranked
        rows to find the new record; use its durable unique ID instead.
        """
        row = self._row(
            "SELECT * FROM memory_items WHERE id = ? AND workspace_id = ?",
            (memory_id, workspace_id),
        )
        return self._decode_memory(row) if row is not None else None

    def set_memory_approval(self, memory_id: str, approved: bool, *, workspace_id: str = "local") -> dict[str, Any]:
        with self.transaction() as conn:
            cursor = conn.execute(
                "UPDATE memory_items SET approved = ?, updated_at = ? WHERE id = ? AND workspace_id = ?",
                (int(approved), to_utc_iso(), memory_id, workspace_id),
            )
            if cursor.rowcount != 1:
                raise KeyError("Memory item not found")
        row = self._row("SELECT * FROM memory_items WHERE id = ? AND workspace_id = ?", (memory_id, workspace_id))
        return self._decode_memory(row or {})

    def memory_stats(self, *, workspace_id: str = "local") -> dict[str, Any]:
        rows = self._rows(
            """
            SELECT kind, COUNT(*) AS count, SUM(approved) AS approved
            FROM memory_items WHERE workspace_id = ? GROUP BY kind ORDER BY kind
            """,
            (workspace_id,),
        )
        return {
            "backend": "postgres" if self.backend == "postgres" else "sqlite_local",
            "workspace_id": workspace_id,
            "total": sum(int(row["count"]) for row in rows),
            "approved": sum(int(row.get("approved") or 0) for row in rows),
            "by_kind": {row["kind"]: int(row["count"]) for row in rows},
        }

    # Public-web POI discovery

    @staticmethod
    def _decode_discovery_run(row: dict[str, Any]) -> dict[str, Any]:
        result = dict(row)
        result["seed_urls"] = json.loads(result.pop("seed_urls_json", "[]") or "[]")
        result["allowed_domains"] = json.loads(
            result.pop("allowed_domains_json", "[]") or "[]"
        )
        result["errors"] = json.loads(result.pop("errors_json", "[]") or "[]")
        result["plan"] = json.loads(result.pop("plan_json", "{}") or "{}")
        result["obey_robots"] = bool(result.get("obey_robots"))
        return result

    @staticmethod
    def _decode_discovery_candidate(row: dict[str, Any]) -> dict[str, Any]:
        result = dict(row)
        result["evidence"] = json.loads(result.pop("evidence_json", "{}") or "{}")
        result["source_data"] = json.loads(result.pop("source_json", "{}") or "{}")
        result["confidence"] = float(result.get("confidence") or 0)
        return result

    def contact_exclusion_records(self) -> list[dict[str, Any]]:
        """Return only the fields needed to stop rediscovery of existing CRM contacts."""
        return self._rows(
            """
            SELECT full_name AS name, email, company, title, linkedin_url
            FROM contacts
            """
        )

    def create_discovery_run(
        self,
        *,
        campaign_id: str,
        seed_urls: Sequence[str],
        allowed_domains: Sequence[str],
        category: str,
        route: str,
        max_pages: int,
        max_depth: int,
        obey_robots: bool,
        engine: str = "safe_http",
        objective_prompt: str = "",
        plan: dict[str, Any] | None = None,
        target_count: int = 100,
    ) -> str:
        self.get_campaign(campaign_id)
        run_id = str(uuid.uuid4())
        now = to_utc_iso()
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO discovery_runs (
                    id, campaign_id, status, engine, seed_urls_json,
                    allowed_domains_json, category, route, max_pages, max_depth,
                    obey_robots, objective_prompt, plan_json, target_count,
                    started_at, created_at, updated_at
                ) VALUES (?, ?, 'running', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    campaign_id,
                    clean_text(engine),
                    json.dumps(list(seed_urls), ensure_ascii=False),
                    json.dumps(list(allowed_domains), ensure_ascii=False),
                    clean_text(category),
                    clean_text(route),
                    int(max_pages),
                    int(max_depth),
                    int(obey_robots),
                    clean_text(objective_prompt),
                    json.dumps(plan or {}, ensure_ascii=False, default=str),
                    int(target_count),
                    now,
                    now,
                    now,
                ),
            )
        return run_id

    def finish_discovery_run(
        self,
        run_id: str,
        *,
        status: str,
        pages_crawled: int,
        candidates_found: int,
        fresh_count: int,
        excluded_count: int,
        errors: Sequence[dict[str, Any]],
    ) -> dict[str, Any]:
        if status not in {"completed", "partial", "failed"}:
            raise ValueError("Invalid discovery run status")
        now = to_utc_iso()
        with self.transaction() as conn:
            cursor = conn.execute(
                """
                UPDATE discovery_runs
                SET status = ?, pages_crawled = ?, candidates_found = ?,
                    fresh_count = ?, excluded_count = ?, errors_json = ?,
                    finished_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    status,
                    int(pages_crawled),
                    int(candidates_found),
                    int(fresh_count),
                    int(excluded_count),
                    json.dumps(list(errors), ensure_ascii=False, default=str),
                    now,
                    now,
                    run_id,
                ),
            )
            if cursor.rowcount != 1:
                raise KeyError("Discovery run not found")
        return self.get_discovery_run(run_id)

    def get_discovery_run(self, run_id: str) -> dict[str, Any]:
        row = self._row("SELECT * FROM discovery_runs WHERE id = ?", (run_id,))
        if not row:
            raise KeyError("Discovery run not found")
        return self._decode_discovery_run(row)

    def list_discovery_runs(
        self, campaign_id: str, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[dict[str, Any]], int]:
        self.get_campaign(campaign_id)
        total = self.connection.execute(
            "SELECT COUNT(*) AS count FROM discovery_runs WHERE campaign_id = ?",
            (campaign_id,),
        ).fetchone()
        rows = self._rows(
            """
            SELECT * FROM discovery_runs WHERE campaign_id = ?
            ORDER BY created_at DESC LIMIT ? OFFSET ?
            """,
            (campaign_id, limit, offset),
        )
        return [self._decode_discovery_run(row) for row in rows], int(
            total["count"] if total else 0
        )

    def add_discovery_candidate(self, run_id: str, item: dict[str, Any]) -> str:
        candidate_id = str(uuid.uuid4())
        now = to_utc_iso()
        with self.transaction() as conn:
            cursor = conn.execute(
                """
                INSERT INTO discovery_candidates (
                    id, run_id, identity_key, full_name, first_name, last_name,
                    email, company, company_domain, title, category, route,
                    country, linkedin_url, source_url, public_hook, confidence,
                    status, exclusion_reason, evidence_json, source_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT DO NOTHING
                """,
                (
                    candidate_id,
                    run_id,
                    clean_text(item.get("identity_key")),
                    clean_text(item.get("full_name")),
                    clean_text(item.get("first_name")),
                    clean_text(item.get("last_name")),
                    normalize_email(item.get("email")),
                    clean_text(item.get("company")),
                    clean_text(item.get("company_domain")),
                    clean_text(item.get("title")),
                    clean_text(item.get("category")),
                    clean_text(item.get("route")),
                    clean_text(item.get("country")),
                    clean_text(item.get("linkedin_url")),
                    clean_text(item.get("source_url")),
                    clean_text(item.get("public_hook")),
                    float(item.get("confidence") or 0),
                    clean_text(item.get("status")) or "new",
                    clean_text(item.get("exclusion_reason")),
                    json.dumps(item.get("evidence") or {}, ensure_ascii=False, default=str),
                    json.dumps(item.get("source_data") or {}, ensure_ascii=False, default=str),
                    now,
                    now,
                ),
            )
            if cursor.rowcount != 1:
                existing = conn.execute(
                    """
                    SELECT id FROM discovery_candidates
                    WHERE run_id = ? AND identity_key = ?
                    """,
                    (run_id, clean_text(item.get("identity_key"))),
                ).fetchone()
                return str(existing["id"] if existing else "")
        return candidate_id

    def list_discovery_candidates(
        self,
        run_id: str,
        *,
        limit: int = 500,
        offset: int = 0,
        status: str = "",
    ) -> tuple[list[dict[str, Any]], int]:
        self.get_discovery_run(run_id)
        where = ["run_id = ?"]
        params: list[Any] = [run_id]
        if status:
            where.append("status = ?")
            params.append(status)
        clause = " AND ".join(where)
        total = self.connection.execute(
            f"SELECT COUNT(*) AS count FROM discovery_candidates WHERE {clause}", params
        ).fetchone()
        rows = self._rows(
            f"""
            SELECT * FROM discovery_candidates WHERE {clause}
            ORDER BY (status = 'excluded'), confidence DESC, full_name
            LIMIT ? OFFSET ?
            """,
            (*params, limit, offset),
        )
        return [self._decode_discovery_candidate(row) for row in rows], int(
            total["count"] if total else 0
        )

    def discovery_candidates_by_id(
        self, run_id: str, candidate_ids: Sequence[str]
    ) -> list[dict[str, Any]]:
        unique = list(dict.fromkeys(str(item) for item in candidate_ids if item))
        if not unique:
            return []
        placeholders = ",".join("?" for _ in unique)
        rows = self._rows(
            f"""
            SELECT * FROM discovery_candidates
            WHERE run_id = ? AND id IN ({placeholders})
            ORDER BY confidence DESC, full_name
            """,
            (run_id, *unique),
        )
        return [self._decode_discovery_candidate(row) for row in rows]

    def set_discovery_candidate_status(
        self, run_id: str, candidate_ids: Sequence[str], status: str
    ) -> int:
        if status not in {"new", "approved", "rejected", "apollo_queued", "imported"}:
            raise ValueError("Invalid discovery candidate status")
        unique = list(dict.fromkeys(str(item) for item in candidate_ids if item))
        if not unique:
            return 0
        placeholders = ",".join("?" for _ in unique)
        with self.transaction() as conn:
            cursor = conn.execute(
                f"""
                UPDATE discovery_candidates SET status = ?, updated_at = ?
                WHERE run_id = ? AND id IN ({placeholders}) AND status <> 'excluded'
                """,
                (status, to_utc_iso(), run_id, *unique),
            )
            return int(cursor.rowcount)

    # Research graph and context layer

    @staticmethod
    def _decode_research_entity(row: dict[str, Any]) -> dict[str, Any]:
        result = dict(row)
        result["properties"] = json.loads(result.pop("properties_json", "{}") or "{}")
        result["confidence"] = float(result.get("confidence") or 0)
        result["source_count"] = int(result.get("source_count") or 0)
        return result

    @staticmethod
    def _decode_research_edge(row: dict[str, Any]) -> dict[str, Any]:
        result = dict(row)
        result["properties"] = json.loads(result.pop("properties_json", "{}") or "{}")
        result["confidence"] = float(result.get("confidence") or 0)
        return result

    def upsert_research_entity(
        self,
        *,
        entity_type: str,
        canonical_key: str,
        name: str = "",
        properties: dict[str, Any] | None = None,
        confidence: float = 0,
        workspace_id: str = "local",
    ) -> str:
        entity_type = clean_text(entity_type).lower()
        canonical_key = clean_text(canonical_key).lower()
        workspace_id = clean_text(workspace_id) or "local"
        if not entity_type or not canonical_key:
            raise ValueError("Research entities require a type and canonical key")
        now = to_utc_iso()
        with self.transaction(immediate=True) as conn:
            existing = conn.execute(
                """
                SELECT * FROM research_entities
                WHERE workspace_id = ? AND entity_type = ? AND canonical_key = ?
                """,
                (workspace_id, entity_type, canonical_key),
            ).fetchone()
            if existing:
                current = json.loads(existing["properties_json"] or "{}")
                current.update(properties or {})
                conn.execute(
                    """
                    UPDATE research_entities
                    SET name = ?, properties_json = ?, confidence = ?,
                        source_count = source_count + 1, last_seen_at = ?
                    WHERE id = ?
                    """,
                    (
                        clean_text(name) or existing["name"],
                        json.dumps(current, ensure_ascii=False, default=str),
                        max(float(existing["confidence"] or 0), float(confidence or 0)),
                        now,
                        existing["id"],
                    ),
                )
                return str(existing["id"])
            entity_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO research_entities (
                    id, workspace_id, entity_type, canonical_key, name,
                    properties_json, confidence, source_count, first_seen_at, last_seen_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    entity_id,
                    workspace_id,
                    entity_type,
                    canonical_key,
                    clean_text(name),
                    json.dumps(properties or {}, ensure_ascii=False, default=str),
                    max(0.0, min(1.0, float(confidence or 0))),
                    now,
                    now,
                ),
            )
            return entity_id

    def upsert_research_edge(
        self,
        *,
        source_entity_id: str,
        target_entity_id: str,
        relation_type: str,
        properties: dict[str, Any] | None = None,
        confidence: float = 0,
        evidence_url: str = "",
        workspace_id: str = "local",
    ) -> str:
        relation_type = clean_text(relation_type).upper()
        workspace_id = clean_text(workspace_id) or "local"
        if not source_entity_id or not target_entity_id or not relation_type:
            raise ValueError("Research edges require source, target and relation")
        now = to_utc_iso()
        with self.transaction(immediate=True) as conn:
            existing = conn.execute(
                """
                SELECT * FROM research_edges
                WHERE workspace_id = ? AND source_entity_id = ?
                  AND target_entity_id = ? AND relation_type = ?
                """,
                (workspace_id, source_entity_id, target_entity_id, relation_type),
            ).fetchone()
            if existing:
                current = json.loads(existing["properties_json"] or "{}")
                current.update(properties or {})
                conn.execute(
                    """
                    UPDATE research_edges
                    SET properties_json = ?, confidence = ?, evidence_url = ?, last_seen_at = ?
                    WHERE id = ?
                    """,
                    (
                        json.dumps(current, ensure_ascii=False, default=str),
                        max(float(existing["confidence"] or 0), float(confidence or 0)),
                        clean_text(evidence_url) or existing["evidence_url"],
                        now,
                        existing["id"],
                    ),
                )
                return str(existing["id"])
            edge_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO research_edges (
                    id, workspace_id, source_entity_id, target_entity_id,
                    relation_type, properties_json, confidence, evidence_url,
                    first_seen_at, last_seen_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    edge_id,
                    workspace_id,
                    source_entity_id,
                    target_entity_id,
                    relation_type,
                    json.dumps(properties or {}, ensure_ascii=False, default=str),
                    max(0.0, min(1.0, float(confidence or 0))),
                    clean_text(evidence_url),
                    now,
                    now,
                ),
            )
            return edge_id

    def add_research_observation(
        self,
        *,
        entity_id: str,
        source_url: str,
        evidence: dict[str, Any],
        run_id: str | None = None,
        candidate_id: str | None = None,
        workspace_id: str = "local",
    ) -> str:
        payload = json.dumps(evidence or {}, ensure_ascii=False, sort_keys=True, default=str)
        digest = hashlib.sha256(f"{clean_text(source_url)}\n{payload}".encode("utf-8")).hexdigest()
        observation_id = str(uuid.uuid4())
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO research_observations (
                    id, workspace_id, run_id, candidate_id, entity_id,
                    source_url, evidence_hash, evidence_json, observed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT DO NOTHING
                """,
                (
                    observation_id,
                    clean_text(workspace_id) or "local",
                    run_id,
                    candidate_id,
                    entity_id,
                    clean_text(source_url),
                    digest,
                    payload,
                    to_utc_iso(),
                ),
            )
        return observation_id

    def research_graph(
        self,
        *,
        run_id: str = "",
        query: str = "",
        limit: int = 250,
        workspace_id: str = "local",
    ) -> dict[str, Any]:
        limit = max(1, min(500, int(limit)))
        workspace_id = clean_text(workspace_id) or "local"
        params: list[Any] = [workspace_id]
        where = ["e.workspace_id = ?"]
        if run_id:
            where.append(
                "e.id IN (SELECT entity_id FROM research_observations WHERE workspace_id = ? AND run_id = ?)"
            )
            params.extend([workspace_id, run_id])
        if query:
            token = self._like(clean_text(query))
            where.append(
                "(lower(e.name) LIKE lower(?) ESCAPE '\\' OR lower(e.properties_json) LIKE lower(?) ESCAPE '\\')"
            )
            params.extend([token, token])
        nodes = self._rows(
            f"""
            SELECT e.* FROM research_entities e
            WHERE {' AND '.join(where)}
            ORDER BY e.last_seen_at DESC LIMIT ?
            """,
            (*params, limit),
        )
        node_ids = [row["id"] for row in nodes]
        edges: list[dict[str, Any]] = []
        if node_ids:
            placeholders = ",".join("?" for _ in node_ids)
            edge_rows = self._rows(
                f"""
                SELECT * FROM research_edges
                WHERE workspace_id = ?
                  AND source_entity_id IN ({placeholders})
                  AND target_entity_id IN ({placeholders})
                ORDER BY last_seen_at DESC LIMIT ?
                """,
                (workspace_id, *node_ids, *node_ids, limit * 3),
            )
            edges = [self._decode_research_edge(row) for row in edge_rows]
        decoded_nodes = [self._decode_research_entity(row) for row in nodes]
        by_type: dict[str, int] = {}
        by_relation: dict[str, int] = {}
        for node in decoded_nodes:
            by_type[node["entity_type"]] = by_type.get(node["entity_type"], 0) + 1
        for edge in edges:
            by_relation[edge["relation_type"]] = by_relation.get(edge["relation_type"], 0) + 1
        return {
            "nodes": decoded_nodes,
            "edges": edges,
            "stats": {
                "nodes": len(decoded_nodes),
                "edges": len(edges),
                "by_type": by_type,
                "by_relation": by_relation,
            },
        }

    # Template and expert library

    def import_templates(self, items: list[dict[str, Any]], *, preserve_existing: bool = False) -> int:
        imported = 0
        with self.transaction(immediate=True):
            for item in items:
                if not isinstance(item, dict):
                    raise ValueError("Every template must be an object")
                written = self.upsert_template(item, preserve_existing=preserve_existing)
                imported += int(written) if preserve_existing else 1
        return imported

    def upsert_template(self, item: dict[str, Any], *, preserve_existing: bool = False) -> bool:
        validate_template_fields(item)
        now = to_utc_iso()
        conflict = "ON CONFLICT(id) DO NOTHING" if preserve_existing else """
ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name, category = excluded.category, route = excluded.route,
                    stage = excluded.stage, variant_id = excluded.variant_id,
                    subject_template = excluded.subject_template,
                    body_template = excluded.body_template, tags_json = excluded.tags_json,
                    source_ref = excluded.source_ref, provenance_json = excluded.provenance_json,
                    version_no = email_templates.version_no + 1,
                    active = excluded.active, updated_at = excluded.updated_at
                WHERE email_templates.name <> excluded.name
                   OR email_templates.category <> excluded.category
                   OR email_templates.route <> excluded.route
                   OR email_templates.stage <> excluded.stage
                   OR email_templates.variant_id <> excluded.variant_id
                   OR email_templates.subject_template <> excluded.subject_template
                   OR email_templates.body_template <> excluded.body_template
                   OR email_templates.tags_json <> excluded.tags_json
                   OR email_templates.source_ref <> excluded.source_ref
                   OR email_templates.provenance_json <> excluded.provenance_json
                   OR email_templates.active <> excluded.active
        """
        with self.transaction() as conn:
            cursor = conn.execute(
                f"""
                INSERT INTO email_templates (
                    id, name, category, route, stage, variant_id, subject_template,
                    body_template, tags_json, source_ref, provenance_json, version_no,
                    active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                {conflict}
                """,
                (
                    clean_text(item["id"]),
                    clean_text(item["name"]),
                    clean_text(item.get("category")) or "*",
                    clean_text(item.get("route")) or "*",
                    clean_text(item["stage"]),
                    clean_text(item["variant_id"]),
                    str(item["subject_template"]),
                    str(item["body_template"]),
                    json.dumps(item.get("tags") or [], ensure_ascii=False),
                    clean_text(item.get("source_ref")),
                    json.dumps(item.get("provenance") or {}, ensure_ascii=False),
                    int(item.get("version_no") or 1),
                    int(bool(item.get("active", True))),
                    now,
                    now,
                ),
            )
        return cursor.rowcount == 1

    def matching_templates(
        self, *, stage: str, route: str, category: str, variant_id: str
    ) -> list[dict[str, Any]]:
        return self._rows(
            """
            SELECT * FROM email_templates
            WHERE active = 1 AND stage = ? AND variant_id = ?
              AND route IN (?, '*') AND category IN (?, '*')
            ORDER BY (route = ?) DESC, (category = ?) DESC, updated_at DESC
            """,
            (stage, variant_id, route, category, route, category),
        )

    def list_templates(
        self, *, limit: int = 100, offset: int = 0, active_only: bool = True
    ) -> tuple[list[dict[str, Any]], int]:
        where = " WHERE active = 1" if active_only else ""
        total = self.connection.execute(
            f"SELECT COUNT(*) AS count FROM email_templates{where}"
        ).fetchone()
        rows = self._rows(
            f"""
            SELECT * FROM email_templates{where}
            ORDER BY stage, route, variant_id, name LIMIT ? OFFSET ?
            """,
            (limit, offset),
        )
        for row in rows:
            row["tags"] = json.loads(row.get("tags_json") or "[]")
            row["provenance"] = json.loads(row.get("provenance_json") or "{}")
            row["active"] = bool(row.get("active"))
        return rows, int(total["count"] if total else 0)

    def add_expert_chunk(
        self,
        *,
        document_name: str,
        content: str,
        expert_name: str = "",
        tags: str = "",
        source_ref: str = "",
        source_url: str = "",
        source_type: str = "notes",
        rights_basis: str = "user_provided",
    ) -> bool:
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        chunk_id = str(uuid.uuid4())
        with self.transaction() as conn:
            cursor = conn.execute(
                """
                INSERT INTO expert_chunks (
                    id, document_name, expert_name, content, tags, source_ref,
                    source_url, source_type, rights_basis, content_sha256, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT DO NOTHING
                """,
                (
                    chunk_id,
                    clean_text(document_name),
                    clean_text(expert_name),
                    content.strip(),
                    clean_text(tags),
                    clean_text(source_ref),
                    clean_text(source_url),
                    clean_text(source_type) or "notes",
                    clean_text(rights_basis) or "user_provided",
                    digest,
                    to_utc_iso(),
                ),
            )
            inserted = cursor.rowcount == 1
            if inserted and self.fts_enabled:
                conn.execute(
                    """
                    INSERT INTO expert_chunks_fts (
                        chunk_id, document_name, expert_name, content, tags
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (chunk_id, document_name, expert_name, content, tags),
                )
        return inserted

    def search_expert_chunks(self, query: str, *, limit: int = 4) -> list[dict[str, Any]]:
        tokens = re.findall(r"[A-Za-z0-9]{3,}", query.lower())
        if self.fts_enabled and tokens:
            expression = " OR ".join(f'"{token}"' for token in tokens[:12])
            try:
                rows = self._rows(
                    """
                    SELECT e.*, bm25(expert_chunks_fts) AS rank
                    FROM expert_chunks_fts
                    JOIN expert_chunks e ON e.id = expert_chunks_fts.chunk_id
                    WHERE expert_chunks_fts MATCH ? ORDER BY rank LIMIT ?
                    """,
                    (expression, limit),
                )
                if rows:
                    return rows
            except sqlite3.OperationalError:
                pass
        if not tokens:
            return self._rows(
                "SELECT * FROM expert_chunks ORDER BY created_at DESC LIMIT ?", (limit,)
            )
        clauses = " OR ".join("lower(content) LIKE ?" for _ in tokens[:6])
        return self._rows(
            f"SELECT * FROM expert_chunks WHERE {clauses} ORDER BY created_at DESC LIMIT ?",
            (*[f"%{token}%" for token in tokens[:6]], limit),
        )

    def expert_source_summary(self) -> dict[str, int]:
        row = self.connection.execute(
            """
            SELECT COUNT(DISTINCT document_name) AS documents, COUNT(*) AS chunks
            FROM expert_chunks
            """
        ).fetchone()
        return {
            "documents": int(row["documents"] or 0) if row else 0,
            "chunks": int(row["chunks"] or 0) if row else 0,
        }
