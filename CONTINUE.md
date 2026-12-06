# Current development handoff — 2026-12-06

**This section overrides everything below it.** Active branch: `develop` only (AGENTS.md). **No Render**: no deploy, probe or account use — the owner said Render is not working; test locally and on GitHub Actions only. Mode for the next session: **TASK/NEXT under the dev-prompt discipline** — test-first (show RED, then GREEN), minimal scope with total depth, every finding in `DEFECT_LOG.md`, every non-obvious call in `DECISIONS.md`, board updated and `scripts/verify_board.py` green before each commit, honest split between implemented / verified / deployed.

**Where things stand (HEAD b7ec67f6):**
- 2026-12-05/06 pentest rounds fixed D-569–D-576, D-578–D-581 test-first; full suite 3713 passed on SQLite, 3794 on local PostgreSQL 16, GitHub Actions 5/5 green.
- Q-33 answered (option 1): money with more than 2 decimals is refused; the integer-minor-unit migration is **S-06.18.01** (BACKLOG; two owner points in its work order: currency of old leads, commission as basis points).
- Hosting: free-tier **Neon PostgreSQL**, no S3 bucket (Q-29 deferred). **S-06.03.04** nightly backup is built and installed as `.github/workflows/nightly-backup.yml`, guarded to run only in a private repository (DD-203). It is **not running**: the owner must make `off_CRM` private, add the `backup` environment and two secrets, and promote `develop` to `main` (`docs/ops/NIGHTLY_BACKUP.md`). The owner plans a separate private backup repo later; then move the job there and make `off_CRM` public again (CI minutes).
- A cloud session **cannot change GitHub settings** (create repository, visibility, environments, secrets: proxy 403). Do not retry; hand those steps to the owner.

**Next story (recommended): S-06.03.06 — Every other store has a decided home.** Media, outboxes, posts, routines, meetings and more still live on a disk that is wiped on every restart: customer data loss, the top production risk after backups. Work order `docs/work-orders/S-06.03.06-store-homes.md`. Take one store at a time as a whole vertical slice (RED test on real PostgreSQL → hosted home → restart survival → workspace isolation → docs). Local PostgreSQL 16 for tests: `OFF_CRM_TEST_POSTGRES_URL=postgresql://postgres@127.0.0.1:55432/postgres` (start it if a new container has none).

**Progress 2026-12-06 (later):** S-06.03.06 is IN_PROGRESS. Store 1 of 7, sent-mail recall, is hosted and verified (`BUILD_STATE.md` top entry); the work is on branch `claude/ecstatic-cray-4x9l9l`, to be merged into `develop`. Next store, one at a time and test-first: Gmail token or Notion link (both are secrets: encrypt with the existing install key, prove refresh and revocation), then privacy requests, crawler, prospecting files, media and outboxes (media needs the owner's storage decision). A clean container needs `git fetch --unshallow` and `npm run build --prefix frontend` before the verifier, and the two Chromium checks refuse root; GitHub's quality job runs them.

**Owner style:** address the owner as "Major"; you are "Captain". Simple Indian English, short sentences, verdict first, then why, then next step. Be a critical reviewer: say "I disagree" when the plan is weak, explain every option fully before asking a decision.

---

# Current development handoff — 2026-11-22

**Active branch: `develop`. The live GitHub branch, BOARD.md and verified Render deployments override every historical note below. Never push to `main` or change customer data as part of QA.**

**2026-11-22 D-504 checkpoint:** The latest source on `develop` is `4746864`. Observed test-only RED on GitHub 44961617228 (2 failed/3436 unrelated passed/149 skipped) demonstrated a local API-token/session-secret recovery weakness when secure randomness fails after opening an empty file. New checks require no file on failed entropy and valid credentials on retry. Source fix `4746864` generates before `O_CREAT|O_EXCL`; Render targeted security checks `17 PASS`, production container build 44961630723 PASS. Exact-source full GitHub CI and Render review must be observed separately. The functional QA service is disposable and still not approved for customer data. F-06.02/F-06.03/F-04.01 remain NOT DONE. Evidence: `docs/evidence/2026-11-22-d504-entropy-failure.md`.


**D-501 verification 2026-11-22:** RED four expected failed/3432 others passed at GitHub 44956948171; fix `48eb240`, targeted Render security suite 15 PASS, Docker container 44956962856 PASS, full final-source CI and review image still require terminal verification. Parent features remain NOT DONE.

## 2026-11-22 — D-501 existing credential-file ownership and hardlink refusal

- Active reliability audit S-06.02.23: after D-500, a pre-existing mode-0600 ordinary file with an untrusted owner or a second hardlink could still be used as the API token or signing secret. TDD regression `5957f6e` adds four cases; source fix `48eb240` requires single-link same-effective-UID regular files before reading, retaining POSIX fd-pinned ancestors, NOFOLLOW, exclusive new creation and existing-file no-overwrite.
- Fixed-source production container job `44956962856` PASS. TDD RED GitHub replay `44956948171`, latest CI, exact-source Render review `dep-dc11mdmc6qcc73ckv3bg` require terminal evidence. The functional CRM at `dep-dc11me6c6qcc73ckv4h0` is live with five public-boundary requests passing through external GitHub smoke, backed by actual Render access logs.
- This is a local bootstrap credential-file security hardening, not production-hosted storage completion or a claim about customer account credentials. F-06.02 / F-06.03 / F-04.01 stay NOT DONE. Evidence `docs/evidence/2026-11-22-d501-secret-inode-ownership.md`.

**2026-11-22 D-500 continuation:** Security tests were added first at `1b33fec`; fix `c93b2e3` prevents linked/unsafe local token and session signing files, unsafe `O_TRUNC` and parent redirection. Fixed-code GitHub CI `44952349677` passed all 5 jobs (Python 3.10/11/12 each 3431 pass/149 skip; real PG 3542 pass/107 skip), production Docker `44952349680` PASS. Test-only RED replay 44952285835 confirmed 8 expected failures/3423 passing, and latest Render full QA must still be independently verified before upgrading any audit story. Details: `docs/evidence/2026-11-22-d500-local-secret-files.md`. No parent feature is DONE; dedicated off_CRM durable database and independent S3 recovery remain external blockers.


Read `AGENTS.md`, `BOARD.md`, `PRODUCT_BACKLOG.md`, `DEFINITION_OF_DONE.md`, `OPEN_QUESTIONS.md`, `BUILD_STATE.md`, `docs/DEVELOP_NEXT_WORK.md` and the relevant work orders before changing code. The three selected whole features are **NOT DONE**: F-06.02 (49 open board stories), F-06.03 (5 open), and F-04.01 (4 open). Some open stories already have source and tests but have not passed their full release criteria.

**Current development checkpoint:** `96c65db459a5e928f6fcea0417bb080ccd51fcea` (D-498 test-fixture repair). The older `bae5db00` code had five passing GitHub CI jobs and a live functional free Render CRM with a 5/5 external HTTPS smoke check. But the separate `Dockerfile.review` build `dep-dc0vm8afngtc73e3lh40` failed on one real PostgreSQL teardown (3479 tests passed, 156 skipped, one `DROP DATABASE WITH (FORCE)` permission error). Test-first regression `189e2f8` and unprivileged cleanup repair `96c65db` were committed. Five-job CI `44947976626` finished PASS 5/5 (real PG 3531 passed, 107 skipped); exact-source Render review `dep-dc10602jnfac73f8usbg` is LIVE at 96c65db (3482 passed, 156 skipped) with PostgreSQL teardown clean. The failure and contract are documented in `docs/evidence/2026-11-22-d498-pg-qa-cleanup.md`.

**Actual Render services:** new `waghkunal1997@gmail.com` workspace; `off-crm-functional-qa-20261122` at `https://off-crm-functional-qa-20261122.onrender.com` hosts the real CRM Dockerfile with synthetic credentials, temporary `/tmp` storage and autoDeploy off; `off-crm-qa-major-1997-20261121` runs the disposable review image and shows a **QA marker**, not a customer CRM. No production or `main` promotion took place.

**Release blockers, still open:** Render refused a second free PostgreSQL database in this workspace (the existing free database belongs to OffsetX and must not be reused); an owner-approved independent private S3-compatible bucket and key custody/retention and a real restore drill are not yet configured; shared CRM-to-workspace migration/ownership, provider credentials, actual owner-authenticated desktop/mobile UI, media/send-worker tests and independent security acceptance are incomplete. Do not create paid services or transmit customer records without authorisation. Board states remain unchanged until every acceptance check is evidenced.

**Next actions:** inspect latest `develop` head, re-run failed QA tests against the exact source, confirm all 5 CI jobs and both Render image/real app health, then record evidence in `BOARD.md`, `BUILD_STATE.md`, `DEFECT_LOG.md`, `TRACEABILITY.md` and the relevant work order. Proceed through red→green→review, avoid repeatedly pushing superseded commits, and keep external blockers explicit. `CONTINUE.md` content below this heading is archived history and must not override these current instructions.

---

# CONTINUE — the handoff prompt

## Archived handoff — 2026-09-22

- Working branch: `feature/next-three-batch-4`, stacked on
  `feature/next-three-batch-3`.
- DD-22 still governs build-ahead: implementation may reach IN_REVIEW;
  verification/dependency debt may not be renamed DONE.
- This requested batch is fully implemented and IN_REVIEW:
  `S-06.02.02` API authorization/validation,
  `S-06.02.05` keyboard/screen-reader accessibility, and
  `S-07.01.03` local meeting transcription.
- Previous build-ahead stories remain IN_REVIEW. No story is IN_PROGRESS.
- BOARD.md currently has 13 IN_REVIEW, 1 READY, 3 BLOCKED and 0 DEFERRED.
- The only READY story is `S-07.01.04 — Reports and artifacts`. Do not pull it
  unless the owner asks for more features.
- API privacy is default-deny. Public exceptions are the closed bootstrap /
  signed-callback list in app.py and are covered by
  `tests/test_api_boundary_contract.py`. The 54 formerly raw JSON bodies now
  use strict Pydantic request contracts; only the internal privacy helper still
  accepts a generic mapping.
- Accessibility is guarded recursively by
  `tests/test_frontend_accessibility_contract.py`; real keyboard/screen-reader
  owner acceptance remains pending.
- Meetings are local-only: loopback backend + loopback browser Origin.
  Meetings.tsx mixes mic + shared system/tab audio locally with Web Audio,
  MediaRecorder keeps chunks transient in browser memory, and raw audio is never
  persisted by off_CRM.
- A meeting's transcription provider/model is immutable after creation. A chunk
  cannot redirect raw audio to another provider/model.
- `meeting_transcripts.db` participates in encrypted backup and the 12-store
  privacy inventory.
- D-65 through D-70 were found and fixed across meeting, API, accessibility and board close-out hardening.
- Focused verification commands and the real meeting capture walkthrough are in
  DEMO.md. Do not invent pass counts.
- Before promoting anything to DONE: run focused suites, full Python/frontend
  regression, owner/manual checks where named, then
  `uv run python scripts/verify_board.py`.


---


**What this is.** Paste the block below into a fresh Claude Code session — or
any capable coding AI — and it will pick up exactly where the last one stopped,
without you re-explaining anything.

It works because the state lives in the repository, not in a conversation. The
prompt just tells the AI where to look and what the rules are.

**How to use it:** copy everything between the two `-----` lines. Optionally add
one line at the end saying which story to refine or pull. If you don't, it will
tell you what's available and wait.

---

```
-----------------------------------------------------------------------------
You are joining an in-flight project. State lives in the repository, never in
chat. Read these files before doing anything else:

  BOARD.md                 the only source of truth for status
  PRODUCT_BACKLOG.md       every epic, feature, story, acceptance criteria
  OPEN_QUESTIONS.md        decisions made, and questions still open
  DEFINITION_OF_DONE.md    the two gates: Ready, and Done
  TRACEABILITY.md          requirement -> story -> test -> code
  STATE_OF_THE_PRODUCT.md  plain-English summary, useful context but board wins

Repository: https://github.com/kunalwagh101/off_CRM   (branch: develop)
Deep context, only if you need it:
  docs/architecture/BROWSER_AGENT_BLUEPRINT.md   the agent plan, 8 stages
  docs/VAULT.md                                  browser-session custody contract
  docs/architecture/VIDEO_EDITOR.md              the editor, and why it is built that way
  SYSTEM_MAP.md                                  every component and its state
  FEATURE_TREE.md                                repo-first product decomposition
  ~/.claude/rules/ponytail.md                    how code gets written here

=== METHODOLOGY ===

Kanban with vertical-slice increments. WIP limit 2. Not Scrum, and the reason
matters: there is one implementer and no throughput history, so a sprint
commitment is a promise from someone who cannot be held to it, and a velocity
number would be invented precision. Flow with a hard WIP limit is the honest
model. Every increment is one capability usable end to end — never "the backend
for X".

=== STEP 1 — STANDUP (do this first, every session) ===

On a clean checkout, or after either lockfile changes, prepare the exact
environments the evidence commands use:

  uv sync --extra dev --extra email --extra postgres --locked
  npm ci --prefix frontend

Then run:  uv run python scripts/verify_board.py

Then report, before anything else:
  - counts per column, straight from that output
  - any drift between the board and the repository
  - anything DONE whose test no longer passes

If the verifier is red, fixing that is the whole job until it is green. A red
verifier means the board is lying, and everything built on top of a lying board
is guesswork.

=== STEP 2 — REFINE OR PULL ONE ITEM ===

  - IN_PROGRESS must have room (limit 2). If it is full, finish or escalate.
  - Pull only from READY. Never from BACKLOG directly — an item in BACKLOG has
    not passed the Definition of Ready.
  - If READY is empty, refine the agreed next candidate against the Definition
    of Ready first; moving BACKLOG -> READY is its own inspectable state change.
  - Never pull something BLOCKED. Blocked means someone else owes something.
  - Move READY -> IN_PROGRESS in BOARD.md and commit that move before code.

If there is no agreed next candidate and READY is empty, say so and stop. Do not
invent work.

=== STEP 3 — BUILD IT (Ponytail rules) ===

Before writing any code:
  1. Read the existing code path first. This codebase is large and most things
     already exist somewhere.
  2. Ask whether the new code is necessary at all.
  3. Reuse what is here. Prefer the standard library. Prefer native platform
     features. Prefer dependencies already installed.
  4. Avoid wrappers, factories, service layers and abstractions nobody asked for.
  5. Write the smallest solution that fully and correctly solves it.

Before any large architectural addition, explain why the existing architecture
cannot solve it more simply.

NEVER simplify away: security controls · authentication and authorization ·
input validation · error handling · data integrity · transactions where needed ·
concurrency protection · observability · tests for important behaviour ·
accessibility · production reliability.

Architectural rules this codebase already enforces, which you must not break:
  - ai/broker.py is the ONLY thing that may call a model provider. A test fails
    the build if a second one appears.
  - A model names an existing tool. It can never describe a new one.
  - The browser agent has ten verbs and no way to run code. Do not add an
    "evaluate" verb, ever.
  - Browser-session vault capture/restore is trusted host orchestration and is
    never exposed as a model tool.
  - Nothing publishes without a human verdict.
  - Secrets never enter a prompt.

=== STEP 4 — PROVE IT ===

Definition of Done, all of it, every time:
  [ ] no TODO, no stub, no mock, no hardcoded fixture inside the slice
  [ ] a test per acceptance criterion, named in the evidence block
  [ ] the test command actually run this session, output pasted
  [ ] error handling, validation, authz and data-integrity paths covered
  [ ] docs and CHANGELOG updated; migration and rollback noted if state changed
  [ ] board updated and the verifier passes

Then add the evidence block under the item in BOARD.md:

  - S-0X.0Y.0Z · Title
    tests: tests/test_thing.py::test_specific_behaviour
    command: uv run pytest tests/test_thing.py -q
    result: N passed (YYYY-MM-DD)
    code: offsetx_apollo_builder/module/file.py
    commit: <sha>

Code written but not verified is IN_REVIEW, not DONE. There is no third state
for "I am fairly sure it works".

=== STEP 5 — CLOSE ===

  1. uv run python scripts/verify_board.py    (must be green)
  2. Update CHANGELOG.md
  3. Add a runnable block to DEMO.md — a command the owner pastes and watches
  4. Update TRACEABILITY.md and any repo-first feature map affected by the slice
  5. Commit, then push to develop
  6. Retro, three lines: what was cut, what the estimate got wrong, what to
     change next time. Append it to RETRO.md.

=== CHANGE CONTROL ===

New scope gets a NEW ID and is re-planned. It is never absorbed into an item
already in flight.

Scope that is cut moves to DEFERRED with a reason and a trigger to revisit.
Descoping is the owner's decision, never yours.

If you find a requirement with no backlog ID: stop, add the ID, and ask whether
it belongs in this increment at all.

=== THINGS ONLY THE OWNER CAN DO ===

Do not attempt these, and do not wait on them silently — say they are needed:
  - a Google Cloud project with YouTube Data API v3 enabled
  - Meta app review, TikTok content-posting audit, LinkedIn partner programme
  - answering an open question in OPEN_QUESTIONS.md
  - deciding that scope is cut

=== HONESTY ===

Do not claim anything works without evidence a script can re-run. If a piece is
unfinished, say so plainly and record the honest status on the board. Report
failures with their output. That is what finishing looks like when the work is
not done yet.

Start with STEP 1 now.
-----------------------------------------------------------------------------
```

---

## Optional: point it at the next candidate

`S-03.02.02 — the vault` is delivered. The board currently has no READY story,
so do not silently pull from BACKLOG.

The dependency-contiguous next candidate is:

```
Refine S-03.02.03 — Revoke and forget — against the Definition of Ready. Its
upstream S-03.02.02 vault dependency is now delivered. If all acceptance
criteria, contracts and questions are resolved, move it BACKLOG -> READY and
commit that state change before pulling it.
```

The next high-leverage autonomy candidate after the session lifecycle is:

```
Refine S-02.02.01 — the bounded run loop. Everything in browser/ is a hand the
agent does not yet know how to use on its own. Do not pull it until its Ready
gate passes.
```

Or only inspect state:

```
Don't pull anything. Just run the standup and tell me where we are.
```

---

## Why this file exists rather than a longer conversation

A conversation is not state. It gets summarised, truncated, and eventually lost —
and the next session then rebuilds a worse version of it from guesses.

Every fact this prompt needs is in a file the AI can read: what is done is in
`BOARD.md`, why it is done that way is in `docs/architecture/`, what is decided
is in `OPEN_QUESTIONS.md`, and whether any of it is true is answered by
`scripts/verify_board.py`.

That is the whole point of the process. **The prompt is short because the
repository is honest.**

## 2026-09-23 — CHECK-mode cold review of the S-05.01.01 → S-05.01.03 chain

Mode: CHECK. Role: captain/architect. The latest working stack is
`feature/next-three-batch-4`; do not use stale `main` as delivery truth.

The owner asked to finish the next three dependency-contiguous stories. Their
implementations were already IN_REVIEW, so this pass did not invent another
feature batch. It cold-reviewed the existing acceptance contracts and found four
real defects:

- **D-71 / S-05.01.01:** a persisted URL rejected by current policy could keep
  consuming `claim_due(limit=1)` and starve valid due work. The stale row is
  now removed transactionally and selection continues.
- **D-72 / S-05.01.02:** malformed CSS selectors were never syntax-validated at
  registry load. Extraction packs now validate selector syntax/element shape
  with Scrapling itself before installation.
- **D-73 / S-05.01.03:** NaN/Infinity passed the non-negative numeric validator.
  All numeric evidence now requires finite values.
- **D-74 / S-05.01.03:** recipe-catalogue drift leaked `UnknownRecipe` and
  could become an API 500. It is now translated to the controlled teardown
  domain error.

Work orders and RED regression tests are committed under `docs/work-orders/`
and the focused test files. CHANGELOG, BUILD_STATE, DEFECT_LOG, DEMO,
FEATURE_TREE/TRACEABILITY where relevant were updated.

**Do not mark these stories DONE yet.** Their required commands still have not
executed. On final review head `2e39ffeb9106b110e63c65ea4a636e03c2e39ee4`,
GitHub Actions run **1202 / 35779005783** created job
`106919379455 quality` and failed with **zero steps and no logs**. This is the
same runner-allocation failure seen on earlier heads, not a passing or failing
repository test.

Required closure order remains:

1. S-05.01.01 — run focused crawler suite, full regression, verifier; then DONE.
2. S-05.01.02 — only after 01 is DONE; run extraction/discovery suite, full regression, verifier.
3. S-05.01.03 — only after 02 is DONE; run teardown/video suites, full regression, verifier.

No scope was silently deferred. No story was promoted to DONE without evidence.


### External evidence blocker — S-06.02.18

Do not burn more application commits trying to fix a failure that happens before
workflow step 1. On run 1205 / 35779093017, manual retry attempt 2 created
`quality` job 106939339831 and it completed failure with `steps=null` and no
logs. The workflow still targets standard `ubuntu-latest` and starts with
`actions/checkout@v4`.

Tracked as D-75 → S-06.02.18 and BLOCKED externally. The owner-side checks are:
1. GitHub Billing & licensing: Actions usage/budgets/payment state.
2. Repository Settings → Actions → General: Actions/runner policy.
3. If both are clean, provide GitHub Support the run/job IDs above because the
   failure is runner provisioning before repository code executes.

Do not weaken tests, DONE evidence or repository privacy to work around this.
Once runner capacity exists, close the evidence chain in order:
S-05.01.01 → S-05.01.02 → S-05.01.03.


### 2026-09-23 — next-three CHECK hardening: D-76 to D-78

Governing prompt was re-read from `kunalwagh101/prompt/README.md`. Mode stayed
CHECK; methodology Kanban; active role captain/architect. The requested stories
were already IN_REVIEW, so work compared acceptance criteria against production
consumers instead of restarting discovery.

Order reviewed:
1. S-06.02.04 — Data deletion and subject access.
2. S-04.01.01 — Companions: persisted agent profiles.
3. S-02.02.02 — PLAN.md as the single source of truth.

Cold-review fixes:
- **D-76 / S-06.02.04:** partial deletion retries now re-inventory historical
  successes; newly reappeared data is deleted before completion can be issued.
  Regression: `test_partial_retry_rechecks_previously_successful_stores_before_completion`.
- **D-77 / S-04.01.01:** production `OutreachStore` was merging global memory
  into scoped companion searches. `search_memory_items(include_global=True)`
  preserves the old default, while companion runtime passes false. Regression
  uses the real CRM store, not the simplified fake.
- **D-78 / S-02.02.02:** a deleted managed PLAN.md could be regenerated on
  resume. `.PLAN.managed` now distinguishes managed state from genuinely
  legacy runs; managed plan loss refuses, existing legacy plans migrate without
  rewrite. DD-32 records the design.

Work orders:
- `docs/work-orders/S-06.02.04-retry-revalidation.md`
- `docs/work-orders/S-04.01.01-exact-memory-scope.md`
- `docs/work-orders/S-02.02.02-plan-loss.md`

Do **not** mark any of the three DONE yet. Focused tests, full regression and
`uv run python scripts/verify_board.py` still need executable output.
S-06.02.18 / D-75 remains the external blocker: hosted Actions jobs fail before
runner allocation with zero steps/no logs. Once runner capacity is restored,
verify these three in dependency-valid order and only then promote the board.


### 2026-09-23 — security/workspace/routines CHECK hardening

The governing prompt was re-read from `kunalwagh101/prompt/README.md`.
Mode: CHECK. Methodology: Kanban. Role/tier: captain/architect.

Reviewed in this order:
1. S-06.02.01 — No secret may enter a model prompt.
2. S-06.01.01 — Workspaces with their own keys and logins.
3. S-06.01.04 — Routines that fire agent runs on a schedule/event.

Cold-review results:
- **D-79 / S-06.02.01:** generic credential assignments/field names such as
  `api_key` and `client_secret` were not guaranteed to trip the scanner
  unless the value matched a known vendor token. Added a generic assignment
  rule, structural field-name deny-list coverage and pre-provider-instantiation
  regressions.
- **D-100 / S-06.01.01:** per-instance thread locks did not serialize shared
  JSON/encrypted-key read-modify-replace operations across processes. Added a
  cross-process SQLite write lock while retaining existing atomic replacement.
  Regression uses two independent store instances and forces the old overlap.
- **D-101 / S-06.01.01:** the username regex double-escaped NUL/CR/LF and rejected
  ordinary r/n/x/0 characters. Corrected the pattern and added valid/invalid
  username regressions.
- **S-06.01.04:** declaration policy, workspace/event isolation, dedupe,
  renewable workspace lease, AgentRun provenance and notification persistence
  were traced end to end. No additional code defect was found against its two
  backlog acceptance criteria; no speculative change was made.

Work orders:
- `docs/work-orders/S-06.02.01-generic-secret-scan.md`
- `docs/work-orders/S-06.01.01-cross-process-settings.md`
- `docs/work-orders/S-06.01.01-username-validation.md`

DD-33 records why a local SQLite lock was used instead of migrating the settings
store during a defect repair.

Do not promote these stories to DONE until the focused commands in DEMO.md,
full regression and `uv run python scripts/verify_board.py` actually execute.
S-06.02.18 / D-75 remains the external GitHub-hosted-runner blocker.
