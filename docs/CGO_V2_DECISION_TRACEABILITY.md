# CGO V2 decision traceability — implementation checkpoint

2026-12-13. Evidence reflects implemented/tested scope, not production acceptance.
Master plan D01–D85 remains binding. D80–D85 were explicitly approved in chat.
Partial and pending rows must not be treated as complete; acceptance gates remain in progress/report.

| Decision | Current evidence and remaining gate |
|---|---|
| D01 | Live read-only collection passed under D79; no source writes or dashboard source queries |
| D02 | Separate Autos/Motos DBs and unit policy tests; independent runnable UI/install passed; real configuration pending |
| D03 | FastAPI and separately built Flutter Web running; widget/compiled-browser checks passed; full business/device acceptance pending |
| D04 | All implementation commits on feature/cgo-v2; no main merge/deployment |
| D05 | Full backend/Flutter/renderer regression passed; automated local scripts documented; proposed GitHub Actions not configured |
| D06 | Explicit instance roots, temporary test DBs, V1 data untouched |
| D07 | Host-local manual backend startup verified; tunnel/permanent host pending |
| D08 | Deny-by-default role/unit policy and implemented route enforcement; future business routes must enforce same policy |
| D09 | Argon2id, bootstrap/provisioning, first-change/reset, opaque sessions/expiry/revocation/throttle/audit and lifecycle UI tested; owner bootstrap completed |
| D10 | Audited polling/retention/source schedules and manual master forms implemented/tested; real business configuration pending |
| D11 | Separate users/agents, immutable IDs, authorized units, dated primary assignments; actual activity attribution pending |
| D12 | Exact monthly targets, absence/support reductions and version-checked capacity approval APIs/forms tested; real inputs pending |
| D13 | Fixed-weight targets and versioned normal/date workshop cap records/forms implemented; live capacity monitoring acceptance pending |
| D14 | Largest approved reductions, unknown-reference refusal, explicit exact capacity approval and preserved source evidence tested |
| D15 | Matching boundaries/reference commission tiers tested; real Autos operational aggregate/table parity; full effectiveness parity pending |
| D16 | Operational/cache failure preservation and period-aware historical matching cache tested; live historical ingestion pending |
| D17 | Scheduled unit-configured cleanup protects latest/prior successful operational days; full source retention acceptance pending |
| D18 | Independent locked jobs, retries/alerts and cached startup tested; browser/history/TiDB wiring implemented; API starts no jobs |
| D19 | Flutter Web/PWA build, explicit browser opt-in and aggregate-only push worker implemented/tested; real device delivery pending |
| D20 | No Whaticket collection or customer messaging implemented |
| D21 | Atomic/idempotent Autos snapshots and bounded paginated TiDB collector tested; actual source reads passed; full historical reconciliation/completeness pending |
| D22 | Live schemas and bounded sector/category probe passed; SAP sectors 13/14 distinct from quotation categories 358/359; fixed adapter unit checks tested |
| D23 | config.db/autos.db/motos.db initialized separately; isolated instance tests |
| D24 | Full-set locked backup/restore, pre-migration safeguards, daily backup and SA global web-configurable retention tested |
| D25 | Clean initialization; no legacy data migration; partial rule/table preservation verified; full matching/commission parity pending |
| D26 | Fixture-tested bounded month-by-month initialization jobs from configurable Jan-2026 default; actual source/business coverage acceptance pending |
| D27 | Cross-period graph invalidation, retained manual contexts, periodic history jobs and matured alerts tested; report/review/ack UI implemented; live historical acceptance pending |
| D28 | Immutable local commission baseline and signed pending differences tested; real historical input acceptance pending |
| D29 | Day-8, reconciliation/coverage/conflict/configuration gates and stale input guard tested; SA closing route/form implemented |
| D30 | Independent adjustment register with stale-approval denial tested; SA decision form implemented |
| D31 | Independently versioned unit/month policy, eligible service filter and exact calculations tested; real policies remain unset |
| D32 | All policy/closing/adjustment routes SA-only; simulation cannot activate/close (widget test) |
| D33 | Bounded allowlisted AST interpreter and boundary simulation tested; SA expression form implemented |
| D34 | Cached own/authorized individual results and management scorecards/financial panel implemented/tested; Viewer own-only |
| D35 | Bound Viewer aggregate and own-result UI/routes tested; peer data and exports denied |
| D36 | Static 15-file UI/KPI/table inventory; Autos source aggregate/table parity on populated month samples; full views/dimensions pending |
| D37 | Jan effectiveness and November commission boundaries enforced; no historical targets/policies/paid status invented |
| D38 | Whaticket excluded from implementation, tests, routes and jobs |
| D39 | General per-agent/unit/month effective targets implemented; no workshop/service target allocation |
| D40 | Workshop normal weekday/Saturday versions and date caps, undefined vs zero and forms tested; no reference values seeded |
| D41 | Explicit versioned configurable monthly targets and form; no reference values backfilled as history |
| D42 | Exact capacity suggestions require complete references and explicit version-checked approval; rational fraction/evidence immutable; manual override supported |
| D43 | Exact Fraction day weights 1/0.5/0 before reductions, no redistribution tested |
| D44 | Exact target/achievement fractions, half-even cents and one-decimal daily display tested; real policy parity awaits business inputs |
| D45 | Approved reduction kinds/reason/versioning and unauthorized absence rejection tested; form implemented |
| D46 | Support reduces dated primary target only, no transfer; tests and form implemented |
| D47 | Worker bridge filters actual results by primary assignment on scheduled date, no automatic supported-unit commission; tested |
| D48 | Monthly target versions reapply reductions; local worker reconciliation and stale closing guard tested |
| D49 | Largest-only overlap tested; underlying reduction versions preserved |
| D50 | Unit-scoped direct approval/reason/audit and own-only reduction history tested; form implemented |
| D51 | Signed latest-minus-original-minus-approved difference and repeated-refresh dedup tested |
| D52 | Rejection preserved, unchanged differences suppressed, changed difference reviewed; stale approval denied |
| D53 | Monthly/daily legacy report counts/filters and original/adjusted general targets tested; authorized selected-agent cached provisional/approved financial panel implemented; live business parity pending |
| D54 | Missing policy remains pending; SA policy version/history/simulation/activation UI implemented; real historical inputs unset |
| D55 | Predefined opt-in events, recipient permissions/schedule audit/dedup and explicit-save admin UI tested; device count refresh preserves drafts |
| D56 | Lima weekday/Saturday defaults and Sunday/nonworking-holiday suppression tested; worker uses configured unit holidays |
| D57 | Fixed aggregate renderer tested; actual Superadmin technical test accepted by provider; owner confirmed local and remote CGO · Autos display on Windows; HTTP-410 retirement/renewal preservation tested; scheduled/other-device checks pending |
| D58 | Both units restricted TV aggregates/trends, responsive large text and fullscreen action; compiled Chrome viewport passed, physical fullscreen acceptance pending |
| D59 | One-unit hashed expiring/revocable credentials and negative tests; compiled Chrome TV credential restoration passed; physical restart pending |
| D60 | Operational charts, Motos tables, scorecards, CSV and responsive widgets tested; compiled Chrome desktop/mobile-width/TV passed; physical/live parity pending |
| D61 | Spanish login/dashboard, persistent theme and separate TV credential; real Chrome synthetic review passed; physical target devices pending |
| D62 | Version-aware operational/CloudTalk/individual polling and configured intervals implemented; unchanged reads skipped; no configuration auto-refresh; full filter/device acceptance pending |
| D63 | Missing vs zero, persisted last success and Lima freshness tested; operational/CloudTalk frontend source indicators implemented |
| D64 | Three default retries after initial recoverable failure, immediate nonrecoverable alert, nonoverlap/dedup/recovery and SA settings reload tested |
| D65 | SA-only jobs/next-run/alert reads and technical UI; no web process-control routes |
| D66 | Legacy-normalized CloudTalk complete-day cache/KPIs/covered-unit declaration tested; live noninterfering browser collection pending |
| D67 | Call attribution uses primary unit on call date regardless of channel; permanent change/unknown identity fixtures tested |
| D68 | Manual source mapping/history/ambiguity checks, collector application and master forms implemented; actual mappings remain unset |
| D69 | Operational TiDB 2026 bounded coverage/lineage reads passed; SM/SUR have every month; independent completeness remains unverified |
| D70 | Fixed registered reads, TLS/grants/schema/plans/paging/atomic checkpoint tested; live checks passed with D79 explicit exception |
| D71 | Independent appointment/CloudTalk schedules, Lima windows/intensive frequency and opt-in browser worker wiring tested; actual Autos read passed |
| D72 | V1 source files unchanged, no duplicate browser collection, no deployment; simultaneous business validation still pending |
| D73 | Autonomous incremental changes/test/fix/checkpoints/feature commits; M4–M8 not complete |
| D74 | Synthetic regressions/compiled Chrome distinguished from live TiDB/Databricks/ClearMechanic/CloudTalk sign-in/provider checks; remote Windows technical display confirmed; physical other-device/business acceptance pending |
| D75 | Loopback startup/status and populated 1000/500 ASGI dashboard/filter/report/commission CPU/RSS measured; browser import slowdown fixed; live/equivalent end-to-end V1 comparison pending |
| D76 | Manual install/start/update/recovery documented; independent same-host fresh venv/dependencies/schema/Flutter build/Chrome runtime passed; new machine/business acceptance pending |
| D77 | Persistent progress/report, source path assistance and sanitized evidence; remaining external validation gates recorded |
| D78 | Business decisions unchanged; technical compatibility fixes isolated to V2 and explained; no main/deployment authorization assumed |
| D79 | False-by-default elevated exception, TiDB-only parsing and exact SQL boundary tested; owner file confirmed and bounded live validation passed; residual risk documented |
| D80 | Owner chose half-even monetary ties; actual policy validation enforces half_even, exact cent rounding tested; historical inputs remain unset |
| D81 | Owner chose zero-target pending Superadmin review; no 0% achievement or zero payout fabricated; tests enforce pending state |
| D82 | Owner chose stable active Motos ID counts over Autos duplicate grouping; mapped projection, cancellation/reschedule exclusion and duplicate fixture tested |
| D83 | Owner confirmed unchanged Motos classifier after live service aggregate inspection; unmatched descriptions remain INDETERMINADO for explicit policy eligibility |
| D84 | Owner approved known creation dates with manual review for unresolved within-day missing time; ephemeral sort keys never replace unknown source time; cases tested |
| D85 | Exact day+8 00:00 Lima cutoff, initial-backfill suppression, idempotent matured change API/acknowledgement and source-timestamp safeguards tested; Flutter review/ack UI implemented |
