# Nightly backup — setup and restore (S-06.03.04, interim for Q-29)

Until the owner has an S3 bucket, the nightly backup is an encrypted file kept
for 14 days as a GitHub Actions artifact. The job is
[`nightly-backup.yml`](nightly-backup.yml).

## Why it does not run in `off_CRM` itself

`kunalwagh101/off_CRM` is **public**. Any GitHub user can download the
artifacts of a public repository. The file is encrypted, but customer data
would then wait in public for the day the key leaks. So the job goes in a
**private** repository, with nothing in it except this job.

## What it does each night

1. Checks out `off_CRM` at `main` (only code the owner promoted runs next to
   the secrets).
2. Dumps one consistent snapshot of the database and encrypts it
   (AES-256-GCM) with the backup key. The row count of every table goes inside.
3. Restores the file into an empty, throwaway PostgreSQL inside the job and
   compares every table's count. A difference fails the run.
4. Keeps the file for 14 days. If only step 3 failed, the file is still kept,
   named `UNVERIFIED`, and the run is red.

## Setup (about 5 minutes, owner only)

1. **Make the key.** On your own computer, in a private terminal:
   `uv run offsetx-db new-backup-key --output ~/offcrm-backup.key`. Copy the
   key into your password manager. **Without it, no backup can ever be
   opened.** Then delete the file.
2. **Make the private repository** (or ask Claude to): any name, private.
   Put `nightly-backup.yml` in it as `.github/workflows/nightly-backup.yml` on
   its default branch.
3. In that repository: Settings → Environments → New environment → `backup`.
   Under "Deployment branches", allow only the default branch. Do not add
   required reviewers: a scheduled run would then wait for approval every night.
4. In the `backup` environment, add two secrets:
   `OFFSETX_DATABASE_URL` = the Neon connection string (the one Render uses),
   `OFFSETX_BACKUP_KEY` = the key from step 1.
5. Actions → nightly-backup → Run workflow. Check it goes green and an
   artifact named `offcrm-backup-…` appears.

## Restore

1. Download the artifact (a zip holding one `.offcrm.enc` file) and unzip it.
2. Create a **new, empty** PostgreSQL database. Never the live one.
3. Run, with `OFFSETX_BACKUP_KEY` set:
   `OFFSETX_RESTORE_DATABASE_URL=<new empty db> uv run offsetx-db restore-hosted --file <file>.offcrm.enc --yes-empty-target`
4. It stops if the database is not empty, the key is wrong or the file was
   changed, and it compares every table's count before saying it is done.

## Limits

- 14 days of nightly copies. GitHub Free private repositories have a small
  artifact storage quota (about 500 MB); a free Neon database is small, but
  watch the size in the run summary.
- GitHub holds the database URL and the key together. Anyone who can change
  the private repository's environment can read backups. Keep it to the owner.
- A schedule can be delayed or skipped by GitHub under load. A missed night
  has no red run, so look at the run list now and then.
- When a bucket exists (Q-29), `offsetx-db backup-hosted` replaces step 4 of
  "What it does"; the rest stays.
