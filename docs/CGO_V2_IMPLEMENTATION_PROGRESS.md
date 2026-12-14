# CGO V2 implementation progress

Updated: 2026-12-13 (America/Lima). Branch: feature/cgo-v2.
Binding requirements: CGO_V2_MASTER_PLAN.md, D01-D85 (D80–D85 explicitly approved in chat). No main merge, push or deployment.

## Current final-phase checkpoint

- Latest committed UI checkpoint **e2a81de**, following focused fix **2caf2f0** and **47592ef**.
  Architecture frozen under the latest owner instruction. Current browser batch below is validated.
- Fixed confirmed unnecessary commission work: the existing input guard is checked before
  target distribution, assignments or effectiveness filtering. Unchanged agent-months return
  their persisted calculation; changed inputs and successful source reconciliation refresh the
  affected period. Frontend polling remains a cached read, with no source/financial calculation.
- Automatic daily/pre-migration/pre-restore backups now use `backups/<instance-name>/` under
  the instance parent. Manifests bind ownership to the resolved instance; cross-instance restore
  is rejected before mutation, and retention never deletes unowned/legacy backups. Existing
  shared backups are preserved and require local ownership review rather than silent restore.
- **PASS — Simulated:** 30 focused commission/backup/storage/migration/scheduler/recovery tests
  in 16.28s. Unchanged calculation tests fail if expensive processing is called; new target and
  source evidence cases force recalculation. Sibling-instance retention/restore regression passes.
- Removed obsolete dedicated-account-only installation text; D79 remains approved and the
  existing confirmed TiDB file is reused. November pilot inputs requested once as a local file;
  see CGO_V2_PILOT_SETUP.md. No repeated live diagnostic/authentication or new dependency.
- Flutter now includes year/month effectiveness tables, legacy service filters/detail columns,
  monthly matching count parity, daily fractional targets, cumulative chart, explicit candidate
  review/reason and matured-change before/after acknowledgement. Missing coverage/targets remain
  blank; Viewer is forced to own agent and has no review/export/peer controls. General team
  targets and filtered-service targets are not fabricated; configured individual targets shown.
- User administration supports explicit creation, master agent binding, access/activation,
  password reset and session revocation; temporary passwords stay in memory and clear on success.
  Notification administration exposes eligible unit recipients/device counts and fixed event/
  weekday/Saturday rule editing, independent of device opt-in. No subscription secrets returned.
- **PASS — Simulated:** integrated backend **217 passed in 91.65s** (one upstream warning), Flutter
  analyze clean, **12 tests passed**, release **52.7s PASS**; compile/diff checks pass. New tests
  cover legacy report counts, unavailable months, Viewer boundaries, cached-version polling,
  notification explicit-save and password clearing. Initial short-window navigation overflow was
  fixed with the existing scrollable rail; eight focused dashboard/forms tests then passed.
- ClearMechanic/CloudTalk bounded browser collectors and opt-in worker jobs implemented, reusing
  existing selectors/parser, separate V2 profiles, no V1 CDP/profile access. CloudTalk preflights
  numeric ID and exact name aliases, reads today/yesterday, preserves dated primary attribution,
  rejects incomplete pagination; unknown configuration cannot become a verified zero.
- Independent CloudTalk schedules/settings form and freshness use the existing 5/3-minute schema
  separately from appointment schedules. No browsers start on import/HTTP or worker construction.
- **PASS — Live:** CloudTalk V2 browser sign-in recognized application controls; collection awaits
  actual mappings. Initial ClearMechanic launch returned a 403 document; the first sign-in detector
  incorrectly accepted it, then was corrected/tested. Sanitized control diagnostics identified the
  access-denied document. Owner confirmed normal Chrome access; isolated normal-Chrome/CDP path
  fixed the demonstrated compatibility issue and passed actual sign-in and one complete report read.
  On 2026-12-13 20:31 Lima, Autos cache had 130 active appointments (56 tomorrow/74 later), actual
  observation time, no temporary Excel retained. These are operational, not historical/financial counts.
- **PASS — Simulated:** eight browser tests (4.02s), including owned ephemeral CDP port/profile,
  explicit opt-in, source-failure isolation, date horizon, parser/pagination and 403 rejection. Earlier
  browser/scheduler/API subset 21 passed; CloudTalk schedule form analysis clean. Legacy date-parser
  and upstream test-client warnings only. Final schedule assertion rerun before committing.
- Owner initialized the first real Superadmin locally; one active account verified without reading
  password/hash. Empty isolated development set initialized, then actual Autos source populated.
  Host-only preview **http://127.0.0.1:8766** (uvicorn session 75226, PID 35388 at checkpoint) returns
  HTTP 200. Initial sandbox-only preview was unreachable and stopped; approved host loopback preview
  replaced it. No production service/worker/deployment started; first password change remains required.
- **Next:** remaining Motos operational reports/trend, report exports/TV controls and parity,
  independent installation/device review. November historical/commission pilot awaits the requested
  business mapping/target/policy file; do not repeat successful source authentication unnecessarily.

## Prior cross-period/history job checkpoint

- Previous committed foundation **6441430**. Current validated batch: schema **12**, separate
  retained period contexts, source-change invalidation, graph-wide atomic results, authoritative
  deletion handling and clearing stale outside-graph presence claims without inventing zeros.
  Coverage is invalidated for affected neighboring periods, including previously verified-empty
  periods receiving a new boundary appointment. Old valid manual contexts remain usable;
  invalidated contexts cannot apply stale corrections. Final mapping guard/publication is locked.
- D85 matured-change evidence and authenticated alert/acknowledgement API implemented. Exact
  Lima +8 cutoff, initial-backfill suppression, idempotence, acknowledgement audit and unit/role
  restrictions tested. No individual/financial push or automatic financial approval. Full review UI
  remains pending. Manual corrections retain original source observation time.
- Commission input guards include coverage invalidation; reads mark stale calculations pending
  until worker reconciliation, preserving immutable approved baselines.
- Optional worker `--databricks-config`: one serialized in-memory OAuth session for both units,
  current-month twice-daily slots, daily previous month and one older missing month per invocation
  from configurable January-2026 default. Complete workshop mappings are checked before OAuth.
  Historical settings are disabled until explicit Superadmin configuration; Spanish settings form
  added. Authentication failure latches to avoid repeated browser prompts; other jobs continue.
- **207 backend tests passed in 77.76s**, one upstream warning, PASS — Simulated. Subsequent final
  publication lock/boundary-invalidating changes and two additional cases: **21 passed in 16.34s**.
  Earlier focused commission/cache regression: **44 passed**. Flutter analyze clean, nine widget
  tests passed, release build **47.2s PASS**. Initial sandbox SDK-cache command stalled; scoped
  approved SDK checks succeeded and the initial command was stopped. Compile/diff checks pass.
- Schema-11 migration preserves current detail/calculation data, backs up all three databases,
  backfills the latest canonical context and marks older unrecoverable coverage unavailable.
- No new live source query or production process/browser/profile change in this batch.
- **Exact next action:** complete effectiveness report/scorecard/candidate-review and alert UI,
  user administration and notification-recipient/rule UI; then independent install/resource/device
  acceptance. Real identity/workshop mappings, historical business inputs and live/customer parity
  remain acceptance gates; historical initialization and M4–M8 are not accepted as complete.

## Prior historical/capacity foundation checkpoint

- Last committed checkpoint **9e7d704** (174 backend/eight Flutter tests); subsequent work below
  is the current validated batch being prepared for commit. Preserve it on interruption.
- **D84 approved:** compare known creation dates; missing time that could change a same-day
  winner requires manual review after earlier priorities. Motos keeps raw/display creation time
  unknown; only ephemeral ordering keys are derived. Tests prove different-day order, same-day
  review/manual resolution, earlier-priority resolution and a known-midnight case where missing
  time cannot change the winner. Original/import creator identity is kept separate from system ID.
- **D85 approved:** in-app maturity cutoff is 00:00 Lima on scheduled date +8. Monthly closing
  now requires an actual final-window source reconciliation. Cached manual correction preserves
  source observation time and records its own change time, preventing false fresh reconciliation.
  In-app matured-change alerts themselves remain pending in the next cache/reconciliation step.
- Historical Autos and Motos readers/orchestration implemented with fixtures: UTC/Lima bounded
  Autos queries, exact manual identities/workshops, separate category/sector attendance predicates,
  one read-only TiDB transaction across historical chunks, graph-closed matching components and
  publication only after all reads/closure/mapping checks succeed. Range expansion reads only
  missing ranges in <=31-day chunks, guards rows/days/rounds, and matches global legacy output
  for chains extending beyond seven days. No actual historical customer extraction performed.
- Endpoint-only host OAuth helper filters unrelated secrets, uses explicit OAuth and no token
  file cache. CLI refresh-autos-history/refresh-motos-history preflight local mappings before
  authentication; failures preserve cache. Source unit completeness requires configured workshops
  to be covered; Motos operational projection also refuses incomplete workshop/branch scope.
- Local schema **11** adds versioned normal/date workshop caps and immutable capacity evidence
  on approved reductions. Suggestions do not approve/deduct; unknown/invalid references require
  manual percentages. Accepting a suggestion checks its version and persists exact rational
  fractions (e.g. 1/3), with target/incentive storage also exact. Huge numeric exponent/precision
  inputs are bounded before allocation. Normal/date-cap forms, explicit approval and history UI
  implemented. Schema 8/9/10 migration tests pass without seeded capacity values.
- Latest full backend: **194 passed in 64.58s**, PASS — Simulated, one upstream warning; subsequent
  stricter source completeness/precision cases: **8 passed in 5.75s** (two additional test cases).
  Closing/precision/source timestamp subset **41 passed**; capacity/history API subset **4 passed**.
  Flutter analyze clean, **9 widget tests passed**, release build **40.3s PASS**. Initial new test
  syntax/lint failure was corrected and rerun; it is not counted as a passing run.
- No new live integration call after the 35-group Motos service diagnostic. Real mappings,
  historical business parameters and full source/customer reconciliation remain acceptance gates.
- **Exact next action after commit:** finish successive-period cache authority/manual correction
  contexts and D85 in-app alerts. Current graph closure is verified per run, but multi-period cache
  refresh/invalidation and old-period correction handling still require completion before accepting
  historical initialization/closing data. Then wire current/previous/initialization jobs, complete
  remaining user/notification/scorecard UI, independent installation and M7/M8 live/device review.
  Do not treat M4–M8 or any production rollout as complete.

Lower checkpoints retain their prior counts/state and are superseded by this section.

## Latest continuation checkpoint (after cc5a503)

Final current checks: **174 passed in 47.65s**, PASS — Simulated (one upstream warning);
Flutter analyze clean, **8 widget tests**, release build **31.6s PASS**. Source/helper import
changes are included in this full regression. Full guide, source/workload artifacts and this
checkpoint are ready for the next feature-branch commit.

Owner subsequently approved **D83**: preserve the existing Motos service classifier; otherwise
unmatched Reparaciones Generales/Otros Servicios stay INDETERMINADO for explicit policy
eligibility. No guessed alias/automatic policy. This resolves the pending classification question
recorded immediately below; continue source normalization with the unchanged classifier.

New necessary source diagnostic: bounded November Motos service-category aggregate passed
**Live, 35 groups in 2.698s**, no customer/agent records. Default sandbox connection failed;
scoped network execution succeeded. All observed groups were imported history; the misleading
legacy field label TipoLlamada actually contains maintenance service descriptions, not call
direction. call_direction was null in these groups; never infer it from field names. Evidence:
CGO_V2_MOTOS_SERVICE_CONTRACT.json. Unmatched Reparaciones Generales/Otros Servicios need a
D15 owner classification choice; async question pending. Continue independent Autos/history/UI
work while waiting, with existing classifier unchanged. No new business decision assumed.

- **cc5a503** committed the 165-test D82/source-to-ledger/browser-push batch; no push/deploy.
- CloudTalk local complete-day adapter reuses legacy normalization/KPIs and dated primary-unit
  attribution, with explicit covered-unit declarations (Autos-filtered export never creates Motos
  zero), manual stable/name mappings, unknown-review preservation, streaming reads, bounded
  retention and aggregate/management/version routes. Four fixture tests pass. Browser collection
  is not enabled; Playwright **1.66.0** installed/pinned in V2 only; no browser binary/profile opened.
- Source mapping/authorized-identity changes invalidate verified effectiveness coverage and block
  stale closing; commission-only reevaluation cannot relabel stale source context as verified.
  Guard/coverage tests pass. New master history/identifier API read is scoped to manageable units.
- Local schema **10** persists actual eligible result, exact target/achievement/base/expression and
  legacy tier/next-threshold inputs with calculation amounts. Zero-target actual count remains
  available while achievement/payout are pending review. Schema 8/9 migration tests pass.
- Superadmin shared backup retention, per-unit recovery settings (reloaded per source run),
  secret-free device listing, read-only technical UI and manual agent/workshop/mapping/assignment
  forms implemented. Nonworking unit holiday reductions suppress summary delivery. Individual
  results use configured version-aware polling; operational/TV freshness uses four Lima statuses.
- Full regression before final API import/freshness extraction: **174 passed in 55.41s**, one
  upstream warning. Later changed API/scheduler/CloudTalk subset **17 passed in 13.47s**.
  Flutter analyze clean, **8 widget tests passed**; current release build **31.6s PASS**.
  No real account/master/policy/TV/push configuration was created; tests use temporary instances.
- Real loopback smoke after resolving browser imports on API paths: startup **2.1889s**, 20
  status reads min/mean/max **7.233/10.091/16.491ms**. Earlier diagnostic startup 4.285s and first
  request import overhead were investigated/fixed by lazy host-only browser normalization and
  moving read-only schedule helpers outside worker imports. No extra source queries were made.
- Synthetic populated workload: **1,000 appointments/500 presences**, API mean milliseconds:
  dashboard 20.528, date service report 53.140, monthly detail 50.998, summary 24.902, commission
  9.011. Process CPU per workload and Windows working/peak set measured; final 126,111,744 /
  180,342,784 bytes. Artifact CGO_V2_WORKLOAD_BENCHMARK.json. ASGI fixture, not live/browser
  latency or equivalent end-to-end V1 comparison. Benchmark temp files removed automatically.
- Manual installation guide now covers actual frontend build/same-origin serving, worker,
  identity mappings, covered-unit CloudTalk import, local reconciliation and optional push.
  Independent full install/live-device/business acceptance remains pending.
- Exact next action: complete final regression/checkpoint commit; inspect new bounded Motos
  service/legacy-field contract as needed (not previously validated), then finish historical source
  normalization/complete-context jobs, remaining capacity/user/notification/scorecard UI and M7/M8.
  Real source mappings/historical business inputs still require owner configuration; never infer.

All lower sections retain historical checkpoints and are superseded by this section when different.

## Subsequent implementation checkpoint — supersedes earlier status below

Latest integrated validation: **165 backend tests passed in 44.39s**, one upstream warning;
**6 Flutter widget tests passed**, including no activation/closing from policy reads/simulation;
Flutter analyze clean; release web build **PASS (36.6s)**. Node push-worker tests **3 passed**.
Compilation and dependency/diff checks pass. All test data is synthetic/temporary. No additional
live integration calls in this batch. Next after commit: complete CloudTalk adapter/attribution,
historical appointment normalization/context, remaining management/monitoring UI and M7/M8 gates.

- Recovery committed **5640afd** on feature/cgo-v2. No push/main merge/deployment.
- Owner approved **D82**: active Motos IDs count separately; no Autos booking-detail duplicate
  merging. Cancelled and old rescheduled rows excluded, raw lineage preserved. Master plan updated.
- M3 mapped local aggregate/version/ETag/TV projection implemented. Coverage range explicit,
  missing mapping unavailable, verified empty zero, failed source retains valid counts, changed
  window suppresses invalid deltas. Operational collection now uses V1's today through one
  calendar month inclusive, <=31-day chunks in one source transaction. Collector/projection:
  **40 passed**, PASS — Simulated. No additional live TiDB reads were needed.
- M4 fixed unscanned-history-as-zero and stale financial closing risks. Schema **9** tracks
  verified reconciliation intervals and calculation state/input guard; schema-8 migration backs
  up all three files and preserves coverage/amounts. Old calculations require fresh evidence to
  close. Zero-target pending-review status survives storage/API reads. Reduction/source/manual
  attribution changes block stale closing/adjustment approvals. Primary-only, eligible-service
  source-to-ledger bridge is idempotent and worker/host-only; missing coverage/assignment/config
  remains pending. Focused bridge tests **4 passed**; schema migration tests **3 passed**.
- Databricks attendance adapter uses category 358/359 and sector 13/14 separately, fixed bounded
  parameterized reads, schema/date/unit/row checks and unchanged pure legacy presence consolidation.
  **8 passed**, PASS — Simulated; full historical ingestion/live matching remains pending.
- Browser push opt-in/disable, fixed-payload worker and logout cleanup implemented. Shared browser
  subscriptions detach previous owner; queue delivery rechecks permission/opt-in. Backend push
  **11 passed**; Node service-worker payload/privacy tests **3 passed**. Prior changed-frontend
  release build passed **28.4s**. No live push/key/subscription created; target-browser testing pending.
- New role-scoped policy/version/service catalog and reduction-history reads; Viewer peer absence
  reasons denied. Flutter reduction and Superadmin policy/simulation/closing/adjustment forms now
  implemented; analyze and six widget tests passed, including explicit policy activation safety.
- Full backend regression before Motos/forms additions: **162 passed in 34.35s**, one upstream
  Starlette/httpx warning. Later focused API/scheduler **5 passed**. Do not sum overlapping runs.
- Remaining: CloudTalk/noninterfering browser collection; complete historical source normalization,
  graph-complete matching context and reconciliation jobs; complete scorecard/report parity;
  remaining user/master/capacity/notification/technical UI, configurable backup/recovery settings;
  real mappings and historical business inputs; M7 measured/full live/device acceptance and M8
  independent complete manual installation. Production remains unaffected.
- Exact next action: validate new forms, run required integrated regression, update traceability,
  commit this validated batch, then continue remaining independent source/UI work.

## Current verified checkpoint

### Recovered interruption checkpoint — authoritative current status

- HEAD 56cdb49; preserved all uncommitted effectiveness, scheduler, notification and Flutter work.
- Interrupted test process no longer exists. Necessary full regression of the recovered schema-8
  work passed: `.venv\Scripts\python.exe -m pytest -q` **147 passed in 26.64s**, one upstream
  Starlette/httpx deprecation warning, PASS — Simulated. No live source queries repeated.
- Databricks authentication/schema inspection and bounded aggregate probe both completed before
  interruption. Saved evidence: CGO_V2_DATABRICKS_SCHEMA.json and
  CGO_V2_DATABRICKS_ATTENDANCE_PROBE.json. Probe covered [2026-11-01, 2026-12-14): quotations
  category 358 = Honda Autos, category 359 = Honda Motos; IdSector varies 66–69 and is NOT the
  SAP unit code. Null quotation categories remain unclassified. SAP orders contain SECTOR 13
  and 14 with ORG_VENTAS PA22. Counts prove observed values, not completeness/financial parity.
- M4 partial: exact targets/policies/closing ledger committed; global legacy matching/cache,
  persistent overrides and scoped cache reads now simulated-tested. Source-to-ledger bridge,
  historical ingestion/reconciliation and complete scorecards remain pending.
- M5 partial: Spanish responsive Flutter login/first change, unit aggregates, full-column Autos
  tables, own results, target/settings forms, theme and TV restrictions. Prior saved verification:
  analyze clean, five widget tests passed, release build passed (33.4s). Device acceptance pending.
- M6 partial: independent schedules, nonoverlap, bounded retries/alerts, daily local backup,
  retention and restricted monitoring; opt-in provider-allowlisted aggregate push queue/sender
  tested. Browser opt-in/service-worker integration and real push delivery remain pending.
- M3 live TiDB validation completed under D79; manual workshop/agent configuration and Motos
  operational projection still pending. M2 CloudTalk/noninterfering browser collector parity,
  M7 complete acceptance/performance and M8 independent full installation remain pending.
- No permanent business instance, real commission policy/target, live push subscription or
  production deployment created. Secrets and live records remain ignored/local only.
- Exact next action: checkpoint recovered work, finish browser opt-in and safe push rendering,
  then continue source adapters, business integration and remaining management views.

Earlier checkpoint sections below are historical and superseded by this section where they differ.

### D79 resumption checkpoint

- D79 committed as 70d36da. Owner confirmed TIDB FILE READY; bounded live validation passed:
  authentication, TLS CA/hostname/cipher, required schema, indexed EXPLAIN plans and collector
  sample. 17,209 2026 source rows across four workshops; SM/SUR have rows in every 2026 month;
  11 empty branch-months are PAN/SM_MML. 9 cancelled, 2 rescheduled, 2 links, zero broken links,
  2 unknown times. Completeness against an independent source remains unverified. Sanitized
  evidence: CGO_V2_TIDB_LIVE_VALIDATION.json. Root source was never modified.
- D80 half-even money and D81 zero-target pending Superadmin review approved in chat and
  recorded. M4 exact target/version/reduction/formula/closing/adjustment foundation plus scoped
  APIs implemented; live effectiveness collectors and end-to-end commission inputs pending.
- Full regression: 128 passed in 22.84s, PASS — Simulated. Flutter analyze clean; four simulated
  frontend tests passed for mobile Viewer privacy, TV restriction, missing-data and safe HTTP.
  Separate frontend now has login/forced change, responsive aggregate views, full-column tables,
  own target/commission view, persistent theme/device credential and version-aware reads.
  Flutter release build running at this checkpoint; not yet claimed passed.

- Owner manually pushed prior checkpoint; live git ls-remote confirms feature/cgo-v2 at
  18216e7e9e5b9ada5f715e5623662a7ee5ff0947 and main at 2f6657e93732f6d9385ac61c69a660d2c64f6d21.
- D79 is approved and supersedes earlier dedicated-account blocker statements below. Elevated
  TiDB credentials require explicit CGO_V2_TIDB_ALLOW_ELEVATED_ACCOUNT=true; default false
  retains original restrictions. Exact registered SQL boundary, TLS verification, bounded reads,
  no source mutations/write probes and TiDB-only secret parsing remain enforced.
- `.venv\Scripts\python.exe -m pytest tests/test_tidb.py -q`: 37 passed; complete suite:
  101 passed in 17.76s, PASS — Simulated, one upstream deprecation warning. Compilation/diff passed.
- Precise file instructions: CGO_V2_TIDB_LOCAL_SETUP.md. Await owner TIDB FILE READY confirmation
  before connecting; no root credentials read or live TiDB connection yet. Continue independent work.
- Flutter frontend directory generated independently; M4/M5/M6 implementation starting with fixtures.

| Milestone | Actual state |
|---|---|
| M0 | Accessible repository/UI/KPI/source inventory and detailed technical plan complete; live contracts remain acceptance gates |
| M1 | Backend foundation implemented: isolated storage, authentication, API permissions, account lifecycle, masters/history/mappings, audited settings, TV credentials, manual backup/restore; full UI/business configuration still depends on later milestones |
| M2 | Autos cache, aggregate/version/trend, service/channel tables and manual export adapter implemented; real supplied export parity passed; complete dimensions/CloudTalk/browser/live operational acceptance pending |
| M3 | Actual source schema inspected; read-only collector implemented and fixture-tested; live TiDB account/grants/TLS/query-plan/history validation BLOCKED |
| M4-M8 | Not started; no effectiveness/commission/Flutter/scheduler/push/full acceptance/deployment completion claim |

## Validation and artifacts

- Full latest suite: `.venv\Scripts\python.exe -m pytest -q` -> 78 passed in 20.92s, PASS — Simulated. One upstream Starlette/httpx TestClient deprecation warning.
- `.venv\Scripts\python.exe -m compileall -q cgo_v2 tests scripts`, pip check and git diff --check passed.
- Actual loopback HTTP smoke passed with synthetic account/empty temporary source cache; current startup 2.221s, 20 authenticated status reads min/mean/max 7.070/10.044/13.543ms. CPU/memory, real workload and V1 performance comparison remain pending. Evidence: CGO_V2_BACKEND_SMOKE.json.
- Authorized Excel read/parity PASS — Live: supplied Downloads/reporte_cgo_oct_nov_dic.xlsx, 2,881 rows; scheduled 2026-10-01 through 2026-12-30; October/November/December 1,132/1,209/540 rows. 73 cancellations excluded, 2,808 operational. No missing scheduled/creation dates after V2-only header/datetime compatibility fix. Table columns/values match V1 pure business output on populated month samples. Reference cutoff was synthetic noon, not actual export observation time. No permanent source cache populated. Evidence: CGO_V2_AUTOS_EXPORT_VALIDATION.json.
- Detailed traceability for all 78 decisions: CGO_V2_DECISION_TRACEABILITY.md. Contracts/architecture: CGO_V2_TECHNICAL_PLAN.md, CGO_V2_API.md, CGO_V2_MOTOS_CONTRACT.md. Manual backend setup/recovery: CGO_V2_INSTALLATION.md.

## Environment and security disposition

- Correct Documents project root, origin walther-leonardo/cgo_callcenter and feature/cgo-v2 independently verified. Existing work resumed, not restarted.
- Git index writes work with scoped elevated Git commands; normal sandbox still makes .git read-only. No protection disabled.
- Scoped pip access works; earlier sandbox DNS access denial was not an actual internet outage. Dependencies isolated in existing ignored .venv and requirements-v2.txt; V1 requirements unchanged.
- Flutter --version --machine succeeded with scoped SDK access: Flutter 3.47.0 / Dart 3.13.0. No Flutter app/build/device acceptance yet.
- 281 pre-existing tracked CloudTalk profile paths removed from Git index; final tracked count zero and local Cookies path still exists. No profile contents read, local authentication profile deleted, history rewritten or sensitive files pushed.
- GitHub metadata confirms cgo_callcenter is public. Historical profile commits remain potentially exposed; owner must review/revoke CloudTalk sessions and saved credentials with planned production reauthentication. Untracking is not history remediation.
- V1 application source files checked unchanged against starting commit fb52bba. No V1 scheduler/browser collector was launched by Codex. Live export validation used explicit temporary connection wrappers and cleaned up after completion.

## Required external input and next actions

1. Owner confirmed TiDB source is operational, and will create a dedicated SELECT-only account. Supplied root account was not used; no password/JWT secret was loaded or source connection attempted. Await local credentials file path. Use ignored .env.tidb-readonly fields from .env.example; do not send secrets in chat.
2. Source local checkout is C:/Users/walth/Documents/FlutterProjects/citas_motos_v2, feature/v2-foundation at 3e0cafb7378503e11bd02573ec78fe4471da1681; CA exists there. No source checkout files modified. Static source contract is known, live deployed schema/coverage is not.
3. After account path arrives, verify actual TLS cipher, least-privilege grants, schema/index/query plan and Jan-2026 historical coverage with bounded reads only. Never test writes or reuse root/write credentials. Inspect source branch IDs and manually configure source/workshop/agent mapping; do not infer source IDs or historical primary assignments.
4. Confirm actual observation timestamp before using the historical Excel export as a permanent operational snapshot. It has been validated read-only; no timestamp fabricated.
5. Complete remaining M2/M3 parity/CloudTalk/noninterfering browser strategy before dependent milestone acceptance; continue M4-M8 per plan and record exact live versus simulated evidence. Historical target/policy inputs, zero-target achievement, monetary tie rounding and other master-plan business ambiguities must not be invented.

## Git checkpoints

- Starting commit fb52bba: existing D78 plan; implementation uncommitted.
- f46d5ff: M0 inventory/foundation checkpoint and profile untracking.
- f44b2a8: authenticated API and recoverable isolated storage.
- 541d93d: account lifecycle/effective-dated masters and HTTP check.
- f7c7c2c: Autos cache and synthetic legacy aggregate parity.
- 88e883f: validated real-export compatibility, read-only Motos collector and 78-test checkpoint. Subsequent documentation-only checkpoint records this reference; no code changes after validation.

## Interruption recovery protocol

Read this file, master plan and implementation report completely; inspect git status --short --branch, git log -1, actual source files and relevant active processes. Preserve uncommitted work. Recheck network before remote work; repeat only interrupted/invalidated validation. Never run V1 and V2 browser collectors against a shared writable authentication profile or legacy scheduler.

If internet prevents further progress, preserve this verified checkpoint and wait for `INTERNET RESTORED — RESUME CGO V2`; resume here without repeating validated work. The current live blocker is the dedicated read-only account, not a confirmed internet outage. No routine milestone permission gates. Ask only for actual external credentials/authentication/permissions/material business decisions. Production main merge/cutover/deployment still requires explicit authorization.
