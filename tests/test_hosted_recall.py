"""S-06.03.06: the sent-mail recall index survives a wiped app disk.

The index holds redacted copies of sent mail and the owner's forget choices.
On a hosted install it lives in the hosted database. A forget must stay
forgotten after a restart, and one workspace never sees or overwrites
another workspace's rows.
"""
from __future__ import annotations

import os
import shutil
import threading
import uuid
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from offsetx_apollo_builder.ai.recall import Redactor, SentMailIndex
from offsetx_apollo_builder.api.app import create_app
from offsetx_apollo_builder.api.config import AppSettings
from offsetx_apollo_builder.api.storage_readiness import describe_storage_readiness
from offsetx_apollo_builder.db.inventory import LATER, STORES

PG_URL = os.getenv("OFF_CRM_TEST_POSTGRES_URL")


def _message(message_id: str, subject: str, body: str, contact: str = "c1") -> dict:
    return {
        "id": message_id,
        "direction": "outbound",
        "subject": subject,
        "body": body,
        "campaign_contact_id": contact,
        "stage": "intro",
        "sent_at": f"2026-12-0{len(message_id) % 9 + 1}T10:00:00Z",
    }


def _index(index: SentMailIndex, message: dict, workspace: str) -> None:
    assert index.index_message(message, redactor=Redactor(), workspace_id=workspace) is not None


def _exercise_restart_survival(target: str, folder: Path) -> None:
    """Save through the real index, delete the app folder, reopen, check."""
    folder.mkdir(parents=True, exist_ok=True)
    first = SentMailIndex(folder / "ai_recall.db", database_target=target)
    _index(first, _message("m-keep", "Freight quote", "Cold chain pallets to Pune"), "alpha")
    _index(first, _message("m-forget", "Freight follow up", "Pallets again", "c2"), "alpha")
    _index(first, _message("m-contact", "Warehouse intro", "Bonded warehouse", "c3"), "alpha")
    first.mark_replied("m-keep", workspace_id="alpha")
    assert first.forget_message("m-forget", workspace_id="alpha") == 1
    assert first.forget_contact("c3", workspace_id="alpha") == 1
    first.close()
    assert not (folder / "ai_recall.db").exists(), "hosted mode wrote a local file"
    shutil.rmtree(folder)
    folder.mkdir()

    second = SentMailIndex(folder / "ai_recall.db", database_target=target)
    try:
        found = second.search("pallets", workspace_id="alpha")
        assert [item.message_id for item in found] == ["m-keep"]
        assert found[0].got_reply is True
        assert second.search("pallets", workspace_id="alpha", replied_only=True)[0].message_id == "m-keep"
        assert second.search("warehouse", workspace_id="alpha") == []
        assert [item.message_id for item in second.recent(workspace_id="alpha")] == ["m-keep"]
        assert second.stats("alpha")["indexed"] == 1
        assert second.stats("alpha")["replied"] == 1
        assert second.clear(workspace_id="alpha") == 1
    finally:
        second.close()
    third = SentMailIndex(folder / "ai_recall.db", database_target=target)
    try:
        assert third.stats("alpha")["indexed"] == 0
    finally:
        third.close()
    assert not (folder / "ai_recall.db").exists()


def _exercise_workspace_isolation(target: str, folder: Path) -> None:
    index = SentMailIndex(folder / "ai_recall.db", database_target=target)
    try:
        _index(index, _message("a-1", "Alpha pallets", "alpha only"), "alpha")
        _index(index, _message("b-1", "Beta pallets", "beta only"), "beta")
        assert [i.message_id for i in index.search("pallets", workspace_id="alpha")] == ["a-1"]
        assert [i.message_id for i in index.search("pallets", workspace_id="beta")] == ["b-1"]
        # Another workspace's forget and clear touch nothing of alpha's.
        assert index.forget_message("a-1", workspace_id="beta") == 0
        assert index.clear(workspace_id="beta") == 1
        assert index.stats("alpha")["indexed"] == 1
        # The same message id from another workspace is refused, not merged.
        with pytest.raises(ValueError, match="another workspace"):
            _index(index, _message("a-1", "Stolen", "beta rewrites alpha"), "beta")
        assert index.search("pallets", workspace_id="alpha")[0].subject == "Alpha pallets"
    finally:
        index.close()


def _exercise_search_input_is_text(target: str, folder: Path) -> None:
    """Search syntax a person types is text, never an operator or an error."""
    index = SentMailIndex(folder / "ai_recall.db", database_target=target)
    try:
        _index(index, _message("q-1", "Pallets OR NOT", "quote: 'x' & (y) | z"), "alpha")
        for query in ('pallets OR', 'NOT "', "a & b | !c", "(((", "-pallets", "o'brien", "*"):
            index.search(query, workspace_id="alpha")
        assert index.search("pallets", workspace_id="alpha")[0].message_id == "q-1"
    finally:
        index.close()


# ── a SQLite file standing in for the hosted database ───────────────────────


def test_hosted_recall_survives_restart_and_folder_removal(tmp_path):
    durable = tmp_path / "durable"
    durable.mkdir()
    _exercise_restart_survival(str(durable / "shared.db"), tmp_path / "app")


def test_hosted_recall_is_workspace_scoped(tmp_path):
    _exercise_workspace_isolation(str(tmp_path / "shared.db"), tmp_path / "app")


def test_hosted_recall_search_treats_typed_syntax_as_text(tmp_path):
    _exercise_search_input_is_text(str(tmp_path / "shared.db"), tmp_path / "app")


def test_hosted_recall_does_not_fall_back_to_a_local_file(tmp_path):
    broken = tmp_path / "broken.db"
    broken.write_text("not an sqlite file", encoding="utf-8")
    local = tmp_path / "app" / "ai_recall.db"
    with pytest.raises(Exception) as caught:
        index = SentMailIndex(local, database_target=str(broken))
        _index(index, _message("m-1", "Hi", "there"), "alpha")
    assert "not a database" in str(caught.value)
    assert not local.exists()


def test_inventory_and_readiness_call_recall_hosted(tmp_path, monkeypatch):
    recall = next(item for item in STORES if item.name == "Sent-mail recall")
    assert recall.hosted != LATER
    assert "hosted database" in recall.hosted
    data = tmp_path / "data"
    settings = _settings(tmp_path, data, Fernet.generate_key().decode("ascii"))
    stores = describe_storage_readiness(settings, hosted=True)["stores"]
    assert {"name": "Sent-mail recall", "durability": "hosted_database"} in stores


# ── the real application ───────────────────────────────────────────────────


def _settings(tmp_path: Path, data: Path, key: str) -> AppSettings:
    return AppSettings(
        project_root=Path.cwd(),
        database_path=data / "outreach.db",
        data_dir=data,
        export_dir=data / "exports",
        frontend_dist=tmp_path / "missing",
        host="127.0.0.1",
        secrets_key=key,
        api_token="hosted-recall-test-" + "a" * 36,
        allowed_hosts=("testserver",),
    )


def test_hosted_app_keeps_recall_and_forget_across_restart(tmp_path, monkeypatch):
    target = str(tmp_path / "durable" / "shared.db")
    Path(target).parent.mkdir()
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setenv("OFFSETX_DATABASE_URL", target)
    monkeypatch.setenv("OFFSETX_SECRETS_KEY", key)
    data = tmp_path / "ephemeral"
    settings = _settings(tmp_path, data, key)

    first = create_app(settings)
    with TestClient(first, headers={"X-Offsetx-Token": settings.api_token}) as client:
        _index(first.state.ai_recall, _message("m-1", "Pallet quote", "Pune lanes"), "local")
        _index(first.state.ai_recall, _message("m-2", "Pallet again", "Forget me", "c2"), "local")
        response = client.post("/api/v1/ai/recall/forget", json={"message_id": "m-2"})
        assert response.status_code == 200, response.text
        assert response.json()["removed"] == 1
    assert not (data / "ai_recall.db").exists()
    shutil.rmtree(data)

    second = create_app(settings)
    with TestClient(second, headers={"X-Offsetx-Token": settings.api_token}) as client:
        assert client.get("/health/ready").status_code == 200
        response = client.post("/api/v1/ai/recall/search", json={"query": "pallet"})
        assert response.status_code == 200, response.text
        ids = [item["message_id"] for item in response.json()["results"]]
        assert ids == ["m-1"]


def test_hosted_app_refuses_to_ignore_an_old_local_recall_file(tmp_path, monkeypatch):
    target = str(tmp_path / "durable" / "shared.db")
    Path(target).parent.mkdir()
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setenv("OFFSETX_DATABASE_URL", target)
    monkeypatch.setenv("OFFSETX_SECRETS_KEY", key)
    data = tmp_path / "ephemeral"
    data.mkdir()
    old = SentMailIndex(data / "ai_recall.db")
    _index(old, _message("old-1", "Old mail", "kept locally"), "local")
    old.close()
    with pytest.raises(ValueError, match="ai_recall"):
        create_app(_settings(tmp_path, data, key))
    assert (data / "ai_recall.db").exists(), "the refusal must not delete the old file"


# ── real PostgreSQL ────────────────────────────────────────────────────────

pg_only = pytest.mark.skipif(not PG_URL, reason="needs OFF_CRM_TEST_POSTGRES_URL")


@pytest.fixture
def pg_target():
    import psycopg

    schema = "recall_" + uuid.uuid4().hex[:12]
    with psycopg.connect(PG_URL, autocommit=True) as con:
        con.execute(f'CREATE SCHEMA "{schema}"')
    yield PG_URL + ("&" if "?" in PG_URL else "?") + "options=-csearch_path%3D" + schema
    with psycopg.connect(PG_URL, autocommit=True) as con:
        con.execute(f'DROP SCHEMA "{schema}" CASCADE')


@pg_only
def test_postgres_recall_survives_restart_and_keeps_forget(pg_target, tmp_path):
    _exercise_restart_survival(pg_target, tmp_path / "app")


@pg_only
def test_postgres_recall_is_workspace_scoped(pg_target, tmp_path):
    _exercise_workspace_isolation(pg_target, tmp_path / "app")


@pg_only
def test_postgres_recall_search_treats_typed_syntax_as_text(pg_target, tmp_path):
    _exercise_search_input_is_text(pg_target, tmp_path / "app")


@pg_only
def test_postgres_recall_concurrent_writers_cannot_take_another_workspaces_row(pg_target, tmp_path):
    """Two app instances race to index one message id for two workspaces.

    Exactly one workspace owns the row afterwards, and its text is its own.
    """
    first = SentMailIndex(tmp_path / "a.db", database_target=pg_target)
    second = SentMailIndex(tmp_path / "b.db", database_target=pg_target)
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def write(index: SentMailIndex, workspace: str) -> None:
        barrier.wait()
        try:
            for _ in range(20):
                _index(index, _message("race", f"{workspace} pallets", workspace), workspace)
        except ValueError as exc:
            errors.append(exc)

    threads = [
        threading.Thread(target=write, args=(first, "alpha")),
        threading.Thread(target=write, args=(second, "beta")),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    try:
        owners = [w for w in ("alpha", "beta") if first.stats(w)["indexed"] == 1]
        assert len(owners) == 1
        winner = owners[0]
        result = first.search("pallets", workspace_id=winner)
        assert [item.body for item in result] == [winner]
        assert errors, "the losing workspace was not told"
    finally:
        first.close()
        second.close()


# ── moving an existing local index into the hosted database ────────────────


def _local_source(data: Path) -> Path:
    """A local index with a reply flag and a forget the owner already made."""
    source = data / "ai_recall.db"
    local = SentMailIndex(source)
    _index(local, _message("m-keep", "Freight quote", "Pallets to Pune"), "alpha")
    _index(local, _message("m-gone", "Freight again", "Pallets, forgotten", "c2"), "alpha")
    local.mark_replied("m-keep", workspace_id="alpha")
    local.forget_message("m-gone", workspace_id="alpha")
    local.close()
    return source


def _import(source: Path, archive: Path) -> int:
    from offsetx_apollo_builder import db_cli

    return db_cli.main([
        "import-content", "--kind", "recall", "--source", str(source),
        "--archive", str(archive), "--yes",
    ])


def _check_imported(target: str, source: Path, archive: Path, folder: Path) -> None:
    import sqlite3

    hosted = SentMailIndex(folder / "ai_recall.db", database_target=target)
    try:
        found = hosted.search("pallets", workspace_id="alpha")
        assert [(i.message_id, i.got_reply) for i in found] == [("m-keep", True)]
    finally:
        hosted.close()
    with sqlite3.connect(source) as conn:
        assert conn.execute("SELECT count(*) FROM sent_mail").fetchone()[0] == 0
        # The redacted text must not stay behind in the search side table.
        assert conn.execute("SELECT count(*) FROM sent_mail_fts").fetchone()[0] == 0
    with sqlite3.connect(archive) as conn:
        assert conn.execute("SELECT count(*) FROM sent_mail").fetchone()[0] == 1
    assert archive.stat().st_mode & 0o777 == 0o600


def test_import_moves_local_recall_into_hosted_sqlite(tmp_path, monkeypatch):
    target = tmp_path / "hosted.db"
    monkeypatch.setenv("OFFSETX_DATABASE_URL", str(target))
    monkeypatch.setenv("OFFSETX_SECRETS_KEY", Fernet.generate_key().decode())
    source = _local_source(tmp_path / "local")
    archive = tmp_path / "private" / "recall.sqlite"
    assert _import(source, archive) == 0
    _check_imported(str(target), source, archive, tmp_path / "app")
    # The emptied source no longer blocks a hosted start.
    from offsetx_apollo_builder.db.content_import import check_local_content
    check_local_content(source.parent)
    # A retry of the same import changes nothing and succeeds.
    assert _import(source, tmp_path / "private" / "recall-2.sqlite") == 0
    _check_imported(str(target), source, archive, tmp_path / "app")


def test_import_refuses_a_conflicting_hosted_index_and_keeps_both(tmp_path, monkeypatch):
    import sqlite3

    target = tmp_path / "hosted.db"
    monkeypatch.setenv("OFFSETX_DATABASE_URL", str(target))
    monkeypatch.setenv("OFFSETX_SECRETS_KEY", Fernet.generate_key().decode())
    hosted = SentMailIndex(tmp_path / "app" / "ai_recall.db", database_target=str(target))
    _index(hosted, _message("other", "Hosted already", "different pallets"), "alpha")
    hosted.close()
    source = _local_source(tmp_path / "local")
    assert _import(source, tmp_path / "private" / "recall.sqlite") == 2
    with sqlite3.connect(source) as conn:
        assert conn.execute("SELECT count(*) FROM sent_mail").fetchone()[0] == 1
    hosted = SentMailIndex(tmp_path / "app" / "ai_recall.db", database_target=str(target))
    try:
        assert [i.message_id for i in hosted.search("pallets", workspace_id="alpha")] == ["other"]
    finally:
        hosted.close()


@pg_only
def test_import_moves_local_recall_into_postgres(pg_target, tmp_path, monkeypatch):
    monkeypatch.setenv("OFFSETX_DATABASE_URL", pg_target)
    monkeypatch.setenv("OFFSETX_SECRETS_KEY", Fernet.generate_key().decode())
    source = _local_source(tmp_path / "local")
    archive = tmp_path / "private" / "recall.sqlite"
    assert _import(source, archive) == 0
    _check_imported(pg_target, source, archive, tmp_path / "app")


# ── cold-review findings (D-582 to D-585) ──────────────────────────────────


def _close_during_writes(target: str, folder: Path) -> None:
    """D-582: close() during a hosted write deadlocked both threads."""
    index = SentMailIndex(folder / "ai_recall.db", database_target=target)
    stop = threading.Event()
    failures: list[BaseException] = []

    def writer(n: int) -> None:
        i = 0
        while not stop.is_set():
            i += 1
            try:
                _index(index, _message(f"w{n}-{i}", "Pallets", "loop"), "alpha")
                index.forget_message(f"w{n}-{i}", workspace_id="alpha")
            except BaseException as exc:  # a closed-then-reopened write may fail; it must not hang
                failures.append(exc)

    def closer() -> None:
        for _ in range(60):
            index.close()

    workers = [threading.Thread(target=writer, args=(n,), daemon=True) for n in range(3)]
    for worker in workers:
        worker.start()
    closing_thread = threading.Thread(target=closer, daemon=True)
    closing_thread.start()
    closing_thread.join(timeout=20)
    stop.set()
    for worker in workers:
        worker.join(timeout=20)
    hung = [t for t in [closing_thread, *workers] if t.is_alive()]
    assert not hung, "close() and a write waited on each other forever"
    index.close()


def test_hosted_recall_close_during_writes_does_not_hang(tmp_path):
    _close_during_writes(str(tmp_path / "shared.db"), tmp_path / "app")


@pg_only
def test_postgres_recall_close_during_writes_does_not_hang(pg_target, tmp_path):
    _close_during_writes(pg_target, tmp_path / "app")


def test_zero_byte_local_recall_file_does_not_block_hosted_start(tmp_path):
    """D-583: an empty file holds no rows, so there is nothing to migrate."""
    from offsetx_apollo_builder.db.content_import import check_local_content

    (tmp_path / "ai_recall.db").write_bytes(b"")
    check_local_content(tmp_path)


def test_import_leaves_no_redacted_text_in_the_source_file(tmp_path, monkeypatch):
    """D-584: deleted rows stayed readable in the source file's free pages."""
    monkeypatch.setenv("OFFSETX_DATABASE_URL", str(tmp_path / "hosted.db"))
    monkeypatch.setenv("OFFSETX_SECRETS_KEY", Fernet.generate_key().decode())
    source = tmp_path / "local" / "ai_recall.db"
    local = SentMailIndex(source)
    for n in range(40):
        _index(local, _message(f"s-{n}", "Quote", "Zanzibarquokka cargo " * 20), "alpha")
    local.close()
    assert _import(source, tmp_path / "private" / "recall.sqlite") == 0
    for path in source.parent.glob("ai_recall.db*"):
        assert b"Zanzibarquokka" not in path.read_bytes(), path.name


def test_import_finishes_for_a_source_without_the_search_table(tmp_path, monkeypatch):
    """D-585: a source lacking sent_mail_fts failed every retry after the hosted commit."""
    import sqlite3

    monkeypatch.setenv("OFFSETX_DATABASE_URL", str(tmp_path / "hosted.db"))
    monkeypatch.setenv("OFFSETX_SECRETS_KEY", Fernet.generate_key().decode())
    source = _local_source(tmp_path / "local")
    with sqlite3.connect(source) as conn:
        conn.execute("DROP TABLE sent_mail_fts")
    assert _import(source, tmp_path / "private" / "recall.sqlite") == 0
    with sqlite3.connect(source) as conn:
        assert conn.execute("SELECT count(*) FROM sent_mail").fetchone()[0] == 0
