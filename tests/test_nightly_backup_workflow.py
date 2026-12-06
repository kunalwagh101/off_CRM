"""The nightly backup job's safety rules (S-06.03.04, Q-34).

The job runs next to the database URL and the backup key, so what it may do
is pinned here rather than left to whoever edits the YAML next.
"""
from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "docs" / "ops" / "nightly-backup.yml"


def _job() -> tuple[dict, dict]:
    workflow = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))
    return workflow, workflow["jobs"]["backup"]


def test_it_is_not_installed_in_this_public_repository():
    # An artifact of a public repository is downloadable by any GitHub user.
    installed = list((ROOT / ".github" / "workflows").glob("*"))
    assert not any("backup-hosted" in path.read_text(encoding="utf-8") for path in installed)


def test_it_runs_nightly_with_least_privilege():
    workflow, job = _job()
    on = workflow.get("on") or workflow.get(True)  # YAML 1.1 reads `on` as true
    assert on["schedule"][0]["cron"].split()[:2] != ["0", "0"]
    assert "workflow_dispatch" in on
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["concurrency"]["cancel-in-progress"] is False
    assert job["environment"] == "backup" and job["timeout-minutes"] <= 30


def test_only_owner_promoted_code_runs_next_to_the_secrets():
    _, job = _job()
    checkout = next(step for step in job["steps"] if step.get("uses", "").startswith("actions/checkout"))
    assert checkout["with"]["ref"] == "main"
    assert checkout["with"]["persist-credentials"] is False


def test_a_backup_is_kept_only_after_its_restore_drill_and_is_ciphertext():
    _, job = _job()
    names = [step.get("name", "") for step in job["steps"]]
    restore = next(i for i, step in enumerate(job["steps"]) if "restore-hosted" in step.get("run", ""))
    verified = names.index("Keep the verified backup for 14 days")
    assert restore < verified
    assert "--yes-empty-target" in job["steps"][restore]["run"]
    assert "localhost" in job["steps"][restore]["env"]["OFFSETX_RESTORE_DATABASE_URL"]
    upload = job["steps"][verified]["with"]
    assert upload["path"].endswith(".offcrm.enc") and upload["retention-days"] == 14
    unverified = job["steps"][names.index("Keep an unverified backup if only the drill failed")]
    assert "UNVERIFIED" in unverified["with"]["name"]


def test_secrets_are_never_echoed():
    text = TEMPLATE.read_text(encoding="utf-8")
    for line in text.splitlines():
        if "echo" in line:
            assert "${{ secrets" not in line and "$OFFSETX_DATABASE_URL\"" not in line
    _, job = _job()
    assert set(job["env"]) == {"OFFSETX_DATABASE_URL", "OFFSETX_BACKUP_KEY"}
