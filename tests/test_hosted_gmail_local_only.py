"""S-06.03.06 store 2: the Gmail token stays on local installs only (DD-205).

The token can read the owner's whole inbox and send as the owner. A hosted
install keeps its database URL and the key that opens its secrets side by
side, so a token stored there would fall to one leaked setting. A hosted
install therefore never reads, uses or keeps a Gmail token. It says so in
plain words and points to Amazon SES, which hosted bulk sending already uses.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from offsetx_apollo_builder.api.app import create_app
from offsetx_apollo_builder.api.config import AppSettings
from offsetx_apollo_builder.api.storage_readiness import describe_storage_readiness
from offsetx_apollo_builder.db.inventory import LATER, STORES

TOKEN = "gmail-local-only-test-" + "g" * 36


def _settings(tmp_path: Path, data: Path, key: str, *, with_token: bool) -> AppSettings:
    secrets = tmp_path / "secrets" / "client_secret.json"
    secrets.parent.mkdir(parents=True, exist_ok=True)
    secrets.write_text(json.dumps({"installed": {
        "client_id": "id", "client_secret": "s", "auth_uri": "https://a", "token_uri": "https://t",
    }}), encoding="utf-8")
    token = data / "gmail_token.json"
    if with_token:
        data.mkdir(parents=True, exist_ok=True)
        token.write_text(json.dumps({"access_token": "a", "refresh_token": "r"}), encoding="utf-8")
    return AppSettings(
        project_root=Path.cwd(),
        database_path=data / "outreach.db",
        data_dir=data,
        export_dir=data / "exports",
        frontend_dist=tmp_path / "missing",
        host="127.0.0.1",
        secrets_key=key,
        api_token=TOKEN,
        allowed_hosts=("testserver",),
        gmail_client_secrets=secrets,
        gmail_token=token,
        own_email="owner@example.com",
    )


@pytest.fixture
def hosted(tmp_path, monkeypatch):
    target = tmp_path / "durable" / "shared.db"
    target.parent.mkdir()
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setenv("OFFSETX_DATABASE_URL", str(target))
    monkeypatch.setenv("OFFSETX_SECRETS_KEY", key)
    return key


def test_hosted_start_refuses_a_gmail_token_left_on_the_server(tmp_path, hosted):
    data = tmp_path / "ephemeral"
    settings = _settings(tmp_path, data, hosted, with_token=True)
    with pytest.raises(ValueError) as caught:
        create_app(settings)
    message = str(caught.value)
    assert "gmail_token.json" in message
    assert "revoke" in message.lower()
    # The refusal never reads, moves or deletes the owner's file.
    assert json.loads((data / "gmail_token.json").read_text())["refresh_token"] == "r"


def test_hosted_gmail_send_and_sync_are_refused_with_a_next_step(tmp_path, hosted):
    settings = _settings(tmp_path, tmp_path / "ephemeral", hosted, with_token=False)
    app = create_app(settings)
    with TestClient(app, headers={"X-Offsetx-Token": TOKEN}) as client:
        response = client.post("/api/v1/campaigns/any/replies/sync", json={"mode": "gmail"})
        assert response.status_code == 409, response.text
        detail = response.json()["detail"]
        assert "local install" in detail and "Amazon SES" in detail
        status = client.get("/api/v1/settings/status").json()
        assert status["gmail_configured"] is False
        assert "local install" in status["gmail_unavailable"]


def test_local_install_still_offers_gmail(tmp_path, monkeypatch):
    monkeypatch.delenv("OFFSETX_DATABASE_URL", raising=False)
    monkeypatch.delenv("OFFSETX_SECRETS_KEY", raising=False)
    settings = _settings(tmp_path, tmp_path / "local", "", with_token=True)
    app = create_app(settings)
    with TestClient(app, headers={"X-Offsetx-Token": TOKEN}) as client:
        status = client.get("/api/v1/settings/status").json()
        assert status["gmail_configured"] is True
        assert status["gmail_unavailable"] == ""


def test_inventory_and_readiness_say_gmail_is_local_only(tmp_path, hosted):
    gmail = next(item for item in STORES if item.name == "Gmail link")
    assert gmail.hosted != LATER
    assert "local installs only" in gmail.hosted
    settings = _settings(tmp_path, tmp_path / "data", hosted, with_token=False)
    stores = describe_storage_readiness(settings, hosted=True)["stores"]
    assert {"name": "Gmail link", "durability": "not_kept_on_hosted"} in stores
