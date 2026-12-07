# Design decisions

**What this is.** Calls made while building, written down with what they cost.
Plain English.

**How this differs from the two files beside it.**

| File | Whose decision | Question it answers |
|---|---|---|
| DD-174 | 2026-11-21 | Keep the D-451 default-deny shared-CRM boundary, except separately encrypted owner-confirmed profile APIs and AI plan/run in the strictly isolated sample visitor installation. | Profile handlers must continue checking ownership; visitor startup must enforce dedicated sample data. Full tenant migration and customer AI/CRM remain unavailable pending independent release evidence. |
| `OPEN_QUESTIONS.md` | The **owner's** | "Which of these options do you want?" |
| `DECISIONS.md` | The **builder's** | "Why is it built this way and not the obvious way?" |
| `DEFECT_LOG.md` | Nobody's | "What broke, and how was it found?" |

**Why it exists.** These used to live in module docstrings and commit messages.
Docstrings are read by whoever opens that file; commit messages are read once.
Neither answers "have we already decided this?", which is the question that
wastes a session when nobody can answer it.

**The rules.**

1. Log a decision when the obvious thing was **not** done. Doing the obvious
   thing needs no entry.
2. Say what was given up. A decision with no cost was not a decision.
3. Say what would make it wrong. That is the trigger to revisit it.
4. Never delete an entry. If it is reversed, add a new one that says so.

---

| ID | Date | The call | Cost |
|---|---|---|
| DD-198 | 2026-11-28 | Reverse DD-197 and retain the established CI cancellation contract rather than weaken the regression test; batch development before triggering full acceptance. | New pushes can cancel old runs; avoid pushes during final acceptance. Runner budget protection retained. |
| DD-197 | 2026-11-28 | Keep an active develop full test run alive across newer commits; PRs still cancel stale runs. | More CI minutes and queued latency, but retains exact-revision evidence. Revisit after the selected feature programme, or if runner capacity is constrained. |
| DD-196 | 2026-11-28 | Download encrypted backup via bounded private staging, publish verified file by atomic no-overwrite hard link rather than exposing an SDK-written destination. | Requires hard-link support on destination filesystem and a private operator-controlled directory; no change to backup encryption or restore format. |
| DD-195 | 2026-11-28 | Use bound conditional SQL for explicitly supplied companion update fields, rather than rewriting a full stale profile or using second-resolution timestamps as a concurrency token. | Disjoint edits no longer overwrite security fields; conflicting explicit changes to the same field remain last-writer-wins. No schema migration or full cross-instance acceptance claimed. |
| DD-194 | 2026-11-28 | Privacy deletion treats uninspectable data and residual matches as failures; require a fresh preview when registry order/membership changes. Scope chat message inventory to parent workspace, match structured email columns exactly, keep only safe error references in receipts. | Oversized/corrupt traces and changed registries need operator intervention; bounded reads and post-delete scans add work. No global write freeze, retention-policy change or historical artifact/backup purge claimed. |
| DD-193 | 2026-11-28 | Public API exemptions apply to exact path and documented HTTP method. Preserve path-only helper for existing inventory consumers, but request authorization always supplies method. Compare install credentials as bytes, reject malformed non-ASCII signed session envelopes, keep structured response contracts unchanged. | Future public methods require explicit review. String 4xx details above 500 characters or flagged by scanner become generic; no arbitrary Host reflection. |
| DD-192 | 2026-11-28 | The worker progress singleton contains only an installation-level timestamp: require explicit __install__ classification in the reviewed ownership manifest, never assign it to a customer workspace. Preserve existing one-account-per-workspace uniqueness when testing owner consent. | Manifest still requires deliberate assignment; test duplicate creation as conflict and preserve login after restart. No tenancy migration is applied or expanded authentication cardinality. |
| DD-191 | 2026-11-28 | Keep credential detection fail-closed at every tier, extend exact aliases without forbidding safe recipient/sender tokens, and use positional diagnostics for arbitrary mapping keys plus fixed withheld samples. | Field positions are less descriptive than raw keys, but blocked secrets cannot be copied into alert paths. No provider routing, payload policy or transport authentication changed. |
| DD-190 | 2026-11-28 | Observe the independent worker by one monotonic progress timestamp in the existing shared CRM, written after successful recovery and processed jobs only by the watching CLI. Opt-in OFFSETX_EMAIL_WORKER_EXPECTED requires progress within 120s. Expose counts and oldest due age, not contacts or job IDs. | Additive SQLite/PG migration; writes increase by one per cycle/job. Recent progress is not proof of liveness; due queued jobs may be intentionally policy/rate blocked. Rollback must preserve schema compatibility or restore a verified pre-upgrade database; no automatic downgrade, no external alert delivery claimed. |
| DD-189 | 2026-11-28 | Keep worker backoff at 60 seconds by doubling the bounded prior delay; restrict poll interval to finite 0.25–60 seconds. Definite refusals use shared bounded delays; a valid delay beyond 3600 seconds fails the job for manual review rather than retrying earlier. SES SDK makes one attempt and 5xx is uncertain. | Long provider delays require an operator to check and requeue; no automatic repeat of uncertain send. Existing lane scheduling, lease, approval and storage schema unchanged; no paid provider or production deployment. |
| DD-188 | 2026-11-27 | List the workspace's connected and enabled providers as candidates, never promise they are policy/quota eligible; if inventory becomes unavailable keep the explicit generation mode and block AI submission rather than silently switching to local. | Requires explicit user choice or retry; the broker remains the authority for policy and quota. No new provider-selection API or credential handling. |
| DD-187 | 2026-11-27 | Keep legacy ownership confirmation distinct from Connectors setup under Q-28; show a direct setup link without forcing AI generation or migrating a key. | Owner must explicitly connect the provider again; historical profiles and draft provenance remain intact. No automatic transfer of credential or policy. |
| DD-186 | 2026-11-27 | For the disposable WP1 browser gate, wait for initial Settings requests and visible loading indicators before real form interaction; diagnose the request rather than retrying or forcing a click. | Adds a bounded wait to QA and assumes no continuous polling in the disposable fixture. Revisit if Settings introduces polling; preserve real browser acceptance. Original timeout root cause still open. |
| DD-185 | 2026-11-24 | When a capped text request has only an estimated receipt, retain its existing durable reservation and stop automatic broker failover after an uncertain failed call; show the estimate separately from reserved budget. | An owner may exhaust a daily allowance earlier than their actual provider invoice; unresolved holds reduce available budget through that UTC day. No automatic refund without a trusted receipt. Revisit when verified provider reconciliation is available. |
| DD-184 | 2026-11-24 | Treat token counts above signed 32-bit maximum per side as invalid external receipts in both the provider adapter and broker; use the existing labelled estimate instead of passing unbounded integers to pricing. | Extremely large legitimate future single-call receipts would require a revised bound and checked numeric/storage handling. Estimates are not invoices, and this does not establish conservative settlement of uncertain reservations. Revisit if a supported model can report more than 2^31 minus 1 tokens per side. |
| DD-183 | 2026-11-24 | A frontend lock rollback to the known-vulnerable Vitest 4.1.11 must be refused before installing old packages; recovery restores the audited 4.1.12 manifest and lockfile together and independently verifies npm ci and live npm audit in a disposable directory. | We cannot fall back to the previous vulnerable dependency version for a rapid emergency fix. A security-patched forward release or deployment hold is required instead. The quality job adds one separate npm ci/audit pass. Revisit if a verified alternative patched rollback version exists. |
| DD-180 | 2026-11-22 | Fail closed on an unsafe or incomplete saved local API token/session key, rather than silently generating a replacement. Pin POSIX directory descriptors before reading/creating either file; always use exclusive 0600 creation and never truncate an existing secret. | Older installs with a linked/broadly readable/incomplete file must repair or restore it manually and may refuse startup until then. A portable race-free ancestor-walk implementation is not available in the non-POSIX fallback. Atomic publish across simultaneous independent bootstrap processes is not implemented; a concurrent read can fail closed during initial creation. |
| DD-182 | 2026-11-22 | Retry the first anonymous Render HTML GET once after a network-level failure, but do not retry a bad HTTP result, auth/agent/storage requests, or any POST. Inspect the JSON readiness body, not only the HTTP status. | A sleeping free instance can add one further 30-second timeout before the smoke fails. A repeated connection failure still correctly fails the gate, and the check does not prove uptime, offsite recovery or private UI acceptance. Revisit the policy if startup semantics or hosting tier change. |
| DD-181 | 2026-11-22 | For POSIX local bootstrap credentials, require that an existing file be a private regular file with exactly one hard link and an owner matching the process effective UID before accepting its bytes. Refuse rather than silently repairing or regenerating an untrusted credential. | Restored files with mismatched owners or multiple path aliases will refuse startup until the operator verifies and safely re-copies the same key to a proper mode-0600 single-link file. Non-POSIX hosts retain the separately documented limitations. No customer key is automatically rotated. |
| DD-179 | 2026-11-22 | Drop uniquely named disposable PostgreSQL test databases using ordinary `DROP DATABASE` from the CREATEDB role. Retry transient ObjectInUse up to five times; do not request FORCE backend termination rights or silently swallow a persistent leak. | Each conflicted teardown can take up to ~0.8 seconds longer. A connection leak still fails the test suite instead of being forcefully hidden; no production cleanup path or customer database is affected. Revisit if a real leaked connection is reproducible or the test role's permissions change. |
| DD-178 | 2026-11-21 | Create provider and offsite-backup encryption keys relative to already-open POSIX directory file descriptors, rejecting symlinked ancestors at each walk step. Do not trust a one-time path validation to stay true during file creation. | Extra per-directory `open` calls and POSIX-specific code; an attacker who can rewrite *trusted directory contents* may still interfere with filenames, and the non-POSIX fallback cannot guarantee race-free parent handling. Operators must use access-controlled directories; revisit for a portable directory-handle abstraction or platforms without POSIX `dir_fd`. |
| DD-177 | 2026-11-21 | Only reveal a generated local API token on a private loopback-bound interactive CLI outside Render. In a public/container host, never echo an authentication credential to standard output even if token-only bootstrap is configured. Preserve existing server-side authentication checks. | A remote operator cannot retrieve a fresh token from deployment logs and must instead set or retrieve it through an authorised private configuration channel. This removes a convenient setup path but avoids credential capture from log access; if an authenticated remote-bootstrap UI is introduced, review its account proof and audit controls separately. |
| DD-176 | 2026-11-21 | A hosted backup is successful only after reading the **encrypted** object back from S3-compatible storage and checking its bytes against the original SHA256; remote HEAD metadata is not trusted as integrity proof. Stream in bounded chunks and never publish plaintext. | Doubles object transfer per backup (upload plus read-back), adds GET/egress charges and time, and requires the backup identity to have read access. This cannot guarantee future durability; a separate scheduled restore drill remains necessary. Revisit only with a cryptographically validated server checksum and actual provider compatibility tests. |
| DD-175 | 2026-11-21 | Make CI and review builds fail on **moderate-or-higher** development-only npm advisories, rather than high-or-higher; preserve zero-tolerance for production dependencies using `--omit=dev --audit-level=low`. The real moderate `@vitest/mocker` report would otherwise have been treated as a passing check. | New moderate advisories in test tooling can block deploy reviews until patched, even if the application does not load the affected module in production. A low-severity dev advisory is still reported but may not fail CI; revisit if exposure warrants a zero-threshold dev policy. |
| DD-170 | 2026-11-21 | Browser-cookie writes carrying Origin must match the API origin, except the explicitly supported local Vite frontend on loopback; Sec-Fetch-Site: cross-site is always refused. API-token access and non-browser callers without Origin stay valid. Missing YouTube credentials use a fixed 422 setup instruction instead of exposing an exception. | Blocks legitimate cookie-based remote cross-origin integrations, which must use the documented token path; needs hosted HTTPS/proxy and actual browser checks. Cross-workspace CRM isolation remains a separate critical gate. |
| DD-173 | 2026-11-21 | Before native CRM migration and all dependent factories are ready, refuse requests from nonlocal workspace sessions to the explicit shared-legacy CRM route surface. Never automatically classify legacy customer records as `local` or switch `_engine` alone. The install owner retains existing shared CRM access; independently workspace-scoped AI settings and permissions keep working. | This visibly disables CRM for secondary workspaces, but deliberately excludes media APIs already covered by the A05 two-workspace isolation tests, the dedicated public demo's sample reads, and redacted settings status. It reduces exposed HTTP paths but cannot prove no leak through other routes, raw workers, service callbacks or other consumers. All-route matrix and real legacy migration remain mandatory for D-451 closure. |
| DD-172 | 2026-11-21 | Treat calendar-minute boundary rollover and atomic quota reservation as separate guarantees. Fix the multi-process A11 test by passing one frozen test-minute to each spawned worker, and separately assert the current fixed-window reset semantics. Do not silently turn the product limiter into a rolling 60-second limiter. | The external provider may use a different window model; a request near the end of one minute followed by one at the start of the next may be permitted by this local limiter. Product owner acceptance or an explicit rate policy change is required before claiming rolling protection. |
| DD-171 | 2026-11-21 | Do not initiate another image-provider attempt after the EgressBroker's shared monotonic deadline expires; keep successful late responses rather than wasting already-incurred calls. | This is not a hard wall-clock cancellation. Current in-flight transports can exceed the deadline. Do not mark D-457 closed without real transport-level total time proof, cancellation/uncertain-action analysis and browser UX checks. |
| DD-169 | 2026-11-21 | Refuse a hosted PostgreSQL restore when the target `public` schema contains customer collations or text-search configurations, in addition to relation/function/type/extension checks. Keep the recovery database empty by explicit proof, never by dropping objects. | An operator reusing a database with legitimate custom text-search objects must create a new empty database before restore. This does not eliminate the external requirement for an isolated destination/role, restore supervision or the race between preflight and a separate `pg_restore` process. |
| DD-168 | 2026-11-21 | A generated-image batch with zero accepted images has a failed HTTP result: 502 when a provider failed or produced no candidates, and 422 when only deterministic quality gates rejected images. Keep 200 only when at least one image is usable. Log failed provider calls under a safe reference rather than returning raw exception strings. | Clients previously reading only 200 must now handle 502/422 and present an actionable retry or correction. Batch responses redact specific provider failure messages; operators must use the error reference and private logs for deeper diagnosis. Live-provider and all-client compatibility checks remain. |
| DD-167 | 2026-11-21 | Decode only the two literal email line-break escapes (`\\n`, `\\r\\n`) after provider JSON parsing, and reject raw escaped breaks, missing greetings and double full stops at the sendability audit. Show a fixed, task-specific campaign-kind hint for Analyst instead of exposing arbitrary engine errors or private IDs. | A deliberate backslash-n in ordinary prose is now rendered as a line break; generated salutations must use Hi/Hello/Dear, so unusual but legitimate wording needs editing. Other raw engine failures still use a generic safe error until individually classified. Revisit with evidence of legitimate escaped text or a richer safe error taxonomy. |
| DD-166 | 2026-11-13 | A read timeout or broken response from a provider is never retried automatically; only a connection failure, which sent nothing, is. The user is told the call may already have run. | A transient slow answer now costs the user one manual retry where the old loop might have succeeded silently. Fail-over to a different model still happens, so an image request can still produce one call per candidate. |
| DD-165 | 2026-11-13 | Keep one Chinese-built model (deepseek-v4.1-flash) listed on NVIDIA even though it answered in 215 s, beyond the 60 s timeout, on the free endpoint. It carries the C cap the trust tests and screens rely on, and it is never the default; the live checker reports it SLOW, not failed. | An owner who ticks it on the free tier will see timeouts and fail-overs. The alternative was a stub registry for the trust tests, which would stop them proving the shipped config. |
| DD-164 | 2026-11-07 | Enforce one PostgreSQL database per logical install across all hosted metadata schemas under the existing database-wide writer lock. Require existing identity for lost-key clearing, without requiring the unavailable old key. | Startup/import scans up to128 metadata roots and needs access to them; unclaimed nonempty roots, row-security/unsupported relations fail closed. No second identity authority or automatic ownership transfer. Explicit raw administrative copy utilities remain trusted offline tools, not import decisions or tenant APIs. |
| DD-163 | 2026-11-07 | Refuse HTTP recall rebuild on the current shared unowned CRM, even for the install owner; never relabel all legacy mail as the signed caller. Keep existing scoped search and trusted offline source primitive. | Bulk HTTP indexing is unavailable until explicit CRM migration and verified native runtime routing. Restore only with identity/install/generation/ready-mapping proof, not a caller or engine label. |
| DD-162 | 2026-11-07 | Tool timeout cleanup targets only a fresh trusted invocation name; uncertain cleanup persists actionable state and fixed validated diagnostics, with no automatic rerun. | Bounded extra Docker API calls and a distinct unknown-stop status; active process-crash journaling and full cancellation remain separate lifecycle work. |
| DD-161 | 2026-11-07 | Hosted tool metadata uses cached per-thread SQL transports with transactional contexts that retain transport lifetime, while local SQLite behavior remains compatible. All consumers and explicit staged grant migration use the actual hosted target. | Additional per-thread connections and coordinated302-before304 schema/import locks; explicit enabled-tool/grant approvals, private archives and supported-host sandbox limits remain. |
| DD-160 | 2026-11-07 | Select native per-workspace CRM books and leased whole engines after direct/real-pooler and encrypted recovery proofs, replacing the proposed predicate facade/root-column rewrite. | Every runtime/service/worker must bind a trusted book; explicit legacy cutover, shared reputation/rates and fenced recovery remain mandatory. SQLite root must stay inside the durable directory; schemas under a shared role are not arbitrary-SQL isolation. |
| DD-159 | 2026-11-07 | Bundled template bootstrap only inserts missing IDs atomically; selected file/HTTP imports intentionally update existing rows as one batch. | Bundled wording changes no longer replace an existing customer's row automatically. Owners import deliberately to adopt new wording; runtime auditing/human approval remain mandatory. |
| DD-158 | 2026-11-06 | Optional PostgreSQL namespace connections set a validated schema with SET LOCAL inside every outer transaction, and wrap single statements in transactions; missing/reserved schemas fail closed. | Extra transaction boundaries for standalone statements; schema role is shared, so qualified arbitrary SQL must remain unavailable. Actual pooler and full cutover/restore proof required before runtime routing. |
| DD-157 | 2026-11-06 | Hosted content metadata uses versioned SQL and an explicit archive/reconcile/clear cutover. Compare source/archive/target file identity by inode as well as path; widen unbounded PostgreSQL counters to BIGINT. | Stop writers and supply a private durable archive; conflicts/future schemas require operator resolution. Only metadata moves; file/outbox durability remains separate. |
| DD-156 | 2026-11-06 | Bind a hosted database atomically to a declared stable OFFSETX_INSTALL_ID UUID; a different independent install must use another database. | Existing deployments must configure the UUID before upgrading, preserve it for recovery and never transfer another install's claim automatically. |
| DD-155 | 2026-11-05 | Keep the existing SQLite ToolRegistry file while importing only companion profiles/procedures into HostedStorage SQL. Require explicit owner approval, a complete private SQLite archive and exact row equality before clearing legacy companion rows. Refuse migration when any profile grants an executable tool because tool pins are not yet durable on the hosted server. | Operators must maintain two storage homes until the tool registry is migrated. Profiles with grants cannot cut over via this command yet, and a durable archive is required. It avoids silently losing executable grants and prevents future hosted profile edits from conflicting with stale local records. |
| DD-154 | 2026-11-05 | On hosted installs, store companion profile/skill rows in the existing HostedStorage SQL connection with cross-instance write leases. Keep ToolRegistry local until its execution pinning and secret retention can be migrated safely. Refuse hosted cutover if old local profiles conflict with hosted rows. | Split storage means the registered executable tool catalogue can still disappear on a free-plan restart. Local-to-hosted profile import is not automated, and the privacy removal adapter needs a hosted counterpart; production remains blocked until both are complete and tested. |
| DD-153 | 2026-11-05 | Map Scout, Maker, Poster, Analyst and Director to existing TrendStore, VideoEditorEngine, TrendPipeline draft, DistributionEngine and GtmService, respectively, with owner-only dispatch and existing human review before publishing. Never let a model invent a new action or send a post merely by choosing a role. | The first role API is owner-invoked and not a fully autonomous team; real provider, browser, workspace, durable storage and UI acceptance remain unverified. |
| DD-152 | 2026-11-05 | Permit only one explicit child-companion reasoning level, at most three independently scoped children and a parent synthesis through the existing broker. Never give model children tool execution or automatic posting; each child output becomes untrusted data for the parent. | The first version supports bounded reasoning only, not live child browser actions or the complete five-role autonomous workflow. Larger plans require owner-reviewed escalation and audited side-effect controls. No automated QA evidence yet. |
| DD-151 | 2026-11-05 | On-demand companion playbooks are stored as workspace-owned, bounded SQL text and are loaded only by explicit owner-authorised IDs, never through page text/model suggestion. Pass selected content in scanned broker instructions instead of privileged hidden system prompts. | Every skill selection needs an owner action. Procedures and existing large companion profiles can exceed the 6000-character model instruction limit and are refused rather than silently shortened. Hosted persistence for the local tool registry remains open under S-06.03.06. |
| DD-150 | 2026-11-05 | Use a repeatable-read exported PostgreSQL snapshot, streaming AES-256-GCM with a separate backup key, and verified ciphertext in an independent S3-compatible bucket instead of placing a plaintext archive on the Render disk or relying on a short hosted database history. Restore only to a separately confirmed empty PostgreSQL database. | Requires customer-owned bucket/IAM, separate key custody, official PostgreSQL binaries, independent scheduling and recovery drills. Temporary plaintext exists only during authenticated restore on the recovery host; it is removed on exit. Until those external and operational gates pass, source implementation is not a production backup. |
| DD-149 | 2026-11-05 | Image and video attachment access must depend on the image row's stored workspace_id, never only on a globally shared CRM campaign ID (Q-27 unresolved). Add SQL owner predicates to lists *before* LIMIT, check actual owner before image generation or approve/reject/regenerate, and enforce the same for image bytes and video handoff. Keep ImageStore's optional workspace_id argument so standalone/migration callers preserve compatibility. | An authenticated user cannot view or change another workspace's image record under the new source-level rules. Collaboration or ownership reassignment requires an explicit reviewed permission model. Automated proof and customer release remain open until Render build minutes are restored and full QA executes. |
| DD-148 | 2026-11-05 | Enforce existing immutable workspace_id at the video resource boundary (projects, imported media, renders and reviews), not CRM campaign ownership. Use SQL WHERE workspace_id filters before LIMIT for list endpoints, engine owner checks before edits/reuse/AI transcription, and 404 for inaccessible direct media/render downloads. Keep optional workspace_id on VideoStore list APIs so standalone internal migrations and legacy local-only callers retain current behaviour. | Two workspaces may share the same CRM campaign ID until Q-27 is answered yet cannot exchange or edit each other's video material. Explicit owner scoping is required for each new video entry point. Legitimate collaborative sharing would need a separately reviewed permission model. |
| DD-147 | 2026-11-05 | Use the established install-owner permission gate for subject-access and erasure, including the confirmation phrase, rather than relying on logged-in workspace ID and a known deletion-preview ID. A workspace's data-ownership model (Q-27) is undecided and the CRM can be globally shared, so any ordinary workspace can currently match unowned records. | Non-owner workspace users cannot directly request a subject-access export or execute erasure, including for their own records; an authorised install owner must handle such requests. Revisit only after a reviewed per-workspace CRM ownership/membership policy and owner-approved privacy-operator delegation exist. |
| DD-146 | 2026-11-05 | If a paid text provider returns no usable token receipt, all zeroes, NaN/infinity, a boolean or a malformed count, the shared broker uses a labelled estimated cost rather than labelling the call free or throwing after transport. Keep legitimately zero output tokens when input tokens are positive, and preserve the existing atomic reservation. | Character-based estimates are imprecise and can under- or over-state the real invoice. A hard cost bound still depends on a reviewed price list and provider-context assumptions. Revisit only when provider-specific authenticated billing evidence and tighter preflight bounds can be verified. |
| DD-145 | 2026-11-04 | Treat Unicode surrogate code points in nested video-edit keys and values as invalid input, and use escaped ASCII when measuring JSON size; never encode unchecked user-supplied text as UTF-8 from a request validator | Valid Unicode text remains supported but a malformed escaped surrogate is refused with 422 instead of reaching the engine. Escaped-ASCII byte measurement can reject large non-ASCII batches sooner than a raw UTF-8 count. Full-app and independent security evidence remain required. |
| DD-144 | 2026-11-04 | Validate each nested video edit with strict Pydantic schemas before opening the project, retaining the existing operation registry, both historical operation aliases, and one-commit batch editing. Bound nested text/complexity and total payload size rather than accepting unlimited generic JSON. | Ambiguous previously accepted edits and batches larger than 512 KiB now return 422. Any legitimate very large drag must be split. Edit-specific rules still belong to the existing engine; the A22 audit of other write APIs remains open. |
| DD-143 | 2026-11-04 | Retain fixed sandbox UID/GID 65534 and deny host-root traversal (job root 0700), but make only that job's directly bind-mounted /work folder sticky-writable (01777); apply modes using no-follow directory file descriptors and refuse symlinks | The POSIX mode fix is not a Windows Docker Desktop permission proof, and generated files with restrictive modes may need explicit post-job export handling. The work directory must never be shared between unrelated jobs and the job root must remain a dedicated private path. Revisit if a sized volume or id-mapped mount becomes available. Native Docker runtime and independent penetration remain release gates. |
| DD-142 | 2026-11-04 | For keyed HTTP CRM mutations, commit the mutation and saved response in one SQLite BEGIN IMMEDIATE or PostgreSQL advisory transaction; bind a SHA-256 fingerprint of canonical request and authenticated caller; external email/AI actions reserve an in-progress key before transport and refuse automatic replays after uncertainty | A claimed external operation may remain unresolved after a crash and requires operator reconciliation; old unverified key rows return 409 and require new keys; the CRM transaction cannot make a third-party provider atomic. Do not hold a database lock while network operations are in progress. |
| DD-141 | 2026-11-04 | Reserve a conservative AI request and USD amount in **both** the physical provider-key and workspace quota counters inside one durable transaction **before** egress; reconcile actual usage once and retain uncertain/crashed reservations rather than pretending unused credit | Hard USD caps with an unpriced model or a potential full-context response can refuse otherwise valid requests; stale or corrupt counters refuse sending until repaired; pending tickets can consume allowances after crashes. The ledger grows until an audited retention and reconciliation policy exists. Revisit with provider-enforced spend ceilings, a trusted pricing catalogue and crash recovery runbook, never by removing the pre-send reservation. |
| DD-140 | 2026-11-04 | Classify provider-factory exceptions as definitely pre-send, retry only a declared `RetryableDeliveryError` under the existing five-attempt limit, and keep unexpected send-time errors in `delivery_unknown` quarantine | Factory code must remain side-effect-free for delivery: if an adapter ever sends mail inside its constructor, this distinction becomes unsafe. An unknown constructor failure stops this job and needs operator review; safer than automatically resending an uncertain attempt. |
| DD-139 | 2026-11-03 | Partition AI response cache by actual model, SHA-256 of the system instructions and request generation settings, alongside the exact payload and existing workspace/permission boundaries; never store raw instructions in the index | Old partition entries become misses, duplicated calls until new cache warms; revalidate if model generation contracts change. |
| DD-138 | 2026-11-03 | Disable lexical near-match caching for factual AI tasks rather than guessing whether changed words, numbers or negation are equivalent | More real provider calls and higher potential spend, but silently wrong facts are unacceptable. Revisit only if a task-specific semantic-equivalence proof and tests exist. |
| DD-137 | 2026-11-03 | Treat a browser Enter key with no recognised consequential intent as a submit action requiring a human decision, instead of trusting DOM focus/English button labels | Legitimate Enter in search boxes and editors can now ask for approval. This cost is deliberate: any page can attach hidden keydown submission logic, so no reliable preflight DOM label can prove it safe. Revisit only with an enforceable browser-side action effect boundary and action-bound human approval; independent live pen and click/Space acceptance remain separate. |
| DD-136 | 2026-11-03 | Keep `image_size` as lightweight header classification for the video timeline; use a separate private `_fully_decode_image` only inside generated-image approval `run_gates` | Two similar image-reading functions exist because video routing must recognise still-picture headers, including incomplete uploads, while approving AI images requires verified pixels. Tests now lock down the split; revisit if the media APIs adopt one unified bounded decode contract. |
| DD-135 | 2026-11-03 | Use full Pillow image decoding rather than trust headers, enforce 16 MiB encoded, 16.8 MP raster and 8192 maximum dimension; reject animations and MIME spoofing | Adds native decoder overhead and refuses larger or multi-frame media. Revisit after memory/CPU measurements and a dedicated animation contract; prevents malformed generated output being presented to reviewers. |
| DD-132 | 2026-11-01 | Restore the existing AI layer in the public demo and derive each visitor AI workspace from its verified signed session token; keep the real broker/trust boundary and delete only that session's keys on logout | A new login cannot recover its earlier session's AI chats or keys, and visitors must connect their own provider. Keys are encrypted on the demo server, not kept solely in the browser. Demo data remains disposable; arbitrary CRM/browser execution and original-site upgrade require separate existing permissions/data protection. |
| DD-131 | 2026-11-01 | Give public visitors a separate disposable sample-only installation, non-owner account, read allowlist and explicit visible credentials instead of a login over the private CRM | Adds a separate free Render service. Public visitors can browse sample CRM data but cannot mutate it, connect services or use AI. Sample data is recreated after disposable storage loss; this does not solve production tenancy or durability. |
| DD-130 | 2026-10-31 | Add an in-process owner-only active-run registry and cancellation request endpoint for bounded chat browser reads, using the existing asyncio task and workspace lease rather than starting a second scheduler or persisting live task IDs | This cancels only tasks running in the same web process; multi-instance cancellation, real browser test, disconnect behaviour, observable progress and true attended UI are still release gates. HTTP 202 means a cancel request, while the interrupted POST returns cancelled only after the runner finishes cleanup. |\n| DD-129 | 2026-10-31 | Add a bounded owner-initiated read-oriented HTTP browser run by reusing the existing RoutineAgentExecutor/AgentRun with chat grants, strict per-action permission refresh and workspace lease; deliberately enforce unattended domain limits and deny write-like browser verbs until a live watch/cancel session exists | A public GET may still cause site-side effects and browsing remains unavailable for attended-only sites. Response is synchronous with a 115-second limit and uses a process-local chat grant; it is not a full attended-agent experience. Nested Docker/browser smoke, real owner approval UI, multi-instance coordination, production egress firewall and durable trace storage still need separate acceptance. |\n| DD-128 | 2026-10-31 | Tie owner-approved attended browser grants to authenticated AI chat ownership and keep them process-local with a one-hour maximum lifetime and closure on chat deletion, rather than persist or broadcast approvals | An approval ends on restart and does not work across instances; users must explicitly re-approve. The AI Copilot is not a browser runner, so the future attended-agent entry point still needs to pass these grants to AgentRun and render a real approval control. Existing globally denied tools cannot be elevated. |
| DD-127 | 2026-10-31 | Keep the public WorkspaceAISettingsStore.save path but add strict mode only for owner browser-permission updates, checked inside the existing exclusive write lock, instead of trusting an API preflight read | Adds an extra strict locked document read for security-sensitive updates; a damaged settings file blocks permissions changes until repaired rather than letting the API overwrite it. Legacy unrelated settings writes continue with their lenient semantics. |
| DD-126 | 2026-10-31 | Reload scheduled-agent browser permissions before each action and refuse on unreadable/malformed stored policy instead of using a run-start snapshot | Adds a store read per action and pauses the run when policy storage fails. Other consumers keep their existing lenient settings reader; independent live revocation/penetration acceptance and attended-chat permission lifecycle are still needed. |
| DD-125 | 2026-10-30 | Keep load-balancer web readiness independent from enabled optional scheduler operations; expose a private, fail-closed operator signal instead | The owner must monitor this signal or connect an alert sink; it does not itself page anyone, and cannot certify health of a separately deployed email worker without persisted heartbeat proof. |
| DD-124 | 2026-10-30 | Store workspace browser-action policies in the existing hosted AI settings, rather than create a second SQLite policy database; default to allow for existing installs and treat global deny as a hard ceiling | Avoids a second lost-on-redeploy store and a migration; initial historical runs keep their previous behaviour until owner changes policy. A dedicated chat-grant API, audit approval identity and end-of-conversation event are still required before full S-06.01.02 signoff. |
| DD-123 | 2026-10-30 | Show owner-only inventory-derived data durability instead of treating a configured hosted database as proof of full production readiness | Does not migrate files, enable hosted production or certify backups; Q-29 external backup, S-06.03.06 remaining stores and a verified mount and restore remain release conditions. |
| DD-122 | 2026-10-30 | Pre-read video multipart request bodies into a size-limited temporary spool before Starlette's multipart parser rather than rely on endpoint UploadFile limits | Costs one extra disk write/read per accepted video, bounded by file budget plus 16 KiB; two concurrent streams per worker, not global across web replicas. Revisit when adding a streaming object-store media intake or a reverse proxy upload limit. |
| DD-01 | 2026-08-25 | No proxy inside the browser box | The allow-list lives in the browser, not at the socket |
| DD-02 | 2026-08-28 | off_CRM never handles a password | Sign-in cannot be automated at all |
| DD-03 | 2026-09-05 | A signed-in page counts as private by default | Planning fails closed without an approved high-trust model |
| DD-04 | 2026-09-06 | **No Cloudflare or anti-bot evasion. Ever.** | Pages that challenge a real browser stay unreachable |
| DD-05 | 2026-09-06 | Ten verbs, closed. No `evaluate`, no code | Some pages cannot be driven at all |
| DD-06 | 2026-09-10 | The trace *is* the progress — no checkpoint file | Resume costs a full replay of the log |
| DD-07 | 2026-09-10 | Page text never enters `trace.jsonl` | Every quote needs a second file beside the log |
| DD-08 | 2026-09-10 | Injection is recorded, never blocked | An attack is visible but not stopped |
| DD-09 | 2026-09-10 | `goto` is exempt from the duplicate-action guard | A URL whose GET has a side effect is not protected |
| DD-10 | 2026-09-11 | The step's signature is the record of what ran, not its English | Every writer of an action step must add the marker |
| DD-11 | 2026-09-11 | A wall **may** stop a run, though injection may not | A wrong match costs the owner a glance at a browser |
| DD-12 | 2026-09-11 | `needs_human` can be resumed; `human_gate` cannot | Two endings that look alike behave differently |
| DD-13 | 2026-09-11 | The provider's own token counts beat our character count | Two numbers to explain instead of one, so each call says which it is |
| DD-14 | 2026-09-11 | The run's estimate rides on `run_started`, not its own step | Less visible in the log than a step of its own would be |
| DD-15 | 2026-09-11 | The ceiling predicts from the worst decision so far, not the average | Runs stop a little earlier than they strictly need to |
| DD-16 | 2026-09-11 | A resumed run re-applies the ceiling it was started with | Raising it needs an explicit argument, which is easy to forget |
| DD-17 | 2026-09-11 | An unattended run may not use a countdown at all | The attended and unattended paths through the gate are different code |
| DD-18 | 2026-09-11 | Shared state is shared by construction, not by asking callers | A class-level registry keyed by file, which is global state by another name |
| DD-19 | 2026-09-11 | The pace floor records a deadline, not a last-seen time | A run reserves its slot before it knows whether it will use it |
| DD-20 | 2026-09-16 | A latency ceiling stops new work at operation boundaries; it does not kill an operation already in flight | The run can exceed the ceiling by the latency of one already-started operation; the overrun is measured and reported |
| DD-21 | 2026-09-18 | Keep crawl scheduling deterministic and local; do not add ML, Redis or a second crawler framework | SQLite is a single-host frontier today; a future multi-host crawler must move this boundary to shared storage |
| DD-22 | 2026-09-20 | Owner-authorized build-ahead may consume a code-complete upstream story in IN_REVIEW, but downstream work also stops at IN_REVIEW until the dependency chain is verified | More review debt can accumulate before the owner's dedicated verification pass |
| DD-23 | 2026-09-20 | Extraction packs are validated JSON data over the existing Scrapling parser; no parser plugins, templates, code or AI | DOM changes require pack maintenance and semantic extraction is intentionally absent |
| DD-24 | 2026-09-20 | Competitor teardown starts as deterministic structure mapping into the existing recipe/assembly/review path | It cannot infer subjective creative intent; adding AI later requires measured eval evidence |
| DD-25 | 2026-09-20 | Explicit privacy deletion removes a whole matching trace run and deletes CRM identity data last | A run containing mixed subjects can lose unrelated trace context, but append-only audit history is never silently rewritten |
| DD-26 | 2026-09-20 | Browser platform identity, pacing and default budgets come from one packaged validated registry | Changing a built-in platform declaration requires a code/config release rather than a runtime admin edit |
| DD-27 | 2026-09-20 | PLAN.md is mutable steering state, while every model decision captures the exact plan version it saw into the append-only trace | The same plan text exists once as current state and again as historical evidence |
| DD-28 | 2026-09-20 | Companions are rows in the existing tool-registry SQLite DB, with exact memory scopes and execution-time tool-grant checks | Companion persistence is coupled to the local tool-control database until the broader workspace storage story moves it |
| DD-35 | 2026-09-23 | A request schema bounds a body's shape — types, sizes, unknown fields — and leaves required-ness, allowed values and clamping to the older handlers that already refuse with a sentence | Those fields accept any string up to their size, and the handler, not the schema, is where to look for the rule |
| DD-36 | 2026-09-23 | A ValueError's reason goes back to the caller, bounded to 500 characters, unless the credential scanner flags it | A reason that quotes the caller's own input is echoed; only credential-shaped text is withheld |
| DD-37 | 2026-09-23 | The audit's live harness (`verification/`) and its two GitHub workflows stay on the archived branch; they were not ported | The Chrome, PostgreSQL and Docker acceptance run is not in `develop`; its WP1 container check was replayed by hand instead, and `S-06.02.23` owns bringing it back |
| DD-38 | 2026-09-23 | Both Render services stay on the free plan and neither claims production; they deploy on commit, not when checks pass | Anything typed into either is lost on restart until the owner pays for a disk (Q-26); a push deploys even if it would have failed CI |
| DD-39 | 2026-09-23 | A restore reopens services through the same function startup uses, not a list kept beside the restore code | `app.py` owns one more function; a store added to startup is reopened after a restore with no second list to forget |
| DD-40 | 2026-09-22 | The strategy brain picks channels, sources and shapes from declared lists; a model never writes a campaign structure | A strategy the vocabulary cannot express cannot be proposed until someone adds a registry row |
| DD-41 | 2026-09-22 | Product details travel only in classified request fields, never in a system prompt and never in `instructions` | At a `minimal` policy the model sees only the one-liner and the plan is thinner — the plan says so |
| DD-42 | 2026-09-22 | Apply creates campaigns paused, imports nobody and spends no Apollo credit | One more deliberate step per campaign before anything runs |
| DD-43 | 2026-09-22 | A plan's goal is replies or views only | An owner who thinks in meetings translates to replies until meetings link back to campaigns |
| DD-44 | 2026-09-22 | Plans send email only on the targeted-outreach stream | A genuine opt-in list cannot be planned for from this screen |
| DD-45 | 2026-09-22 | A review stops at the first thing wrong, in a fixed order, the pipe before the copy | A campaign with two problems shows them one review at a time |
| DD-46 | 2026-09-22 | Campaign-to-product links live in a table `gtm` owns, not a new column on `campaigns` | The campaigns screen cannot join to products in SQL; it has to ask `gtm` |
| DD-47 | 2026-09-22 | The review imports `pacing.decide()` but repeats `sales.py`'s ten-line Wilson interval, pinned equal by a drift test | Importing `outreach.sales` runs `outreach/__init__`, which pulls the whole engine and pandas into a pure module; the price is a copy a test must hold equal |
| DD-48 | 2026-09-22 | A forbidden claim in a model's plan removes that field; it does not refuse the whole plan | The owner can receive a plan with a named gap instead of no plan |
| DD-49 | 2026-09-22 | Apply is idempotent per channel and marks the plan applied only at the end, instead of one transaction | Campaigns and links live in two stores. A crash between creating a campaign and linking it leaves one unlinked campaign, and the per-plan lock holds only inside one process |
| DD-50 | 2026-09-22 | The review reads the pacer's `steering` flag, not only its action: "hold" means *not enough data* only below the pacer's own floor of measured posts, and a hold or a cut for any other reason (a deadline passed, the owner's cap) is `pacer_idle` with no remedy | Two more finding codes than the design table first had (`pacer_idle`, `window_ended`), and the review depends on a field of `PacingDecision` rather than one word. Wrong if the pacer's actions ever carry that meaning themselves |
| DD-51 | 2026-09-22 | A remedy with no screen says so — `set_up_posting` names the API — rather than linking to the nearest screen | The owner reads an API path in a product screen. Wrong once `S-12.02.06` gives posting a screen, which should replace the sentence |
| DD-52 | 2026-09-22 | When a model's review skips a channel whose finding permits something, that channel gets the rules' first remedy, with a note | A model cannot choose "say nothing" about a blocking finding. Wrong if owners start reading the filled-in remedies as the model's advice; the note is what prevents that |
| DD-53 | 2026-09-22 | A version's review counts only the sends since that version was applied, by subtracting a baseline Apply records, rather than the campaign's lifetime totals | A new version starts from zero data, so it waits for 20 fresh sends before its copy is judged even when the angle did not change. Wrong if revisions that keep the copy become common; then carry the data over for an unchanged angle |
| DD-54 | 2026-09-22 | A closed window — ended, under 7 days left, or the goal met — starts a new window at the first version's size, instead of refusing to revise | The owner does not choose the new window's size here; they draft a new plan for a different goal. For views the pacer counts views already earned toward the new goal, and the note says so. Wrong if owners want a new goal size per window, which needs the revise body to accept one |
| DD-55 | 2026-09-23 | A plan's angle reaches what is sent through the product link — posts use the applied version's angle, and templates may say `{product_angle}` — rather than by rewriting the owner's templates | An email changes only if its template uses `{product_angle}`; a template that does not keeps saying what it said. Wrong if owners expect every email to change with the plan; then the draft writer needs the angle as an input, not a placeholder |
| DD-56 | 2026-09-23 | *Revises DD-53's mechanism.* A version's baseline is taken from the review it was written from, not recorded when it is applied | Sends between the review and the Apply count toward the new version though the old angle made them. Chosen because the new version's goal is "what was left at the review" — counting from anywhere else loses replies or counts them twice (`D-95`) |
| DD-57 | 2026-09-23 | A paused posting campaign publishes nothing: its due posts are skipped and stay scheduled, and content automation makes nothing for a paused pair | Pausing now also holds posts the owner already approved, where before it held nothing. That is what pause means everywhere else in off_CRM, and a plan's "nothing has sent" depends on it (`D-87`) |
| DD-58 | 2026-09-23 | Apply never changes an archived campaign — not to pause a dropped channel, not to run a kept one — and says so | A revision whose channel's campaign is archived does not run that channel until the owner unarchives it. Wrong if owners archive to mean "pause"; then Apply should ask |
| DD-59 | 2026-09-23 | The install owner — who may back up, restore, or run and configure the install's timers — is whoever acts as the install's own workspace, `local`: the install token, the demo login, or a server run without auth. Not the token alone, as workspace administration requires | On Render the owner signs in with the demo login and has no token (none is made when a login is configured), and a backup is how that owner keeps data across a free-plan deploy. A workspace login created with the id `local` is the owner too |
| DD-60 | 2026-09-23 | The shared engine's product reader learns its caller from a per-request marker the security middleware sets, rather than every drafting call taking a workspace argument | The engine keeps its signature. An unsigned request carries "" and is refused. But a missing marker means "a timer" and reads through the link, so drafting moved onto a thread that does not copy the request's context — a bare `Thread`, `run_in_executor` — would read another workspace's product. None does today; `asyncio.to_thread` and FastAPI's threadpool copy it. The stronger design, a timer that marks itself and a missing marker that refuses, is the second review's to weigh |
| DD-61 | 2026-09-23 | Drafting a campaign linked to another workspace's product is refused with a sentence, not drafted without the product | That login cannot write drafts for that campaign at all. The alternative looked like success and skipped the product's forbidden-claim checks |
| DD-62 | 2026-09-23 | A backup or restore stops the scheduled jobs first, for at most 30 seconds, while requests still flow; one that will not stop refuses the operation and keeps running | A backup can be refused while a long job runs. The app is never held at 503 waiting for one |
| DD-63 | 2026-09-23 | Compose mounts the host's `./local_data` at the image's new data path, rather than moving to a named volume | Existing installs keep their data with no migration step; the folder is owned by the container's user (10001), as the old image's files already were |
| DD-64 | 2026-09-25 | Provider keys come only from the app: the `OFFSETX_AI_<PROVIDER>_KEY` fallback is removed, not limited to the owner | A headless install can no longer be keyed from its environment. One path for keys is the owner's rule, and the fallback served every workspace (`D-151`) |
| DD-65 | 2026-09-25 | *(Amended the same day after the fresh-context review.)* A model is trusted as much as its provider, or less — the lower of the provider's tier and the model's limit, where the limit is the model's own setting, else the cap from who built it. The provider sees every byte, so blocking it blocks every model on it. A model setting past its origin cap needs a typed reason; one above its provider is refused. A full-access grant never lifts a model held below its provider. Every change is kept in a bounded history | A model can never be trusted more than its host, even deliberately. The first version ("the model's own setting wins both ways") let a blocked provider keep routing to a model with its own setting (`D-156`) |
| DD-66 | 2026-09-25 | *(Amended 2026-10-02 at the owner's word: not only Neon — Render's PostgreSQL too, and build so the install can move to a PostgreSQL on AWS or Azure later.)* Durable data on the free plan goes to a hosted PostgreSQL — any PostgreSQL 13 or newer, the code naming no host; Neon free recommended to start, as Render's free database is deleted with its data after 30 days plus 14 days' grace — with the database address and one master key set once by the install owner; provider keys are still typed in the app | Weeks of work and a network dependency, instead of a monthly disk fee. Supabase was rejected: its free projects pause after a week idle |
| DD-67 | 2026-09-25 | *(Amended 2026-09-26 after the third and fourth fresh-context reviews.)* The owner's full-data grant (`BUILD_STATE.md` §5.1) reaches only a known model trusted at its provider's default tier or higher; lowering the provider pauses it, and returning to the default resumes it. While it stands it lifts what the models it covers are sent to its level — never lowers it. The owner's own "How much to send" level is kept underneath, unchanged; the form offers only levels up to the provider's standing trust (its default, or the owner's raise), and a save above that, from the API, is stored cut and reported as cut. A grant that can change nothing — on a blocked provider, a lowered one, tier A, or where no switched-on model is at the default — is refused, and the screen offers it by the same rule | The grant is not per model: a model held below its provider's default never gets it, even deliberately — raising that model's own trust to the default is the way. Lowering one provider can move its tasks to another, whose grant then decides what it receives (the broker's highest-tier-only rule). Full data above the standing trust is the grant's job, not the form's. Judging the grant against the provider's current tier let lowering raise what was sent (`D-167`); writing it into the owner's level lost that level (`D-176`); letting it decide alone let withdrawing raise what was sent (`D-186`) |
| DD-68 | 2026-09-25 | *(Amended 2026-09-26 after the third and fourth fresh-context reviews.)* Whose a provider profile is, is recorded by the server from the login that saved it — the install owner's is `local` — never taken from the request, and checked in the same write that saves it. A draft uses only the caller's own profiles. A profile saved before this is in no draft chain until the install owner settles it in Settings, under "Provider profiles to confirm". Confirming takes the API key the profile holds: its label proves nothing, since before `05e9738` every login's saves could read "default". It goes where the pressed Confirm button says, and only somewhere the list offers: the owner always — the key proves it — and, first, the client workspace its label names, if one does. Each button sends its own destination, and Enter in the key box confirms only a profile with one place to go — it does not press the first button. "default", "local" and an empty label name the owner whatever a workspace is called. One with no key stored — a template engine needs none — cannot be confirmed, only removed; none is adopted automatically, and a waiting profile cannot be saved over | An owner who no longer has a profile's key, or whose profile needs none, must remove it and add it again, through the API until `S-06.02.35`. Proof by key is the only evidence off_CRM has: labels were typed by whoever saved them, and nothing recorded who that was (`D-165`, `D-166`, `D-177`, `D-185`, `D-190`, `D-191`, `D-194`). With two places to go, Enter only says to press a button: one more click, as the first button would have sent the owner's key to a client (`D-197`) |
| DD-69 | 2026-10-02 | The spend and call counters behind each provider limit move to the hosted database with the keys and settings (`S-06.03.02`), though the design's phase 1 did not list them | One more document in the database. A free Render service loses its disk at every spin-down after 15 minutes idle, so a daily limit counted on that disk starts again from zero many times a day — a limit that is not one (`D-198`) |
| DD-70 | 2026-10-02 | The hosted stores are written for any PostgreSQL host, not for one: the URL is passed through untouched, a dropped connection is reopened but a failed statement never re-sent, no server-side prepared statements, a schema version per store (`offcrm_schema`), and the master key for provider keys only ever in the environment | A round trip to check a connection idle 30 seconds or more, and statements planned each time. Bought: Neon's sleep, Render's internal URL, a pooled URL, and a later move to AWS or Azure all work with no code change, as the owner asked on 2026-10-02 |
| DD-71 | 2026-10-03 | The CRM schema says `BIGINT` and `DOUBLE PRECISION` where it said `INTEGER` and `REAL`, so one DDL serves both backends; nothing rewrites SQL types at run time (`S-06.03.03`) | A schema file that reads less like SQLite. SQLite gives the new names the same affinity and leaves existing files alone; PostgreSQL's `INTEGER` stops at about 2.1 billion and its `REAL` keeps about 7 digits, and a regex over DDL is the pattern-matching that corrupts quietly |
| DD-72 | 2026-10-03 | A CRM transaction asked for as `immediate` takes a PostgreSQL advisory lock first, so one writer at a time holds across processes there as `BEGIN IMMEDIATE` holds it on SQLite (`S-06.03.03`) | Those transactions wait on each other, as they already did on SQLite. Without it, the web app and the email worker could both claim the same delivery job under PostgreSQL's default isolation |
| DD-73 | 2026-10-03 | CRM search compares `lower(column)` with `lower(term)` on both backends rather than `ILIKE` on one (`S-06.03.03`) | No index helps a `%term%` search either way. One query for both, and PostgreSQL's `lower` also folds non-ASCII letters, which SQLite's `LIKE` never did |
| DD-74 | 2026-10-03 | A local CRM file stops a hosted start only for rows the owner put there: the built-in templates and expert notes every start writes are recognised by asking the real seeding (an engine over a scratch file), not by a list kept here (`S-06.03.03`) | 21 ms once per process, and only when the database is on and a CRM file exists. Bought: no second copy of the seed to drift, no refusal for an install that never held the owner's data, and a template or note the owner wrote still counts |
| DD-75 | 2026-10-03 | **Corrects `DD-73`.** Its "PostgreSQL's `lower` also folds non-ASCII letters" reads as a gain on both; it is a difference. Search ignores case for A–Z on both backends and for accented letters on PostgreSQL only ("évora" finds "Évora" there, not on SQLite). SQLite's `lower` is left as it is (`D-237`) | The two backends answer an accented search differently, written in `HOSTED_STORAGE.md`'s limits. Replacing SQLite's `lower` would make them agree, but the unique index `idx_contacts_email_ci` was built with the old one: a uniqueness check that disagrees with its own queries. Wrong if accented names turn out to be searched often on SQLite installs |
| DD-76 | 2026-10-03 | A CRM copy replaces the built-in templates and expert note already in the destination, rather than refusing a destination that holds any row (`S-06.03.03`, `D-227`) | A destination holding a row the owner wrote is still refused, and telling the two apart reuses `DD-74`'s scratch seeding. Refusing everything was simpler and made the import impossible once any tool had started on the database |
| DD-77 | 2026-10-03 | On PostgreSQL a CRM write waits at most 5 seconds for another writer (`SET LOCAL lock_timeout`), then refuses with "the CRM is busy", as SQLite's `busy_timeout` already did (`S-06.03.03`, `D-229`) | A write behind a slow one fails and must be tried again, where it would have gone through late. Bought: one stuck worker cannot freeze every request in the web app. Wrong if a legitimate write is found holding the lock for longer |
| DD-78 | 2026-10-03 | Only the install owner is told where the CRM's database is; a workspace user sees "PostgreSQL" or "SQLite file" (`S-06.03.03`, `D-232`) | A workspace user cannot tell which host or file their data is on. The host, user and database name help an attacker and nobody else in a workspace |
| DD-79 | 2026-10-04 | Screen navigation focuses main with `preventScroll` then explicitly resets the window to its top (`S-06.02.25`, `D-137`). Chromium showed delayed warnings remain visible without another error-triggered scroll | Switching screens gives up the prior scroll position. Revisit if navigation gains deliberate position restoration. An extra scroll on background errors could interrupt someone already reading, so it is omitted |
| DD-80 | 2026-10-09 | Failure traces contain exception types and frame locations, never messages, source lines or locals; serialized JSON is never password-redacted | Less diagnostic detail; static metadata must stay allow-listed and IDs must stay searchable |
| DD-81 | 2026-10-09 | Every job/watch cycle owns a fresh de-duplication scope, transferring only the reference of an escaping exception to its caller | A small context/propagation seam to preserve exception types without retaining every cycle in a long-lived command |
| DD-82 | 2026-10-09 | Unexpected failures become safe API errors and nonzero CLI outcomes; known operator advice is explicitly mapped to fixed sentences | Generic failures need operator lookup; tests that expected raw exceptions from public API/CLI boundaries change while internal exceptions remain typed |
| DD-83 | 2026-10-09 | Plans declare disabled posting pairs; Start enables one, proposal decisions bind to exact identities, and declared media is revalidated before publication | A pair needs explicit Start after a global stop; stale proposals require refresh; unavailable attachments fail instead of becoming text-only posts. Revisit for workspace timers or official social adapters |
| DD-84 | 2026-10-12 | For a WebM shorter than 4096 bytes, inspect declared video tracks and nonempty encoded sample blocks instead of globally lowering the byte floor (S-06.02.39/A34) | Adds a small EBML scan and cannot itself decode codecs. Independent ffprobe and a real browser export remain acceptance requirements; MP4 retains the original rule. Revisit if codecs or small-file formats expand |
| DD-85 | 2026-10-13 | New workspace login `local` is explicitly owner-confirmed at the install-token API boundary (S-06.02.36), while existing logins and bootstrap are unchanged | A caller that previously created another owner by picking `local` must add a true JSON boolean; direct bootstrap remains a trusted internal operation |
| DD-86 | 2026-10-13 | CLI restore leases discover actual workspace roots from sidecar lock/journal ancestors, instead of inferring the root from cwd only (S-06.02.28) | A copy of a workspace with neither a lock sidecar nor restore journal cannot be discovered from an arbitrary file path; real restart and concurrent restore tests remain the acceptance gate |
| DD-87 | 2026-10-13 | Provider balance checks allow only hardcoded, documented vendor endpoints and show local usage separately (S-06.02.34) | New vendor balance endpoints need deliberate engineering updates; provider rate-limit header capture and a live credential check remain unfinished rather than returning a guessed figure |
| DD-88 | 2026-10-13 | Video director user style and linked ProductTruth travel only in classified CAMPAIGN fields, with system instructions fixed and logged (S-12.01.03) | Providers with a policy too thin for campaign data now legitimately refuse a styled/product-directed request; older egress rows contain blank prompt history and cannot reconstruct earlier calls |
| DD-89 | 2026-10-13 | Frontend CI must fail on a real npm audit rather than declare fixed vulnerabilities by checking only pinned direct versions (S-06.02.16) | The build may be blocked until npm registry and runner access return; no lockfile upgrade can be certified without network-backed dependency installation |
| DD-90 | 2026-10-13 | GTM reference evals require 30 fully judged real cases, never synthetic starter counts; imported unscoped expert chunks are withheld from nonlocal workspace models (S-12.02.05) | A/B promotion stays unavailable until user sources real corpus/cases and expert storage gains tenant ownership; third-party materials stay in campaign-class notes instead of instructions |
| DD-91 | 2026-10-13 | Production BrowserBox refuses launch through unrestricted Docker bridge until destination-level network isolation is proven (S-03.01.03/A07) | Browsing through BrowserBox is unavailable in production pending an operator-controlled egress network; local development remains possible but must not be treated as safe from DNS rebinding. Revisit after real zero-private-connection Chrome/Docker tests |
| DD-92 | 2026-10-13 | Temporarily refuse the unsafe JS-rendered Crawl4AI fetch path instead of trusting preflight DNS + Playwright route checks (S-05.01.04/A08) | JavaScript-only discovery sites cannot be crawled until verified destination-IP enforcement exists; safe_http remains available. Revisit only with a live firewall/proxy and DNS-rebind regression |
| DD-93 | 2026-10-13 | Reuse the existing authenticated contact offset API for 100-row pagination instead of caching a 500-row client list (S-06.02.41/A23) | Adds page requests and a small UI state; changing filters resets the page. User acceptance still needs a real large campaign |
| DD-94 | 2026-10-13 | Escape spreadsheet formulas only in human-readable report copies, leaving CRM and internal credit/identity ledgers in their original representation (S-06.02.42/A19) | Exported dangerous strings gain a leading apostrophe; internal CSV ledgers should not be opened in Excel. Retaining state fidelity avoids breaking deduplication |
| DD-95 | 2026-10-13 | Revoke individual signed workspace browser sessions by storing SHA-256 digests with expiry in the same SQLite/PostgreSQL auth database (S-06.02.43/A06) | Every cookie verification needs a revocation lookup and a hosted schema step; rollback to older code requires rotating the session-signing secret to prevent revoked-cookie replay |
| DD-96 | 2026-10-13 | Give Contacts a filtered all-page CSV rather than changing its existing full-campaign report, with no durable intermediate file (S-06.02.44) | Export only named operational contact fields under a consistent CRM read transaction; cap at 50,000 with explicit refusal; preserve full-campaign report and its consumer contracts |
| DD-97 | 2026-10-13 | Discover category/A-B variant filter values from the chosen campaign instead of shipping hardcoded client constants (S-06.02.45) | Adds one read-only authenticated facet endpoint, avoiding stale choices or mixed campaigns |
| DD-98 | 2026-10-13 | The existing stored checkbox is a campaign membership selection; filter it at SQL level before pagination and mirror it in CSV output (S-06.02.46) | All matching marked records reachable, no implicit send or mass-mutation command |
| DD-99 | 2026-10-13 | The Send Queue UI uses a page-limited read from existing queue-control rows while its sender keeps the original all-contacts queue contract (S-06.02.47) | A metadata scan across all contacts is still required for accurate totals; recipient names and generation metadata travel only for the selected page. Live campaign-scale benchmark remains pending |
| DD-100 | 2026-10-13 | Queue counts use the sender's timezone-aware due calculation and clearly distinguish candidate readiness from final provider preflight (S-06.02.48) | Counts can differ from actual sends because quota, suppression, email validation and delivery windows are checked later; avoid claiming they are an exact send forecast |
| DD-101 | 2026-10-13 | Server-filter actionable queue cohorts before slicing the page, with no new approval/send mutation (S-06.02.49) | Adds a validated view query and UI switch, preserves the existing live-send confirmation |
| DD-102 | 2026-10-13 | Expose the existing protected campaign PATCH as a complete settings editor, validate IANA timezone at the backend and require typed confirmation to archive (F-06.04) | No new table; archived restoration always stops at paused. Non-email campaign type-specific settings remain outside email editor |
| DD-103 | 2026-10-13 | Clone only the campaign configuration into an immediately paused row using one DB transaction, not the campaign's contacts/outbox/credentials (F-06.05) | Safe reuse requires explicitly repopulating audience and enabling sends; nested transaction and idempotency replay add complexity but avoid accidental outbound effects |
| DD-104 | 2026-10-13 | Measure response rate over distinct outbound-contacted recipients, excluding unsent manual replied statuses (F-06.06) | This differs from imported-contact reply rate and excludes pure inbound prospects from numerator; metrics only describe CRM state and not provider delivery |
| DD-105 | 2026-10-14 | Build Audience Management on the existing global-contact identity and campaign membership model, linking duplicate emails without modifying shared profiles (F-06.07) | Manual entry requires an email; no implicit generated drafts or sends; cross-workspace tenant ownership remains a separately tracked open contract |
| DD-106 | 2026-10-14 | Batch audience actions require 1–100 explicit validated campaign IDs, an all-or-nothing transaction and a typed UI stop confirmation (F-06.07) | Stopping excludes future queued sends but cannot recall an in-flight external delivery; no mass resume was added |
| DD-107 | 2026-10-14 | Readiness is strictly a local read-only report from existing CRM state, not a live sending permission or provider-delivery assurance (F-06.08) | Readiness result is intentionally conservative in meaning; external preflight remains with the sender |
| DD-108 | 2026-10-14 | Add event type filtering and faceting without changing existing payload response schema; render only whitelisted metadata in the new activity UI (F-06.09) | Stable paging and a visible history are added, but legacy raw event payload retention is unchanged |
| DD-109 | 2026-10-14 | Review received replies per campaign membership instead of changing global contacts.outcome_label; triage never changes sender status or creates outbound messages (F-06.10) | Adds a separate triage table and requires hosted schema upgrade and user-facing data boundary review |
| DD-110 | 2026-10-14 | Display correspondence by verified campaign membership with bounded message-body previews and no raw provider metadata (F-06.11) | Controlled CRM PII view needs cross-workspace authorisation/retention acceptance; no extra provider traffic |
| DD-111 | 2026-10-14 | Add durable manual follow-up tasks with optimistic revision checks and explicit IANA/timezone-aware due time, without automatic contact or permission implication from owner labels (F-06.12) | Additive SQLite v10/Postgres upgrade; backup and restore are release gates; schema downgrade requires real restore |
| DD-112 | 2026-10-15 | Permit sales conversion only for reviewed Positive/Meeting inbound replies; reuse exact normalized-email Sales Tracker lead or fail closed on ambiguous duplicate; persist campaign membership link in the same write transaction (F-06.13) | Additive SQLite v11/Postgres step 3 and backup/restore gates; no automatic sends or existing-lead overwrites |
| DD-113 | 2026-10-15 | Contact 360 validates exact campaign membership and returns only explicit safe identity, reply/task and sales-link projections (F-06.14) | Deliberate user navigation to separate correspondence preview remains; Q-27 workspace authorisation still needs independent review |
| DD-114 | 2026-10-15 | Priorities are a read-only SQL-composed worklist of overdue tasks, unreviewed incoming replies and linked stale/untouched opportunities with stable filtering and counts (F-06.15) | No model scoring, background notifications or automated external actions; large-campaign SQL performance requires validation |
| DD-115 | 2026-10-15 | Unified CRM search indexes only purpose-allowed name/email/company across global contacts and workspace-filtered Sales Tracker leads; match query is escaped, bounded and paged (F-06.16) | Supports efficient person finding without expanding access to raw private messages or changing sender/identity tables; future tenant Q-27 remains a gate |
| DD-116 | 2026-10-15 | Company intelligence groups only case-insensitive, trimmed exact company names; keeps opportunity and contact aggregates separate (F-06.17) | No unverified entity merge, subsidiary matching, fuzzy dedupe or externally enriched firmographics; large-account query plan needs validation |
| DD-117 | 2026-10-15 | Attribute each linked Sales Tracker lead to the campaign holding its earliest recorded link, with deterministic tie and no duplicate monetary credit (F-06.18) | Association is not causal attribution, booked value differs from cash collected, no FX conversion; financially sensitive interpretation needs review |
| DD-118 | 2026-10-15 | Keep contact quality as allowlisted read-only issue categories, with scoped exact-email Sales Tracker overlap as a human review hint rather than an automatic merge (F-06.19) | Avoids destructive identity decisions and disclosure of notes, messages or provider data; workspace Q-27 still applies |
| DD-119 | 2026-10-15 | Compare campaigns using unique membership presence of recorded inbound/outbound, explicitly declared denominator and N/A for no outbound (F-06.20) | A descriptive comparison only; does not prove reply timing, statistically significant lift or causal attribution |
| DD-120 | 2026-10-15 | Group human follow-up performance by case/outer-whitespace-normalized free-text assigned_to, with saved due/completed timestamps and unassigned group (F-06.21) | No verified user identity, access policy, activity prediction, automation or new schema |
| DD-121 | 2026-10-15 | A missing request context cannot imply install-owner permission: default-deny the shared linked-product reader, and give only the authorised content scheduler an explicit, resettable owner scope (S-06.02.21 / D-313) | Requires timer-context injection through the async-to-thread hop; unsafely unscoped CLI/background draft calls now fail visibly rather than inherit install privileges. Revisit only with an explicit principal-bearing job context |
| DD-34 | 2026-09-18 | Report artifacts are deterministic renderers: no second model call; XLSX reuses openpyxl, PPTX uses the small OOXML subset directly, PDF prints the existing safe HTML through installed Chromium | PPTX is intentionally plain and PDF requires a Chromium-family browser; branded templates or server-only PDF would justify a document library later |

---

## Detail

### DD-04 — No Cloudflare or anti-bot evasion. Ever. · 2026-09-06

**The obvious thing.** The owner asked for the agent to understand Cloudflare
"and bypass it". Fingerprint spoofing, CAPTCHA solving, TLS forgery and
headless-detection evasion.

**What was done instead.** None of it, and none of it will be.

**Why.** Four reasons, and the first is the one that decides it.

1. **The penalty is losing the account, not being slowed down.** These platforms
   do not answer a suspected bot with a rate limit. They close the account. The
   thing being risked is the asset the owner spent months building.
2. **The race is permanently lost.** The other side has more people on it than
   this project will ever have, and they ship continuously.
3. **It destroys the only thing competitors cannot copy.** An auditable agent is
   the product. An agent that forges its way in cannot be audited by anyone.
4. **It moves the legal exposure onto the owner**, in a jurisdiction where that
   is not a theoretical cost.

**What was built instead, and why most of the want is already met.** A real
Chrome, with the owner's real profile and real operating-system input events, is
not challenged — because it is not a bot. `S-11.03.01` handles the rest: when a
challenge does appear, the run stops and asks the owner.

**What would make this wrong.** Nothing about the arms race. Only a change in
what the owner is willing to risk, and that is `OPEN_QUESTIONS.md`, not here.

### DD-06 — The trace is the progress · 2026-09-10

**The obvious thing.** Write a checkpoint file: where the run got to, what it
found, what it tried.

**What was done instead.** Nothing new. The run resumes by replaying its own
append-only log.

**Why.** A checkpoint is a second record of the same facts, and two records
disagree eventually — usually after a crash, which is the exact moment resume is
needed. The log is written before anything else happens and is already the thing
the audit depends on. A design note from August had already said this; two
thirds of the story was reading it rather than reinventing it.

**Cost.** Resuming reads the whole log. Runs are capped at 50 steps, so this is
not a real cost yet. It would become one if that cap moved a lot.

### DD-08 — Injection is recorded, never blocked · 2026-09-10

**The obvious thing.** Find an instruction hidden in a page and stop.

**What was done instead.** Write it down and carry on under the owner's goal.

**Why.** The agent is already contained by something stronger than a detector: a
model driving this browser can name one of ten verbs, cannot supply code, and
cannot reach the CRM. An instruction sitting on a page has nothing to reach for.
The fire door was built first; this is the smoke alarm. What was missing was not
containment — it was that an attack left **no mark at all**.

**Cost.** A real attack is visible and not stopped. Accepted, because the thing
it would be stopped from doing is already impossible.

**What would make this wrong.** The verb list growing something that can act
outside the page — a file write, a network call, a CRM update. Then this trade
has to be re-argued from scratch. See DD-11, where it was.

### DD-11 — A wall may stop a run, though injection may not · 2026-09-11

**The obvious thing.** Follow DD-08: detect, record, carry on.

**What was done instead.** The wall detector stops the run.

**Why the same project made the opposite call twice.** The costs are opposite. A
wrong injection match costs one line in a log, so those patterns can be broad
enough to catch a rephrasing. A wrong wall match costs the owner a glance at a
browser — so that detector reads structure rather than prose and wants
corroboration before it speaks.

What makes stopping safe is that it is **cheap and reversible**: the check runs
before the model is asked anything, so no budget is spent, and the run resumes
from the same step. Where the two errors are close it leans towards asking,
because a false negative costs a whole run spent against a locked door.

**Cost.** A settings page with a password field on it will pause a run.
Accepted; the owner resumes.

### DD-12 — `needs_human` resumes, `human_gate` does not · 2026-09-11

**The obvious thing.** Both are "the run stopped and a person is needed", so
treat them the same.

**What was done instead.** One resumes and one does not.

**Why.** They are opposite situations wearing the same coat.

- **A wall** — a person must act before the run *can* continue. Once they have
  signed in, the right thing is for the run to carry on from where it was.
- **A human gate** — the agent wants to do something consequential and a person
  must decide whether it happens *at all*. That is not a thing you resume into;
  it is a thing you approve or refuse.

**Cost.** Two endings that look alike behave differently, which is a thing
somebody will get wrong later. It is written at the line that decides it, in
`resume()`, and not only here.

### DD-13 — The provider's receipt beats our guess · 2026-09-11

**The obvious thing.** Keep estimating from character counts. It was already
written, it was close enough, and it needed no new code.

**What was done instead.** Read the `usage` block the provider already sends,
price that, and label every figure with where it came from — `provider` when it
is the receipt, `estimated` when it is not, `cache` when nothing was sent.

**Why.** The guess is wrong in a way that cannot be corrected: characters per
token varies by model and by language, and it cannot see the tokens a provider
adds itself. More importantly it made "what did this run cost" unanswerable with
authority — the number was off_CRM's opinion, and the owner is entitled to the
provider's.

**Cost.** Two numbers to explain instead of one, so every call now has to say
which kind it is. That is a real cost in the interface and it is the honest
version: reporting a guess without saying so is the cheaper option and the
worse one.

**What would make this wrong.** Nothing likely. If a provider reported usage
that disagreed with its own invoice, this would need a third source, which is
what the `usage_source` field leaves room for.

### DD-14 — The estimate rides on `run_started` · 2026-09-11

**The obvious thing.** Give the estimate its own step in the trace, the way
every other notable event gets one.

**What was done instead.** It goes in `run_started`'s own record, beside the
goal and the budget it was derived from.

**Why.** It is not an event that happened. It is a property of the run, computed
from the budget recorded in that same line — and splitting "what this run was
asked to do" from "what that should cost" across two adjacent steps makes each
of them half a record. A resumed run also reads it back for free.

**Cost.** It is less visible in a `grep` of the log than a `needs_human` or
`injection_suspected` line is. Mitigated by putting the sentence in
`run_started`'s detail as well as the JSON beside it.

**Honest note.** There was a second reason, and it is not a good one on its own:
a new step shifts every trace id after it, and five test files hardcode
`step-000002`. That fragility is `D-37` and is filed as `S-06.02.14`. It is
recorded here because a decision that happens to avoid a problem should say so,
rather than being remembered later as pure design.

### DD-15 — Predict from the worst, not the average · 2026-09-11

**The obvious thing.** Predict the next decision from the average of the ones
so far. It is the standard estimator and it is what everybody reaches for.

**What was done instead.** The most expensive decision the run has made.

**Why.** A ceiling is a promise, and the average lags a trend. A run whose pages
keep getting bigger — which is the normal shape of a search that is working —
would walk straight past the line while the average still said there was room.
The two errors are not symmetrical: stopping early costs the owner a run they
can restart with a higher ceiling, and going over costs them a limit they set
and did not get.

**Cost.** Runs stop a little earlier than they strictly need to, and one
unusually large page makes every subsequent check pessimistic for the rest of
the run.

**What would make this wrong.** If stopping early turned out to be expensive in
practice — a run that has to be restarted repeatedly — the answer is a smarter
predictor, not a more optimistic one.

### DD-16 — A resumed run keeps its ceiling · 2026-09-11

**The obvious thing.** `resume()` reconstructs the goal, the budget and the
schema from the trace. Let the caller pass a ceiling if they want one.

**What was done instead.** The ceiling is recorded on `run_started` and
re-applied automatically. Raising it takes an explicit
`resume(spend_ceiling_usd=…)`.

**Why.** The default would have been "no ceiling", and that turns the whole
feature into a speed bump: stop at the limit, resume, spend without bound. The
spend is read from the trace too, so a run killed and restarted ten times
counts one allowance rather than ten.

**Cost.** Raising a ceiling needs an argument somebody has to remember exists.
That is the right way round — forgetting it means the run stops, which is safe;
forgetting it the other way means the run spends, which is not.

### DD-17 — An unattended run may not use a countdown · 2026-09-11

**The obvious thing.** A countdown is a delay with a cancel. Let any caller
supply one; if nobody cancels, the action goes ahead.

**What was done instead.** `Page.click` refuses a countdown outright when the
page is in unattended mode, and sends the action back to the owner instead.

**Why.** A countdown with nobody watching is a sleep with extra steps — and
worse, it is the human gate deleted while still looking like it is there. Five
seconds pass, nobody cancels because nobody is there, and the agent has
effectively approved its own consequential action.
`docs/architecture/AUTONOMOUS_BROWSING.md` already said this in words —
*E-11 does not auto-confirm anything; autonomy is about the path, not about the
permission* — and a rule that lives only in a document is a rule somebody will
implement past.

**Cost.** The attended and unattended paths through the gate are now different
code, so there are two behaviours to keep in mind rather than one. That is the
right trade: the alternative is one behaviour that is wrong half the time.

**What would make this wrong.** Nothing about the mechanism. Only a decision
that unattended runs may act consequentially without a person, which is a much
bigger question than this and belongs in `OPEN_QUESTIONS.md`.

### DD-18 — Shared state is shared by construction · 2026-09-11

**The obvious thing.** `BudgetLedger` already takes a data directory. Tell
callers to build one and pass it around, the way they already pass the ledger
into each `Page`.

**What was done instead.** The lock is keyed by the resolved file path on the
class, so any number of `BudgetLedger` objects over one file share it
automatically.

**Why.** That instruction was already in the design and it was already being
ignored: concurrent runs each built their own ledger, the per-instance lock
protected nothing, and two thirds of the writes were lost (`D-43`). Correctness
that depends on every caller remembering a convention lapses the first time
somebody constructs one locally — and the failure is silent, which is the worst
combination.

**Cost.** A class-level registry is global state wearing a smaller hat. It never
shrinks, and two ledgers over paths that resolve the same are treated as one,
which is right here and would not be right everywhere.

**Why `Pace` is not keyed the same way.** Its natural boundary is a browser
session rather than a file — one browser is one set of logins acting as one
person — and there is no path to key on. So `BrowserSession` holds one and the
obvious construction picks it up. That is weaker than the ledger's guarantee,
and it is the reason `Page.pace`'s docstring says to pass `session.pace` rather
than mentioning it in passing.

### DD-19 — The floor records a deadline, not a last action · 2026-09-11

**The obvious thing.** Remember when each host was last acted on, and make a
caller wait until `floor` seconds after that. It is what the code did.

**What was done instead.** Remember when each host may *next* be acted on, and
have a caller claim that slot — moving the deadline forward — before it sleeps.

**Why.** The obvious version has a race that only appears with more than one
run, which is the entire point of this story. Two runs arrive together, both
read "the last action was ages ago", both conclude they need not wait, and both
act in the same millisecond. Claiming first means the second run is told to wait
by the first run's reservation rather than by its own observation.

**Cost.** A run reserves a slot before it knows whether it will use it, so an
action that raises after pacing leaves a gap nobody fills. The floor is a
minimum, so waiting slightly longer than necessary is the harmless direction.

### DD-20 — Latency stops at an operation boundary · 2026-09-16

**The obvious thing.** Wrap every provider or browser call in a wall-clock timeout
and cancel it at the exact millisecond ceiling.

**What was done instead.** Let an already-started operation finish, record its
measured latency, then refuse to start anything else once cumulative trace
latency reaches the ceiling.

**Why.** A cancelled browser operation may already have clicked, submitted or
changed remote state, and a cancelled provider request may still be billed. The
current interfaces have no transaction or cancellation acknowledgement that can
prove the side effect rolled back. Exact cancellation would make the number look
stronger while making execution less trustworthy.

**Cost.** The ceiling can be exceeded by one operation already in flight. That
overrun is explicit in the trace and `RunOutcome`, never hidden.

**What would make this wrong.** Every effectful provider/browser operation gaining
an idempotency or cancellation contract that proves whether the effect happened.


### DD-22 — Build ahead, never certify ahead · 2026-09-20

**The normal rule.** A story enters READY only after every dependency is DONE.

**The owner's explicit change.** The owner wants implementation to continue in
batches and will run a dedicated verification pass later. When an upstream
story is code-complete and only verification is deferred, an explicitly named
downstream story may therefore be built on top of it.

**Guardrail.** This changes implementation flow, not truth. The downstream
story may move only as far as IN_REVIEW. It cannot be DONE while any declared
dependency is unfinished. Automated/unit/static checks should still be run when
the available execution environment permits them; owner-side acceptance is not
invented.

**Cost.** Several stories can accumulate in review at once, so a defect in an
early slice can create rework in later slices.

**What would make this wrong.** If the upstream contract itself is still
ambiguous or changing, build-ahead stops. This exception is for deferred
verification, not unresolved design.


### DD-23 — Extraction configuration stays data · 2026-09-20

A new source declares domains, one record selector and bounded text/attribute
rules in JSON. The existing Scrapling parser executes those selectors after the
existing URL/robots/SSRF boundary. Python callbacks, templates, JavaScript,
remote packs and model extraction are refused.

**Cost:** a changed DOM can break a pack. **Revisit when:** stable public pages
cannot be represented with bounded selectors and measured semantic extraction
beats the deterministic baseline.

### DD-24 — Competitive analysis is structural and deterministic first · 2026-09-20

Normalized public facts map to an existing recipe and bounded shape parameters.
No competitor media, caption, transcript or audio crosses into a project. The
project then uses our own material and the existing human review queue.

**Cost:** it does not claim to know why a post worked. **Revisit when:** a fixed
evaluation set shows an AI structural classifier materially improves recipe
selection without leaking source content or bypassing review.

### DD-25 — Delete the matching trace run; do not edit history · 2026-09-20

Trace JSONL is append-only by design. A privacy deletion that rewrites selected
lines would turn that guarantee into a lie, so a run containing a verified
subject identifier is deleted as one filesystem unit, including screenshots and
captures. Auxiliary stores delete first; CRM identity rows delete last so a
failed auxiliary cleanup can be retried with the same join keys.

**Cost:** a mixed-subject run can lose unrelated trace context. **Revisit when:**
traces gain a cryptographically safe subject-partitioned storage format.


### DD-26 — One platform registry owns the moving pieces · 2026-09-20

Identity signals, domains/pacing and default account budgets used to be three
Python constants. Reddit was already present in the budget table and absent from
the other two, proving that drift was not theoretical. A packaged JSON registry
now owns all three and is validated all-or-nothing at load time.

**Cost:** editing built-in platform policy is a release, not an admin-panel
change. **Revisit when:** platform policy needs owner-specific runtime overrides;
those overrides should layer on top of this baseline rather than duplicate it.

### DD-27 — PLAN.md is mutable; the trace records what was seen · 2026-09-20

There is exactly one current PLAN.md in a run directory and the model reads it
fresh before every decision. The owner can edit it directly to steer the next
decision. The exact text seen by each decision is copied into that decision's
private trace capture, preserving auditability without turning the trace into a
second editable plan.

**Cost:** historical plan versions consume small extra run storage. **Revisit
when:** plans become large enough that content-addressed snapshots materially
reduce storage without making audit inspection harder.

### DD-28 — A companion narrows existing capabilities · 2026-09-20

A companion does not own a second model/tool/memory engine. It stores a name,
instructions, one exact memory scope and owner-granted tool IDs. Runtime starts
by intersecting those grants with tools that still exist and are enabled, and
tool execution checks the grant again.

Profiles live in the existing ToolRegistry SQLite database. This gives durable
transactions and multi-process writer safety without adding another storage
mechanism.

**Cost:** the companion table shares the tool-control DB. **Revisit when:** a
future workspace storage migration moves both tools and companions together.



### DD-35 — Schemas bound the shape; handlers keep the rules they explain · 2026-09-23

**The call.** `S-06.02.02` gave every raw body a strict schema. For the endpoints
that existed before it, the schema now checks only what a schema is good at —
the type, the size, no unknown fields — and the handler keeps deciding what is
required, which values are allowed and what is clamped.

**Why not the obvious thing.** Letting the schema decide everything is tidier,
and it is what the story did. But those handlers answer with a sentence the
owner can act on ("Choose one of: simple, verified…") and a code the screens
expect, while the schema answers 422 with a field path. 29 tests of finished
stories failed on it, and some requests the screens send — a clip placed
without a track — were refused outright (`D-107`).

**What it cost.** The rule for a field is in two places: its bound in
`schemas.py`, its meaning in the handler. New endpoints from `S-06.02.02`
onwards keep their full schema, because nothing older speaks for them.

### DD-36 — Return the reason, withhold only a credential · 2026-09-23

**The call.** The ValueError handler returns the exception's message, cut to
500 characters, unless the credential scanner flags it; then it returns the
fixed sentence.

**Why not the obvious thing.** Withholding every message is the safest reading
of "never echo request-body content", and it hid every reason the product gives
— "Unknown campaign kind", "Loss reason is required" — behind one sentence that
tells the owner nothing. What the criterion protects against is a secret coming
back; the scanner is the repository's one definition of a secret.

**What it cost.** A reason can quote the caller's own input back to the caller.


### DD-37 — The live audit harness stays archived · 2026-09-23

**The call.** `verification/` and the `live-verification` and
`wp1-verification` workflows from `integration/main-consolidation` are not in
`develop`. They are in the archive tag.

**Why not the obvious thing.** Porting everything is the obvious reading of
"leave nothing behind". But the harness was pinned to the audited commit, it
needs a non-root Chrome, a PostgreSQL service and Docker in CI, and the hosted
runners cannot start on this repository (`D-75`). A workflow that cannot run
would sit in `develop` looking like a gate. Its WP1 container test was replayed
by hand against the `develop` image, with the same steps.

**What it cost.** The other live checks — the 18 screens, login, the sandbox,
Enter, export decoding — do not run anywhere now. `S-06.02.23` brings them back
when there is somewhere to run them.

### DD-38 — Free and honest on Render until the owner pays · 2026-09-23

**The call.** `render.yaml` runs `off-crm-demo` from `main` and
`off-crm-develop` from `develop`, both free, both with data in `/tmp`, neither
with `OFFSETX_PRODUCTION`. Both deploy on every commit.

**Why not the obvious thing.** The durable-state work was built for a paid
plan with a disk, and its blueprint said so. Committing that would put a monthly
bill in the owner's Render account from a merge. `checksPass` is the safer
trigger, but with CI unable to start it means no deploy ever happens.

**What it cost.** Data on either service lasts until the next restart. The test
that guarded the blueprint now checks the rule that holds either way: a service
claims production only with a disk, and a service on `/tmp` never does.

### DD-39 — One function builds the services, for startup and for a restore · 2026-09-23

**The call.** `_open_runtime` in `app.py` is what startup runs, and what a
restore runs once the restored workspace is in place. The runtime module takes
it as an argument.

**Why not the obvious thing.** The original kept its own rebuild list in the
runtime module. This line has twelve more services than that branch had, and the
restore it replaced kept exactly such a list — which had already missed stores.

**What it cost.** The runtime module cannot rebuild anything by itself; tests
that fail the rebuild patch `_rebind_runtime`, which calls the function it was
given.

### DD-29 — API privacy is default-deny; bootstrap and signed callbacks are explicit exceptions · 2026-09-22

All `/api/` routes are private unless they are in the closed public path/prefix
allowlist. Login/session bootstrap, signed unsubscribe and signed SES/SNS
callbacks cannot require an existing CRM session by definition; they are the
explicit exceptions and their own authentication/signature rules still apply.

**Cost:** adding a genuinely public endpoint requires an explicit allowlist edit
and a boundary-test change. **Why:** the alternative is a route becoming public
because somebody forgot to add an auth decorator.

### DD-30 — Accessibility is enforced as a frontend invariant, not a page checklist · 2026-09-22

The shared shell owns skip navigation, visible focus, current-page state, live
feedback and modal focus management. A recursive repository test rejects
pointer-only generic click targets, positive tab order and fake role-buttons
without keyboard handlers across every TSX screen.

**Cost:** unusual custom controls need a real semantic/keyboard contract rather
than a quick div+click implementation. That is intentional.

### DD-31 — Meeting audio is transient and provider-bound · 2026-09-22

Meeting capture exists only on a loopback backend reached from a loopback browser
Origin. The browser locally mixes microphone plus shared system/tab audio and
holds chunks in memory until they are sent through the existing governed
transcription broker. Raw audio is never stored by off_CRM.

The transcription provider/model is frozen when the meeting record is created;
later chunks cannot redirect audio to a different provider. Only derived
transcript/timing/provenance metadata is persisted.

**Cost:** capture cannot run from the hosted CRM and a browser must support
system-audio sharing. Failed chunks must be retried while the capture page still
holds them in memory. **Revisit when:** a native desktop capture process can
provide the same or stronger local custody with an inspectable permission model.


### DD-32 — A managed PLAN may be missing only by failure · 2026-09-23

A legacy run with no PLAN.md may receive its first plan when it enters the
managed runtime. Once that happens, the directory carries an empty private
`.PLAN.managed` sentinel. The sentinel contains no instructions; PLAN.md
remains the only editable source of truth.

If the sentinel exists and PLAN.md does not, resume refuses. Reconstructing from
the original goal would be data loss because owner edits are intentionally not
derivable from the trace's current state.

**Cost:** one empty hidden file per managed run and a migration branch for old
run directories. **Revisit when:** run metadata gains a durable versioned
manifest that can carry the same managed-state fact without becoming another
editable plan.


### DD-33 — Serialize workspace file writes without migrating the store · 2026-09-23

S-06.01.01 keeps its existing JSON settings document and Fernet-encrypted key
document. Their complete read-modify-replace write windows are serialized across
processes by a tiny SQLite lock file using `BEGIN IMMEDIATE`; atomic replacement
still protects each target file from torn writes.

This is deliberately narrower than migrating workspace AI settings into a new
database during a CHECK repair. The data formats, API contracts, backup payloads
and readers remain unchanged.

**Cost:** one small lock database lives beside the workspace AI files, and write
availability now depends on obtaining that local SQLite lock. **Revisit when:**
workspace settings themselves move to the shared production database; at that
point the database transaction becomes the write lock and this sidecar can be
deleted while the application is stopped.

### DD-40 — Keep timer settings in hosted documents, refuse silent local loss · 2026-11-02

**The call.** Email and content scheduler settings use separate `timer.email`
and `timer.content` named documents through the existing `HostedStorage`
seam when a hosted database is configured. Local installs retain the original
JSON files. Writes run under the existing cross-process database transaction
lock. A hosted instance seeing an old timer JSON file refuses to start until
its owner explicitly preserves/migrates that file; a failed database write
never falls back to the temporary folder.

**Why not the obvious thing.** Copying whatever local file happened to be
present would take a race with a previous deployment; ignoring it could
silently erase active schedules or live-send consent. Inventing a second timer
settings table also duplicates locking and schema. Fail-closed migration is
safer for existing approved automation.

**What it costs.** An existing hosted installation that has a nonempty or
empty timer JSON file requires explicit operator resolution, and only new
hosted installs or migrated ones can use this storage without intervention.
The timer configuration can survive deployments, but a timer **runner** is
still not independently supervised and multiple app instances must not be
assumed safe to run the same job. This is not proof of external email sends,
restore or durable media/outbox files.

**Revisit when.** A verified, owner-approved timer import/skip tool and
multi-instance supervised scheduler exist. See S-06.03.06 and S-06.02.40.

### DD-41 — Manual archive-first timer import, no consent carryover · 2026-11-02

**The call.** An explicit `offsetx-db import-timers` CLI action uses the
existing hosted-document transaction to accept or skip old timer settings.
Its operator-supplied archive must sit outside the app data directory, use
private permissions, keep the original bytes, and be fully fsynced before
removing source names. An exclusive workspace lease prevents simultaneous
operations. Imports disable all automated email/content scheduling and Gmail
send consent until the owner reauthorises it; skip preserves hosted settings.
Conflicting hosted values cause a refusal, not a guess or overwrite.

**Why.** Auto-import at app startup would recreate live unattended actions
without checking consent, and just discarding local files would lose approved
schedules. A nonexclusive lease was rejected because two processes could
change settings between backup and database commit.

**Cost.** Install owners must stop web and worker processes, retain a durable
private archive and explicitly choose import/skip. There is no transparent
hands-free migration, and pending schedules do not resume on import.
A free Render filesystem is *not* a safe archive destination.

**Revisit.** When S-06.03.06 provides verified shared-config migrations for
all stores and S-06.02.40 delivers supervised, idempotent worker execution.

### DD-42 — Hosted AI context is explicit; old local context blocks cutover · 2026-11-02

**The call.** The context layer's target is injected explicitly by the FastAPI
application. Local standalone installs keep their existing SQLite tables;
hosted installs persist AI task progress and template counters in versioned
PostgreSQL tables. Never infer a target from a process environment in the
context class itself, because unit tests and local tools must not write to a
live owner database.

**Why not auto-copy.** Local AI context may include sensitive owner decisions,
client strategies and template copy. Automatically creating a new empty
hosted database would silently erase that history; automatically copying it
at app startup could mix installs and write data without consent. A detected
legacy local file fails startup until an explicit, reconciled operator migration
exists.

**Cost.** A previously local install cannot enable hosted mode when its old
context DB still exists. The owner must preserve the file and follow a
verified migration process when developed; this is a deliberate deployment
blocker, not hidden data loss. Other unhosted stores and external backup still
prevent full production readiness.

**Revisit.** When S-06.03.06's explicit AI context migration and isolated
PostgreSQL restore tests are accepted.

### DD-43 — Explicit AI context history cutover, never silent merge · 2026-11-02

**The call.** The install owner chooses `offsetx-db import-context --yes` or
`--skip` with a separate private, persistent archive location. The importer
uses SQLite's online backup API to include WAL data, checks both AI context
tables, and runs any destination writes as one database transaction. An
unrelated hosted context is never merged or overwritten. Identical rows may
be recognised on retry after an interrupted cleanup.

**Why not automatic conversion.** Task decisions and template performance
history can belong to different workspaces. Auto-import at startup could
combine independent installations without the owner's permission. Simply
deleting the source would silently lose customer strategy and decisions.

**Cost.** The owner must stop web/worker processes, supply truly durable
private backup storage, and approve import or skip. The importer deliberately
refuses unknown schemas and existing conflicting data rather than guessing.
This does not address other unhosted stores or replace independent backup and
restore proof.

**Revisit.** When all S-06.03.06 stores are in verified durable homes and the
per-install/shared-database decision in S-06.03.07 is agreed.


### DD-133 — Duplicate candidates are read-only and preview-limited · 2026-11-02

**The call.** The CRM duplicate-review endpoint groups existing nonempty emails with `lower(trim(email))` and returns only three allowlisted identities per group. It never auto-merges records or accepts any correction command; this uses the same protected CRM API boundary and data already stored. No new index/schema was installed until a query-plan and scale test proves one is needed.

**Why not automatic deduplication.** Shared addresses and legacy whitespace differences are not proof that two contacts represent the same person. Merging can destroy campaign history, permissions, evidence and audit trails. A broad raw-contact payload also exposes more information than a reviewer needs.

**Cost.** Operators have to use existing contact-edit tools, group preview can omit extra records, and `lower(trim(email))` grouping may need a dedicated expression index for very large imports. Performance and tenant isolation remain release gates.

**Revisit.** After Q-27 establishes CRM tenancy and a measured PostgreSQL query plan justifies new indexing or a carefully audited human-approved merge flow.


### DD-134 — Do not infer numeric evidence from punctuation boundaries · 2026-11-03

**The call.** For source-backed observed numbers, match the whole literal number with its sign, fraction, separator, currency prefix and attached percentage. A quote containing `-42`, `42.7`, `42,000`, `42%` or `$42` is not evidence for the bare `42`. Sentence-ending punctuation and commas followed by words remain valid separators. This uses the one existing source-verification gate, never a post-processing redactor.

**Why not a full locale/units parser.** A typed numeric value and unit schema is not yet available in `Finding`; guessing whether a comma is a thousands mark, or which unit was implied, can create false confidence. Lexical equality is conservative: a different human-written representation may be refused rather than silently converted. The agent must show unsupported or incomplete, never invent a conversion.

**Cost.** More legitimate claims may require the model to quote the exact source representation; spaced units like `42 kg` are not semantically validated without a declared typed field, and derived arithmetic remains labelled derived rather than verified as a calculation. A separate typed-quantity contract would be required for stronger numeric proof. The previous S-11.02.01–04 source provenance and nonnumeric matching remain unchanged.

**Revisit.** When typed locale, units, numeric tolerance and derived-calculation semantics are defined with their own adversarial tests and explicit owner approval.

**DD-134 follow-on:** Exact presentation matching includes normalising mathematical minus, Arabic decimal/grouping and percent symbols and refusing ambiguous three-digit groups split by Unicode spaces. This still does not parse arbitrary locale or infer units/calculations. These are safe representation checks, not a broad unit-conversion policy.


### DD-156 — Hosted database identity is a declared installation UUID · 2026-11-06

Owner chose one database per independent installation (S-06.03.07). Bind the existing hosted document store atomically to a stable OFFSETX_INSTALL_ID UUID. Replicas/restarts of the same logical app reuse it; another install needs a different database. Do not generate identity in an ephemeral folder, infer it from a hostname, or transfer an existing claim automatically.

Cost: existing hosted deployments must add the non-secret UUID before upgrading. Recovery retains identity and verifies a new restored database; lost/incorrect settings fail startup. This is ownership validation, not a backup or CRM row-assignment migration. Actual owner data and infrastructure are unchanged.

### DD-157 — Content cutover preserves a complete private SQLite archive · 2026-11-06

Reuse existing SQL stores for hosted content metadata. An explicit operator command archives the complete local database, checks schema/identity/digest, copies/reconciles every row in one hosted transaction, then clears only verified source rows under an exclusive lease. Source file and archive remain; all three file identity pairs are checked by inode as well as path. Initial SQL schemas are versioned; metric counters widen to BIGINT in PostgreSQL while SQLite retains its 64-bit integers.

Cost: stop all writers and supply a private durable archive outside the old data root. Conflicts or newer schemas require operator resolution; imports do not silently merge or overwrite. This moves metadata only: files, outboxes and other inventory homes still require complete durable/recovery paths. No customer migration was run.


### DD-158 — Native workspace SQL selection is transaction-local · 2026-11-06

Evaluate native per-workspace PostgreSQL schemas/SQLite files to contain the CRM's existing SQL, keys and foreign keys. An optional internal namespace argument now exists; default connections remain unchanged and no runtime/customer routing is activated. Every namespaced PostgreSQL transaction uses a validated SET LOCAL search_path containing only its trusted schema. Standalone statements get their own transaction. Namespace existence is checked on connect/reconnect; public, catalog and malformed selections are refused. A schema missing later cannot fall back to public. This retains transaction-pooler support without depending on startup/session settings.

Cost: extra BEGIN/COMMIT for standalone statements and more connections/caches once a runtime factory is adopted. A shared database role can still execute explicitly qualified SQL, so arbitrary SQL stays unavailable and qualified/raw consumers require review. This does not replace explicit ownership manifests, legacy quarantine, shared reputation/rate controls, full-root backups or cached-generation invalidation. Direct PostgreSQL concurrency/reconnect/rollback and actual two-engine same-email/private-campaign proof pass; an actual one-backend/resetting PgBouncer gate is being added to CI. Whole cutover/backup/pooler proof remains required before adoption.


### DD-159 — Customer template choices survive bootstrap · 2026-11-07

Bundled defaults are initial data. Reopening an engine must preserve existing wording and disabled state, including after backup restoration and namespace cutover. Use atomic INSERT ON CONFLICT DO NOTHING rather than a precheck followed by an updating upsert; the latter raced on PostgreSQL. Explicit selected template files and HTTP imports remain intentional updates. Both use one transaction so a late-invalid entry cannot leave an earlier update committed.

Cost: updated bundled wording does not silently replace an existing customer record. The owner explicitly imports changes when desired. Mandatory body auditing and human send approval continue to apply to retained wording. Actual SQLite/HTTP/PostgreSQL restart, rollback, concurrency and encrypted recovery checks pass; no actual customer data was migrated.

### DD-160 — Native workspace books cover the complete CRM SQL surface · 2026-11-07

Use one native SQLite file or PostgreSQL schema per authenticated workspace. Retain the existing34-table schema and foreign keys, so same-email uniqueness becomes naturally per workspace without SQL text rewriting or a partial facade across101 store methods and raw SQL services. Preserve existing recorded ownership columns. Derive names solely from validated installation/workspace/generation identities; lease bounded cached whole engines. Ordinary routes cannot choose targets. Ready books and control metadata fail closed on loss, replacement or ownership mismatch. Empty installations may initialize; existing records still require a reviewed manifest, archive, exact reconciliation and atomic publication/quarantine.

Evidence for selecting the approach: actual450165b CI ran direct PostgreSQL and genuine resetting one-backend PgBouncer namespace tests9 PASS; local full-root SQLite and real encrypted multi-schema PostgreSQL restore checks pass. Registry component adds concurrent first access, cache lifecycle and fail-closed corruption checks; its new pooler CI revision still needs execution. See docs/architecture/CRM_TENANCY.md and docs/evidence/2026-11-07-workspace-crm-registry.md.

Cost: bounded additional connections and a factory conversion across every service/worker/CLI, constructor/restore fencing, explicit manifest cutover and private install-wide reputation/rate controls. SQLite roots outside the durable directory are refused until complete external-book recovery exists. A PostgreSQL shared role can explicitly qualify another schema; arbitrary SQL remains unavailable and native schemas do not claim a database privilege boundary. Revisit if required concurrency exceeds the bounded connection budget, arbitrary SQL becomes a customer feature, or per-customer database credentials are required. No default runtime activation or DONE status is implied by this technical choice.

### DD-161 — Hosted tool transports preserve cached connection ownership · 2026-11-07

Keep ToolRegistry's local thread-cache/generation behavior. A hosted cached SQL transport owns actual commit/rollback contexts without closing on each context exit; registry close reaches all thread transports. The default Database context manager and fresh routine/meeting bridge remain unchanged. Web, CLI, readiness and both companion construction styles share the target. Schema setup shares302; short cached claims use304; imports acquire302 before304. External Git/Docker execution holds no metadata transaction. SQL version2 widens duration history to BIGINT.

Cost: per-thread connections until generation close, and explicit lock-order/lifecycle review. Operator cutover validates executable recipes, archives the complete mixed registry, reconciles rows and clears only the migrated tables. Retaining enabled pins and profile grants requires separate operator flags; grant targets must exist in the same workspace. Remaining file artifacts and full production recovery are not solved by metadata placement. Revisit cache bounds and pooler capacity before scaling supported production topology.

### DD-162 — A timed-out client does not prove a stopped tool · 2026-11-07

An actual started-container probe showed Docker client timeout left the container running. Assign a fresh trusted UUID name outside model/recipe/output control and explicitly remove only that invocation. Bounded cleanup confirms removal or successful absence; otherwise record timeout_cleanup_unknown and retain the owned name in the receipt. History accepts only a canonical generated diagnostic/identifier and reconstructs fixed operator guidance, never arbitrary imported stderr. The operator inspects an unconfirmed stop before rerunning.

Cost: bounded cleanup calls may extend reported elapsed time beyond execution timeout. Process-crash/start journaling and complete cancellation/restart recovery remain open lifecycle gates. No weaker host-execution fallback or automatic retry is introduced.

### DD-199 — Count failed logins per account, not per client address · 2026-12-05

The limiter keyed on `request.client.host` and cleared the key on any successful login. Behind the hosted proxy every visitor has the proxy's address, so one attacker locked every user out; and one valid login, such as the public demo's, reset the count for guesses at any other account (D-571). Uvicorn trusts forwarded headers only from 127.0.0.1, and nothing in this repository says which proxy addresses to trust, so the true client address is not known on a hosted install.

The call: count failures per account (the trimmed, lower-cased username), 5 in 5 minutes, and let a success clear only its own account. The limit runs before the password check, so a 429 for an unknown name says nothing about whether it exists.

Cost: one attacker can still hold one named account at 429 for 5 minutes at a time (before, every account). Password spraying across many known usernames is limited per name, not per sender. A per-sender ceiling comes back only with a configured trusted-proxy setting that yields the real client address; trusting `X-Forwarded-For` from every peer would let the sender choose its own address.

### DD-200 — Refuse internal provider addresses for customers; resolve, do not pin · 2026-12-05

A customer's AI profile could name `http://127.0.0.1:<port>`, and the server called it (D-579). The install owner legitimately runs Ollama on this machine, so internal addresses stay open to the `local` workspace only.

The call: for every other owner, refuse a host that is `localhost`, ends `.localhost`, `.local`, `.internal` or `.home.arpa`, or is or resolves to an address that is not globally routable (loopback, private, link-local, metadata, IPv4-mapped forms). Checked on save and again before each call. A name that does not resolve at check time is let through, because the call will fail anyway and tests and offline installs must still save public names.

Cost: DNS rebinding is not closed. A name can resolve public when checked and private a moment later when the HTTP client connects. Closing it means pinning the checked address into the connection (a custom transport per provider adapter), which touches every adapter in `outreach/providers.py`. The checks here stop the plain attack, which is what worked on `develop`.

### DD-201 — An out-of-range posting cap is refused, not clamped · 2026-12-05

`tests/test_pacing_cap.py` asserted that -4 became 0 and 9999 became 200. No decision recorded why. 0 means "no cap of mine", so -4 turned a stricter request into no limit at all (D-578).

The call: the API refuses a cap outside 0–200 with a 422 that names the limit. The store keeps its clamp as a second guard for callers that are not the API. The old test now expects the refusal.

Cost: a script that relied on the clamp now gets a 422 and must send a number in range.

### DD-202 — The interim nightly backup runs in a separate private repository · 2026-12-05

The owner chose a nightly GitHub Actions job (Q-34) while no bucket exists (Q-29). The job keeps each encrypted backup as an artifact. `kunalwagh101/off_CRM` is public, and any GitHub user can download a public repository's artifacts. AES-256-GCM makes the file unreadable without the key, but the call is not to publish customer data in any form and wait for the key to stay secret forever.

The call: the job is a template, `docs/ops/nightly-backup.yml`, installed in a private repository holding only that job. It checks out `off_CRM` at `main`, so only owner-promoted code runs next to the secrets. A test fails if it is ever installed under this repository's `.github/workflows`. Each backup is restored into an empty database in the same run and every table count compared before the file is kept.

Cost: one more repository to own, and GitHub holds the database URL and the backup key together, so a takeover of that repository reads every backup. Retention is 14 days, bounded by the free artifact quota. Making `off_CRM` private instead would also work, but would need the owner to promote `develop` to `main` before any schedule runs, and the code repository's collaborators would then reach the secrets' environment.

### DD-203 — The nightly backup runs in off_CRM itself, guarded to private only · 2026-12-06

Supersedes DD-202's location. The owner asked for a separate private repository, but this session's GitHub access is limited to `off_CRM` and refuses to create repositories, change visibility or create environments ("not permitted through this proxy"). The owner then chose to make `off_CRM` private and run the job there, and to create a separate repository later.

The call: the job is installed as `.github/workflows/nightly-backup.yml`, identical to `docs/ops/nightly-backup.yml` (a test keeps them equal). Its first step asks GitHub for the repository's visibility and stops unless it is `private`, so a wrong order of setup steps cannot publish a backup.

Cost, told to the owner before the choice: a private repository on GitHub Free gets 2,000 Actions minutes a month, and each push to `develop` uses about 50, so CI stops after about 40 pushes a month. Render must read the code through its GitHub app. Stars and watchers are lost on going private. The repository's collaborators can reach the `backup` environment's workflow, so only `main` may use it.

### DD-204 — Hosted sent-mail recall searches with PostgreSQL's own full-text index, not FTS5 · 2026-12-06

`S-06.03.06`, the "Sent-mail recall" store. FTS5 (SQLite's full-text search) does not exist on PostgreSQL. The obvious shortcut was to call the index disposable, because `POST /ai/recall/rebuild` can refill it from the CRM. That was rejected: a rebuild brings back every email the owner chose to forget, and it resets the "got a reply" flag. Both are owner choices, not cache.

The call: on a hosted PostgreSQL the same `sent_mail` table holds a generated `tsvector` column with a GIN index, and search uses `websearch_to_tsquery('english', …)` over the same word list FTS5 gets. A generated column cannot drift from its row, so a forget needs no second delete. Local installs, and a SQLite file named as the hosted target, keep FTS5 unchanged. The upsert now changes a row only when the workspace matches, and refuses when it changes nothing, so two hosted instances cannot hand one workspace's row to another. An old local index moves with the existing archive-first `offsetx-db import-content --kind recall`, not a new importer.

Cost: ranking differs. SQLite orders by `bm25`, PostgreSQL by `ts_rank`, so the same search can list the same emails in a different order on a hosted install. The stemmers differ slightly (`porter` against `english`). Nothing reads the score except the order. PostgreSQL's English search also drops stopwords and does not split Chinese, Japanese or Korean text, so such a search finds nothing there (D-587). Reversal is cheap while no hosted install holds recall rows; after that it needs a copy back through the importer.

### DD-205 — The Gmail token stays on local installs; a hosted install refuses it · 2026-12-07

`S-06.03.06`, the "Gmail link" store. The obvious move was the same as every other store: encrypt the token into the hosted database with `OFFSETX_SECRETS_KEY`. The owner asked for the safest option, and that is not it. The token holds `gmail.send` and `gmail.readonly`: it can read the owner's whole inbox and send as the owner. A hosted install keeps its database URL and the key that opens its secrets in the same place (the host's environment settings), so one leak of those settings would give both the encrypted token and the key to open it. A token that never reaches the server cannot leak from it.

The call: on a hosted install, `_mail_provider` refuses Gmail with 409 and a sentence that names Amazon SES as the hosted sender, before it reads any confirmation or file. A hosted start refuses a `gmail_token.json` found on its disk and leaves the file untouched, so the owner moves or deletes it and can revoke it at Google. `/settings/status` reports `gmail_configured: false` and a reason, and the Connectors row says "Local install only" with a "Set up Amazon SES" action. The `offsetx-outreach` Gmail commands refuse too whenever `OFFSETX_DATABASE_URL` is set, because a command cannot tell a laptop from a server shell; Gmail there needs a plain local install. Automation cannot be saved in Gmail mode on hosted, and a Gmail mode saved earlier reports the same sentence on each cycle. Local installs are unchanged.

Cost: Gmail sending and reply sync do not work on a hosted install. Anyone who used Gmail there must use SES (bulk) or a local install. Reversal is cheap: the guard is one check, and a later story can add an encrypted, per-workspace token with a browser sign-in if the owner wants Gmail on hosted after all.
