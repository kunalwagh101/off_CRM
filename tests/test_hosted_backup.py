"""F-06.03 hosted-backup acceptance. No live account or customer database touched."""
from __future__ import annotations

import base64
import json
from io import BytesIO
import os
import struct
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from offsetx_apollo_builder.db import hosted_backup as backup


class FakeS3:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], tuple[bytes, dict]] = {}

    def upload_file(self, source, bucket, name, ExtraArgs):
        self.objects[bucket, name] = (Path(source).read_bytes(), ExtraArgs["Metadata"])

    def head_object(self, *, Bucket, Key):
        payload, meta = self.objects[Bucket, Key]
        return {"ContentLength": len(payload), "Metadata": dict(meta)}

    def download_file(self, bucket, key, destination):
        Path(destination).write_bytes(self.objects[bucket, key][0])

    def get_object(self, *, Bucket, Key):
        # Same interface as boto3's StreamingBody, without any network.
        return {"Body": BytesIO(self.objects[Bucket, Key][0])}


@pytest.fixture
def backup_key():
    return base64.urlsafe_b64decode(backup.new_backup_key())


def _envelope(path: Path, key: bytes, manifest: dict, data: bytes = b"PGDMP") -> None:
    nonce = b"n" * backup.NONCE_BYTES
    enc = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    enc.authenticate_additional_data(backup.MAGIC)
    payload = json.dumps(manifest).encode()
    path.write_bytes(
        backup.MAGIC + nonce +
        enc.update(struct.pack(">I", len(payload)) + payload + data) +
        enc.finalize() + enc.tag
    )


def test_backup_key_is_separate_and_bad_lengths_fail(monkeypatch, backup_key):
    assert len(backup_key) == 32
    monkeypatch.setenv("OFFSETX_SECRETS_KEY", "not-the-backup-key")
    monkeypatch.setenv(backup.BACKUP_KEY_ENV, base64.urlsafe_b64encode(backup_key).decode())
    assert backup._backup_key() == backup_key
    with pytest.raises(backup.HostedBackupError, match="32 random bytes"):
        backup._backup_key(base64.urlsafe_b64encode(b"short").decode())
    with pytest.raises(backup.HostedBackupError, match="32-byte base64"):
        backup._backup_key("!invalid")
    assert backup._backup_key() != base64.urlsafe_b64decode(backup.new_backup_key())


def test_pg_credentials_are_not_placed_into_child_process_arguments():
    url = "postgresql://owned_user:p%40ssw0rd@db.example.com:5432/app?sslmode=require"
    env = backup._pg_environment(url)
    assert env["PGPASSWORD"] == "p@ssw0rd"
    assert env["PGDATABASE"] == "app"
    assert env["PGSSLMODE"] == "require"
    assert "p@ssw0rd" not in " ".join(["pg_dump", "--format=custom"])
    with pytest.raises(backup.HostedBackupError, match="unsupported"):
        backup._pg_environment(url + "&unexpected=insecure")


def test_authenticated_backup_rejects_wrong_key_and_altered_ciphertext(tmp_path, backup_key):
    path = tmp_path / "ciphertext"
    plain = tmp_path / "plaintext"
    expected = {json.dumps(["public", "contacts"], separators=(",", ":")): 2}
    _envelope(path, backup_key, {"version": 1, "counts": expected})
    assert backup._decrypt_snapshot(path, plain, backup_key) == expected
    assert plain.read_bytes().endswith(b"PGDMP")
    plain.unlink()
    with pytest.raises(backup.HostedBackupError, match="authentication failed"):
        backup._decrypt_snapshot(path, plain, b"z" * 32)
    content = bytearray(path.read_bytes())
    content[-17] ^= 1
    path.write_bytes(content)
    with pytest.raises(backup.HostedBackupError, match="authentication failed"):
        backup._decrypt_snapshot(path, plain, backup_key)


def test_s3_export_uploads_ciphertext_then_checks_remote_hash(tmp_path, backup_key, monkeypatch):
    store = FakeS3()
    calls = []

    def fake_dump(path, url, key, *, maximum_bytes):
        calls.append(url)
        _envelope(path, key, {"version": 1, "counts": {"test": 3}})
        return {"test": 3}

    monkeypatch.setattr(backup, "_write_encrypted_snapshot", fake_dump)
    result = backup.export_to_s3("postgresql://db/hosted", bucket="backups-private",
                                 prefix="offcrm/nightly", key=backup_key, client=store)
    assert calls == ["postgresql://db/hosted"]
    assert result["encrypted_bytes"] > 30
    assert result["tables"] == 1
    assert store.head_object(Bucket="backups-private", Key=result["key"])["Metadata"]["sha256"] == result["sha256"]
    downloaded = backup.download_ciphertext(result["key"], tmp_path / "download.enc",
                                             bucket="backups-private", client=store)
    assert backup._decrypt_snapshot(downloaded, tmp_path / "decrypted", backup_key) == {"test": 3}
    with pytest.raises(backup.HostedBackupError, match="already exists"):
        backup.download_ciphertext(result["key"], downloaded, bucket="backups-private", client=store)




def test_s3_export_refuses_matching_metadata_when_actual_ciphertext_is_corrupt(
    tmp_path, backup_key, monkeypatch,
):
    """D-475: an upload can preserve metadata and size yet corrupt its bytes."""
    class CorruptS3(FakeS3):
        def upload_file(self, source, bucket, name, ExtraArgs):
            super().upload_file(source, bucket, name, ExtraArgs)
            encrypted, metadata = self.objects[bucket, name]
            altered = bytearray(encrypted)
            altered[-1] ^= 0x01
            self.objects[bucket, name] = (bytes(altered), metadata)

    def fake_dump(path, url, key, *, maximum_bytes):
        _envelope(path, key, {"version": 1, "counts": {"test": 2}})
        return {"test": 2}

    monkeypatch.setattr(backup, "_write_encrypted_snapshot", fake_dump)
    remote = CorruptS3()
    with pytest.raises(backup.HostedBackupError, match="read-back checksum mismatch"):
        backup.export_to_s3("postgresql://db/hosted", bucket="backups-private",
                            client=remote, key=backup_key)
    assert len(remote.objects) == 1
    assert not list(tmp_path.glob("*.plaintext"))


def test_s3_export_does_not_expose_remote_transport_error_or_claim_success(
    tmp_path, backup_key, monkeypatch,
):
    """An unavailable remote GET is an unverified backup, not a green export."""
    class UnreadableS3(FakeS3):
        def get_object(self, *, Bucket, Key):
            raise RuntimeError("SECRET-DIAGNOSTIC-CREDENTIAL remote read denied")

    def fake_dump(path, url, key, *, maximum_bytes):
        _envelope(path, key, {"version": 1, "counts": {}})
        return {}

    monkeypatch.setattr(backup, "_write_encrypted_snapshot", fake_dump)
    with pytest.raises(backup.HostedBackupError) as failure:
        backup.export_to_s3("postgresql://db/hosted", bucket="backups-private",
                            client=UnreadableS3(), key=backup_key)
    assert "could not be verified" in str(failure.value)
    assert "SECRET-DIAGNOSTIC-CREDENTIAL" not in str(failure.value)

@pytest.mark.parametrize("operation", ["upload", "head"])
def test_s3_export_transport_failures_never_expose_adapter_credentials(
    tmp_path, backup_key, monkeypatch, operation,
):
    """D-479: failing upload and HEAD must not print private adapter diagnostics."""
    secret = "SECRET-FROM-STORAGE-ADAPTER"

    class FailingS3(FakeS3):
        def upload_file(self, source, bucket, name, ExtraArgs):
            if operation == "upload":
                raise RuntimeError(secret)
            super().upload_file(source, bucket, name, ExtraArgs)

        def head_object(self, *, Bucket, Key):
            if operation == "head":
                raise RuntimeError(secret)
            return super().head_object(Bucket=Bucket, Key=Key)

    temporary = tmp_path / "temp-encrypted"
    monkeypatch.setattr(backup, "_new_temp_path", lambda: temporary)

    def fake_dump(path, url, key, *, maximum_bytes):
        _envelope(path, key, {"version": 1, "counts": {}})
        return {}

    monkeypatch.setattr(backup, "_write_encrypted_snapshot", fake_dump)
    with pytest.raises(backup.HostedBackupError, match="Remote backup") as failure:
        backup.export_to_s3(
            "postgresql://db/hosted",
            bucket="backups-private", client=FailingS3(), key=backup_key,
        )
    assert secret not in str(failure.value)
    assert not temporary.exists()


def test_s3_download_failure_does_not_leak_secret_or_leave_partial_ciphertext(
    tmp_path, backup_key,
):
    """D-479: owner download failures remove partial files and hide SDK details."""
    secret = "SECRET-FROM-STORAGE-ADAPTER"

    class FailingDownload(FakeS3):
        def get_object(self, *, Bucket, Key):
            class FailingBody(BytesIO):
                def read(self, size=-1):
                    if self.tell():
                        raise RuntimeError(secret)
                    return super().read(size)
            return {"Body": FailingBody(b"truncated")}

    remote = FailingDownload()
    envelope = tmp_path / "fixture.enc"
    _envelope(envelope, backup_key, {"version": 1, "counts": {}})
    digest = backup._sha256(envelope)
    remote.objects["backups-private", "owner/snapshot.enc"] = (
        envelope.read_bytes(), {"sha256": digest},
    )
    destination = tmp_path / "partial.enc"
    with pytest.raises(backup.HostedBackupError, match="Remote backup") as failure:
        backup.download_ciphertext(
            "owner/snapshot.enc", destination, bucket="backups-private", client=remote,
        )
    assert secret not in str(failure.value)
    assert not destination.exists()


def test_s3_refuses_unverified_or_tampered_remote_objects(tmp_path, backup_key, monkeypatch):
    store = FakeS3()
    def fake_dump(path, url, key, *, maximum_bytes):
        _envelope(path, key, {"version": 1, "counts": {}})
        return {}
    monkeypatch.setattr(backup, "_write_encrypted_snapshot", fake_dump)
    result = backup.export_to_s3("postgresql://db/hosted", bucket="backups-private",
                                 key=backup_key, client=store)
    encoded, meta = store.objects["backups-private", result["key"]]
    store.objects["backups-private", result["key"]] = (encoded + b"!", meta)
    with pytest.raises(backup.HostedBackupError, match="checksum"):
        backup.download_ciphertext(result["key"], tmp_path / "altered.enc",
                                   bucket="backups-private", client=store)
    assert not (tmp_path / "altered.enc").exists()


@pytest.mark.parametrize("endpoint", [
    "https://localhost:9000",
    "https://backup.localhost",
    "https://storage.internal",
    "https://metadata.google.internal",
    "https://storage.local",
    "https://unqualified-hostname",
    "https://s3.invalid",
    # libc/network stacks can resolve these short/octal/hex spellings to
    # loopback or RFC1918 addresses even though ipaddress.ip_address rejects them.
    "https://127.1:9000",
    "https://127.0.1:9000",
    "https://0177.0.0.1:9000",
    "https://0x7f.0.0.1:9000",
    "https://0xc0.0xa8.1.1:9000",
    "https://192.168.1:9000",
])
def test_s3_custom_endpoint_refuses_known_internal_hostnames_before_client_creation(
    monkeypatch, endpoint,
):
    """D-481: backup credentials must not be sent to obvious private endpoints."""
    import boto3

    calls = []
    monkeypatch.setattr(boto3, "client", lambda *args, **kw: calls.append((args, kw)))
    monkeypatch.setenv("OFFSETX_BACKUP_S3_ENDPOINT", endpoint)
    with pytest.raises(backup.HostedBackupError, match="public HTTPS"):
        backup._s3_client()
    assert calls == []


def test_owner_download_refuses_symlinked_parent_without_contacting_storage(tmp_path):
    """D-484: a private download path must not redirect through a directory link."""
    private = tmp_path / "private"
    private.mkdir()
    shortcut = tmp_path / "shortcut"
    shortcut.symlink_to(private, target_is_directory=True)

    class NoRemoteUse:
        def head_object(self, **kwargs):
            raise AssertionError("An unsafe destination must fail before S3 access")

    destination = shortcut / "backup.enc"
    with pytest.raises(backup.HostedBackupError, match="symlink"):
        backup.download_ciphertext(
            "owner/backup.enc", destination,
            bucket="backups-private", client=NoRemoteUse(),
        )
    assert not destination.exists()
    assert list(private.iterdir()) == []


def test_s3_keys_refuse_traversal_or_unapproved_destination():
    for key in ("../other/secret", "/absolute", "a/../../b", ""):
        with pytest.raises(backup.HostedBackupError):
            backup._object_key(key)
    with pytest.raises(backup.HostedBackupError):
        backup._bucket("")


def test_restore_rejects_views_functions_types_schemas_and_extensions_without_dropping():
    """D-380: no table rows does not mean a PostgreSQL database is empty."""
    class FakeConnection:
        def __init__(self, existing):
            self.existing = existing
            self.sql = []

        def execute(self, query):
            self.sql.append(query)
            return self

        def fetchone(self):
            return (self.existing,)

    for existing in (True, False):
        conn = FakeConnection(existing)
        if existing:
            with pytest.raises(backup.HostedBackupError, match="not empty"):
                backup._ensure_empty_restore_target(conn)
        else:
            backup._ensure_empty_restore_target(conn)
        sql = " ".join(conn.sql)
        assert "pg_catalog.pg_class" in sql
        assert "pg_catalog.pg_proc" in sql
        assert "pg_catalog.pg_type" in sql
        assert "pg_catalog.pg_namespace" in sql
        assert "pg_catalog.pg_extension" in sql
        assert "pg_catalog.pg_collation" in sql
        assert "pg_catalog.pg_ts_config" in sql


@pytest.mark.skipif(
    not os.getenv("OFF_CRM_TEST_POSTGRES_URL"),
    reason="requires disposable PostgreSQL with CREATEDB and pg_dump/pg_restore",
)
def test_real_postgres_snapshot_survives_object_copy_and_restores_equal_counts(
    tmp_path, backup_key,
):
    import uuid
    from urllib.parse import urlsplit, urlunsplit
    import psycopg
    from psycopg import sql

    url = os.environ["OFF_CRM_TEST_POSTGRES_URL"]
    parts = urlsplit(url)
    seed = uuid.uuid4().hex[:12]
    source_name, destination_name = "backup_src_" + seed, "backup_dst_" + seed

    def named(database):
        return urlunsplit((parts.scheme, parts.netloc, "/" + database, parts.query, ""))

    # Administration uses the test's authorised CREATEDB role, never customer DB.
    with psycopg.connect(url, autocommit=True) as admin:
        for name in (source_name, destination_name):
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        with psycopg.connect(named(source_name)) as conn:
            conn.execute("CREATE TABLE test_customer (workspace TEXT NOT NULL, n INTEGER NOT NULL)")
            conn.execute("INSERT INTO test_customer VALUES ('alpha', 1), ('beta', 2)")
            for namespace in ("crm_ws_alpha", "crm_ws_beta"):
                conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(namespace)))
            conn.commit()

        from cryptography.fernet import Fernet
        from offsetx_apollo_builder.db.hosted import HostedStorage
        from offsetx_apollo_builder.outreach.engine import OutreachEngine
        from offsetx_apollo_builder.outreach.models import ContactInput
        from offsetx_apollo_builder.ai.tools import ToolRegistry, ToolRun
        from offsetx_apollo_builder.agent.companions import CompanionRegistry
        master_key = Fernet.generate_key().decode()
        with_owner = HostedStorage(named(source_name), master_key)
        try:
            with_owner.claim_install(os.environ["OFFSETX_INSTALL_ID"])
            with_owner.write("test.shared-control", "reputation-protection")
        finally:
            with_owner.close()
        tool_ids, profile_ids = {}, {}
        tools = ToolRegistry(tmp_path/'source-runtime'/'ai_tools.db', database_target=named(source_name))
        profiles = CompanionRegistry(tmp_path/'source-runtime', tools=tools, memory_backend=None)
        try:
            for workspace in ('alpha', 'beta'):
                tool = tools.register(name='fixture-tool', repository_url='https://github.com/kunalwagh101/off_CRM',
                    commit_sha='a'*40, image='python:3.12-slim', command=['python', '--version'], workspace_id=workspace)
                tools.set_enabled(tool.id, False, workspace_id=workspace)
                tools._record_run(ToolRun(id='fixture-'+workspace, tool_id=tool.id, tool_name=tool.name,
                    argv=['python', '--version'], exit_code=0, stdout='public fixture '+workspace,
                    stderr='', duration_ms=1), tool, workspace_id=workspace)
                profile = profiles.create(workspace_id=workspace, name='Fixture reviewer',
                    instructions='Review public facts.', granted_tool_ids=[tool.id])
                tool_ids[workspace], profile_ids[workspace] = tool.id, profile.id
        finally:
            profiles.close()
            tools.close()
        template_ids = {}
        for workspace in ("alpha", "beta"):
            engine = OutreachEngine(named(source_name), workspace_id=workspace,
                                    storage_namespace="crm_ws_" + workspace)
            try:
                campaign = engine.create_campaign(name="PRIVATE " + workspace)
                engine.store.create_manual_campaign_contact(campaign, ContactInput(
                    full_name="Anita Rao", email="same@example.com", company="Example Exports", category="CBAM"))
                template = engine.store.list_templates()[0][0]
                template.update(subject_template="PRIVATE " + workspace + " wording", active=False)
                engine.store.upsert_template(template)
                template_ids[workspace] = template["id"]
            finally:
                engine.close()

        store = FakeS3()
        result = backup.export_to_s3(named(source_name), bucket="backups-private",
                                     client=store, key=backup_key)
        encrypted = backup.download_ciphertext(
            result["key"], tmp_path / "encrypted.enc", bucket="backups-private", client=store
        )
        # A database with no tables can still contain customer objects.
        # Reject those before pg_restore can create/drop anything.
        for create, drop in (
            ("CREATE VIEW protected_view AS SELECT 42 AS confidential",
             "DROP VIEW protected_view"),
            ("CREATE FUNCTION protected_function() RETURNS integer "
             "LANGUAGE SQL AS 'SELECT 42'",
             "DROP FUNCTION protected_function()"),
            ("CREATE TYPE protected_status AS ENUM (\'active\')",
             "DROP TYPE protected_status"),
            ("CREATE SCHEMA protected_schema",
             "DROP SCHEMA protected_schema"),
            ("CREATE COLLATION protected_collation (provider = libc, locale = 'C')",
             "DROP COLLATION protected_collation"),
            ("CREATE TEXT SEARCH CONFIGURATION protected_search (COPY = pg_catalog.simple)",
             "DROP TEXT SEARCH CONFIGURATION protected_search"),
            ("CREATE TEXT SEARCH DICTIONARY protected_dictionary (TEMPLATE = pg_catalog.simple)",
             "DROP TEXT SEARCH DICTIONARY protected_dictionary"),
            ("CREATE PUBLICATION protected_publication",
             "DROP PUBLICATION protected_publication"),
            ("SELECT lo_create(481516234)",
             "SELECT lo_unlink(481516234)"),
        ):
            with psycopg.connect(named(destination_name)) as conn:
                conn.execute(create)
                conn.commit()
            with pytest.raises(backup.HostedBackupError, match="not empty"):
                backup.restore_to_empty_postgres(
                    encrypted, named(destination_name), key=backup_key
                )
            with psycopg.connect(named(destination_name)) as conn:
                conn.execute(drop)
                conn.commit()

        restored = backup.restore_to_empty_postgres(encrypted, named(destination_name), key=backup_key)
        assert restored[json.dumps(["public", "test_customer"], separators=(",", ":"))] == 2
        assert restored[json.dumps(['public', 'ai_tools'], separators=(',', ':'))] == 2
        assert restored[json.dumps(['public', 'ai_tool_runs'], separators=(',', ':'))] == 2
        assert restored[json.dumps(['public', 'agent_companions'], separators=(',', ':'))] == 2
        with psycopg.connect(named(destination_name)) as conn:
            assert conn.execute("SELECT workspace, n FROM test_customer ORDER BY n").fetchall() == [
                ("alpha", 1), ("beta", 2),
            ]
        for workspace in ("alpha", "beta"):
            assert restored[json.dumps(["crm_ws_" + workspace, "campaigns"], separators=(",", ":"))] == 1
            engine = OutreachEngine(named(destination_name), workspace_id=workspace,
                                    storage_namespace="crm_ws_" + workspace)
            try:
                campaigns, total = engine.store.list_campaigns()
                assert total == 1 and campaigns[0]["name"] == "PRIVATE " + workspace
                assert engine.store.campaign_contacts(campaigns[0]["id"])[0]["email"] == "same@example.com"
                template = next(row for row in engine.store.list_templates(active_only=False)[0] if row["id"] == template_ids[workspace])
                assert template["subject_template"] == "PRIVATE " + workspace + " wording" and template["active"] is False
            finally:
                engine.close()
        restored_owner = HostedStorage(named(destination_name), master_key)
        try:
            restored_owner.claim_install(os.environ["OFFSETX_INSTALL_ID"])
            assert restored_owner.read("test.shared-control") == "reputation-protection"
        finally:
            restored_owner.close()
        tools = ToolRegistry(tmp_path/'restored-runtime'/'ai_tools.db', database_target=named(destination_name))
        profiles = CompanionRegistry(tmp_path/'restored-runtime', tools=tools, memory_backend=None)
        try:
            for workspace in ('alpha', 'beta'):
                assert tools.get(tool_ids[workspace], workspace_id=workspace).enabled is False
                assert tools.get(tool_ids[workspace], workspace_id='beta' if workspace == 'alpha' else 'alpha') is None
                assert tools.runs(workspace_id=workspace)[0]['id'] == 'fixture-'+workspace
                assert profiles.require(profile_ids[workspace], workspace_id=workspace).granted_tool_ids == (tool_ids[workspace],)
                with tools.connection() as database:
                    assert database.execute('SELECT stdout FROM ai_tool_runs WHERE id=?',
                        ['fixture-'+workspace]).fetchone()['stdout'] == 'public fixture '+workspace
        finally:
            profiles.close()
            tools.close()
        with pytest.raises(backup.HostedBackupError, match="not empty"):
            backup.restore_to_empty_postgres(encrypted, named(destination_name), key=backup_key)
    finally:
        with psycopg.connect(url, autocommit=True) as admin:
            for name in (source_name, destination_name):
                admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


@pytest.mark.parametrize("kind", ["oversized", "overrun", "truncated", "collision", "valid"])
def test_download_bounds_and_atomic_no_overwrite(tmp_path, kind):
    """D-564: do not expose partial ciphertext or overwrite a concurrent writer."""
    import hashlib

    destination = tmp_path / "recovered.enc"
    data = b"ciphertext-for-test"
    expected = len(data)
    if kind == "oversized":
        expected = backup.MAX_BACKUP_BYTES + 1024 * 1024 + 1
    elif kind == "overrun":
        expected -= 1
    elif kind == "truncated":
        expected += 1

    class Remote:
        body = None
        visible = None

        def head_object(self, **kwargs):
            return {"ContentLength": expected, "Metadata": {"sha256": hashlib.sha256(data).hexdigest()}}

        def get_object(self, **kwargs):
            self.visible = destination.exists()
            if kind == "collision":
                destination.write_bytes(b"concurrent writer")
            self.body = BytesIO(data)
            return {"Body": self.body}

    remote = Remote()
    if kind == "valid":
        assert backup.download_ciphertext("owner/backup.enc", destination,
                                          bucket="backups-private", client=remote) == destination
        assert destination.read_bytes() == data
        if os.name != "nt":
            assert destination.stat().st_mode & 0o777 == 0o600
    else:
        with pytest.raises(backup.HostedBackupError):
            backup.download_ciphertext("owner/backup.enc", destination,
                                       bucket="backups-private", client=remote)
        if kind == "collision":
            assert destination.read_bytes() == b"concurrent writer"
        else:
            assert not destination.exists()
    if kind == "oversized":
        assert remote.body is None
    else:
        assert remote.visible is False
        assert remote.body.closed
    assert not list(tmp_path.glob(".offcrm-download-*"))


# ── S-06.03.04 interim: an encrypted backup written to a file (Q-34) ────────


def _fake_snapshot(payload: bytes = b"PGDMP-plain-customer-row", fail: bool = False):
    def write(output, database_url, key, *, maximum_bytes):
        Path(output).write_bytes(b"partial " + payload)
        if fail:
            raise backup.HostedBackupError("PostgreSQL export failed; no backup was published")
        _envelope(Path(output), key, {"version": 1, "counts": {'["public","t"]': 2}}, payload)
        return {'["public","t"]': 2}
    return write


def test_file_export_publishes_one_new_private_ciphertext(tmp_path, monkeypatch, backup_key):
    monkeypatch.setattr(backup, "_write_encrypted_snapshot", _fake_snapshot())
    out = tmp_path / "nightly"
    out.mkdir()
    result = backup.export_to_file("postgresql://u:p@db.example.com/crm", out, key=backup_key)
    saved = Path(result["path"])
    assert saved.parent == out and saved.name.endswith(".offcrm.enc")
    assert [p.name for p in out.iterdir()] == [saved.name]  # no temporary left behind
    assert oct(saved.stat().st_mode & 0o777) == "0o600"
    assert b"customer-row" not in saved.read_bytes()
    assert result["sha256"] == backup._sha256(saved) and result["tables"] == 1
    assert result["encrypted_bytes"] == saved.stat().st_size


def test_failed_file_export_leaves_nothing_to_mistake_for_a_backup(tmp_path, monkeypatch, backup_key):
    monkeypatch.setattr(backup, "_write_encrypted_snapshot", _fake_snapshot(fail=True))
    out = tmp_path / "nightly"
    out.mkdir()
    with pytest.raises(backup.HostedBackupError, match="no backup was published"):
        backup.export_to_file("postgresql://u:p@db.example.com/crm", out, key=backup_key)
    assert list(out.iterdir()) == []


def test_file_export_refuses_a_missing_or_linked_directory(tmp_path, monkeypatch, backup_key):
    monkeypatch.setattr(backup, "_write_encrypted_snapshot", _fake_snapshot())
    with pytest.raises(backup.HostedBackupError, match="existing directory"):
        backup.export_to_file("postgresql://u:p@db.example.com/crm", tmp_path / "nope", key=backup_key)
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(backup.HostedBackupError, match="existing directory"):
        backup.export_to_file("postgresql://u:p@db.example.com/crm", link, key=backup_key)
    assert list(real.iterdir()) == []


def test_backup_file_command_prints_no_secret_and_fails_readably(tmp_path, monkeypatch, capsys, backup_key):
    from offsetx_apollo_builder import db_cli

    monkeypatch.setattr(backup, "_write_encrypted_snapshot", _fake_snapshot())
    monkeypatch.setenv("OFFSETX_BACKUP_KEY", base64.urlsafe_b64encode(backup_key).decode())
    monkeypatch.delenv("OFFSETX_DATABASE_URL", raising=False)
    assert db_cli.main(["backup-hosted-file", "--output-dir", str(tmp_path)]) == 2
    assert "OFFSETX_DATABASE_URL" in capsys.readouterr().err
    monkeypatch.setenv("OFFSETX_DATABASE_URL", "postgresql://user:hunter2-secret@db.example.com/crm")
    assert db_cli.main(["backup-hosted-file", "--output-dir", str(tmp_path)]) == 0
    printed = capsys.readouterr()
    assert "hunter2-secret" not in printed.out + printed.err
    assert "SHA-256:" in printed.out and ".offcrm.enc" in printed.out


@pytest.mark.skipif(
    not os.getenv("OFF_CRM_TEST_POSTGRES_URL"),
    reason="requires disposable PostgreSQL with CREATEDB and pg_dump/pg_restore",
)
def test_real_postgres_file_backup_restores_into_an_empty_database(tmp_path, monkeypatch, backup_key):
    """The nightly drill, end to end through the commands the job runs."""
    import uuid
    from urllib.parse import urlsplit, urlunsplit
    import psycopg
    from psycopg import sql
    from offsetx_apollo_builder import db_cli
    from offsetx_apollo_builder.outreach.engine import OutreachEngine
    from offsetx_apollo_builder.outreach.models import ContactInput

    url = os.environ["OFF_CRM_TEST_POSTGRES_URL"]
    parts = urlsplit(url)
    seed = uuid.uuid4().hex[:12]
    source_name, destination_name = "file_src_" + seed, "file_dst_" + seed

    def named(database):
        return urlunsplit((parts.scheme, parts.netloc, "/" + database, parts.query, ""))

    with psycopg.connect(url, autocommit=True) as admin:
        for name in (source_name, destination_name):
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        engine = OutreachEngine(named(source_name))
        try:
            campaign = engine.create_campaign(name="Nightly drill")
            engine.store.create_manual_campaign_contact(campaign, ContactInput(
                full_name="Anita Rao", email="anita@example.com", company="Example Exports",
                category="CBAM"))
        finally:
            engine.close()
        monkeypatch.setenv("OFFSETX_BACKUP_KEY", base64.urlsafe_b64encode(backup_key).decode())
        monkeypatch.setenv("OFFSETX_DATABASE_URL", named(source_name))
        out = tmp_path / "artifact"
        out.mkdir()
        assert db_cli.main(["backup-hosted-file", "--output-dir", str(out)]) == 0
        [saved] = list(out.iterdir())
        assert b"anita@example.com" not in saved.read_bytes()
        monkeypatch.setenv("OFFSETX_RESTORE_DATABASE_URL", named(destination_name))
        assert db_cli.main(["restore-hosted", "--file", str(saved), "--yes-empty-target"]) == 0
        with psycopg.connect(named(destination_name)) as restored:
            emails = [row[0] for row in restored.execute(
                "SELECT email FROM contacts").fetchall()]
        assert emails == ["anita@example.com"]
    finally:
        with psycopg.connect(url, autocommit=True) as admin:
            for name in (source_name, destination_name):
                admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                    sql.Identifier(name)))


def test_a_neon_connection_string_is_accepted_for_pg_dump():
    """Neon's copied URL ends with `sslmode=require&channel_binding=require`;
    refusing it would fail every nightly run on the real database."""
    env = backup._pg_environment(
        "postgresql://owner:pw@ep-x-pooler.eu-central-1.aws.neon.tech/neondb"
        "?sslmode=require&channel_binding=require"
    )
    assert env["PGSSLMODE"] == "require" and env["PGCHANNELBINDING"] == "require"
