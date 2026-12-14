# CGO V2 decision traceability — implementation checkpoint

2026-12-13. Evidence reflects implemented/tested scope, not production acceptance.
Master plan D01–D85 remains binding. D80–D85 were explicitly approved in chat.
Partial and pending rows must not be treated as complete; acceptance gates remain in progress/report.

| Decision | Current evidence and remaining gate |
|---|---|
| D01 | Live read-only collection passed under D79; no source writes or dashboard source queries |
| D02 | Separate Autos/Motos DBs and unit policy tests; independent complete UI/configuration pending |
| D03 | FastAPI backend and separately built Flutter Web implemented in part; full UI acceptance pending |
| D04 | All implementation commits on feature/cgo-v2; no main merge/deployment |
| D05 | Automated pytest/ASGI/parity/fault tests; CI/Flutter/full regression pending |
| D06 | Explicit instance roots, temporary test DBs, V1 data untouched |
| D07 | Host-local manual backend startup verified; tunnel/permanent host pending |
| D08 | Deny-by-default role/unit policy and implemented route enforcement; future business routes must enforce same policy |
| D09 | Argon2id, bootstrap/provisioning, first-change/reset, opaque sessions/expiry/revocation/throttle/audit; UI pending |
| D10 | Validated audited polling/retention/appointment schedule and manual masters; remaining business configuration/UI pending |
| D11 | Separate users/agents, immutable IDs, authorized units, dated primary assignments; actual activity attribution pending |
| D12 | Exact monthly target versions, approved absence/support reductions and audited APIs/forms tested; full capacity UI pending |
| D13 | Fixed-weight targets and versioned normal/date workshop cap records/forms implemented; live capacity monitoring acceptance pending |
| D14 | Largest approved reductions, unknown-reference refusal, explicit exact capacity approval and preserved source evidence tested |
| D15 | Matching boundaries/reference commission tiers tested; real Autos operational aggregate/table parity; full effectiveness parity pending |
| D16 | Operational/cache failure preservation and period-aware historical matching cache tested; live historical ingestion pending |
| D17 | Scheduled unit-configured cleanup protects latest/prior successful operational days; full source retention acceptance pending |
| D18 | Independent thread/process-locked jobs, retries/alerts and cached startup tested; remaining source jobs pending; API starts no jobs |
| D19 | Flutter Web/PWA build, explicit browser opt-in and aggregate-only push worker implemented/tested; real device delivery pending |
| D20 | No Whaticket collection or customer messaging implemented |
| D21 | Atomic/idempotent Autos snapshots and bounded paginated Motos fixture collector; full reconciliation/live validation pending |
| D22 | Live schemas and bounded sector/category probe passed; SAP sectors 13/14 distinct from quotation categories 358/359; fixed adapter unit checks tested |
| D23 | config.db/autos.db/motos.db initialized separately; isolated instance tests |
| D24 | Full-set locked backup/restore, pre-migration safeguards, daily backup and SA global web-configurable retention tested |
| D25 | Clean initialization; no legacy data migration; partial rule/table preservation verified; full matching/commission parity pending |
| D26 | Fixture-tested bounded month-by-month initialization jobs from configurable Jan-2026 default; actual source/business coverage acceptance pending |
| D27 | Cross-period graph cache/invalidation, retained manual contexts, current twice-daily/previous daily jobs and matured in-app alert API tested; report/review UI and live acceptance pending |
| D28 | Immutable local commission baseline and signed pending differences tested; real historical input acceptance pending |
| D29 | Day-8, reconciliation/coverage/conflict/configuration gates and stale input guard tested; SA closing route/form implemented |
| D30 | Independent adjustment register with stale-approval denial tested; SA decision form implemented |
| D31 | Independently versioned unit/month policy, eligible service filter and exact calculations tested; real policies remain unset |
| D32 | All policy/closing/adjustment routes SA-only; simulation cannot activate/close (widget test) |
| D33 | Bounded allowlisted AST interpreter and boundary simulation tested; SA expression form implemented |
| D34 | Scoped cached individual/target/commission routes tested; Viewer own-only; full management scorecards pending |
| D35 | Autos aggregate route available to bound Viewer; full own-result UI pending; peer tables denied |
| D36 | Static 15-file UI/KPI/table inventory; Autos source aggregate/table parity on populated month samples; full views/dimensions pending |
| D37 | Jan effectiveness and November commission boundaries enforced; no historical targets/policies/paid status invented |
| D38 | Whaticket excluded from implementation, tests, routes and jobs |
| D39 | General per-agent/unit/month effective targets implemented; no workshop/service target allocation |
| D40 | Workshop normal weekday/Saturday versions and date caps, undefined vs zero and forms tested; no reference values seeded |
| D41 | Explicit versioned configurable monthly targets and form; no reference values backfilled as history |
| D42 | Exact capacity suggestions require complete references and explicit version-checked approval; rational fraction/evidence immutable; manual override supported |
| D43 | Exact Fraction day weights 1/0.5/0 before reductions, no redistribution tested |
| D44 | Exact target/achievement fractions and half-even cents tested; complete daily display/scorecard parity pending |
| D45 | Approved reduction kinds/reason/versioning and unauthorized absence rejection tested; form implemented |
| D46 | Support reduces dated primary target only, no transfer; tests and form implemented |
| D47 | Worker bridge filters actual results by primary assignment on scheduled date, no automatic supported-unit commission; tested |
| D48 | Monthly target versions reapply reductions; local worker reconciliation and stale closing guard tested |
| D49 | Largest-only overlap tested; underlying reduction versions preserved |
| D50 | Unit-scoped direct approval/reason/audit and own-only reduction history tested; form implemented |
| D51 | Signed latest-minus-original-minus-approved difference and repeated-refresh dedup tested |
| D52 | Rejection preserved, unchanged differences suppressed, changed difference reviewed; stale approval denied |
| D53 | Persisted actual eligible count/exact target/achievement/base/legacy tier-next-threshold fields and provisional/approved totals presented; full legacy scorecard/table parity pending |
| D54 | No missing policies converted to zero; policy initialization UI/history pending |
| D55 | Predefined opt-in summary/technical catalog, recipient permissions/schedule audit and dedup tested; admin recipient UI pending |
| D56 | Lima weekday/Saturday defaults, Sunday/holiday suppression tested; central holiday wiring pending |
| D57 | Aggregate-only fixed push payload and renderer tests; technical SA rechecked; no live push sent |
| D58 | Both units restricted TV aggregate projection and dedicated responsive large-text view; real fullscreen/device acceptance pending |
| D59 | Superadmin-issued one-unit hashed expiring/revocable device credentials; restart/negative tests; real browser/device validation pending |
| D60 | Core responsive Flutter/table widgets tested; complete legacy charts/views/device parity pending |
| D61 | Spanish branded login/dashboard, persistent theme and separate TV credential; target browser review pending |
| D62 | Version-aware operational/CloudTalk/individual polling and configured intervals implemented; unchanged reads skipped; no configuration auto-refresh; full filter/device acceptance pending |
| D63 | Missing vs valid zero, persisted last success and Lima schedule freshness tested; frontend source indicators pending completion |
| D64 | Three default retries after initial recoverable failure, immediate nonrecoverable alert, nonoverlap/dedup/recovery and SA settings reload tested |
| D65 | SA-only jobs/next-run/alert reads and technical UI; no web process-control routes |
| D66 | Legacy-normalized CloudTalk complete-day cache/KPIs/covered-unit declaration tested; live noninterfering browser collection pending |
| D67 | Call attribution uses primary unit on call date regardless of channel; permanent change/unknown identity fixtures tested |
| D68 | Manual exact source mappings/intervals/history/ambiguity rejection tested; collector application/review UI pending |
| D69 | Operational TiDB 2026 bounded coverage/lineage reads passed; SM/SUR have every month; independent completeness remains unverified |
| D70 | Fixed registered reads, TLS/grants/schema/plans/paging/atomic checkpoint tested; live checks passed with D79 explicit exception |
| D71 | Independent unit settings, Lima windows/intensive frequency and scheduled Motos execution tested; Autos browser wiring pending |
| D72 | V1 source files unchanged, no duplicate browser collection, no deployment; simultaneous business validation still pending |
| D73 | Autonomous incremental changes/test/fix/checkpoints/feature commits; M4–M8 not complete |
| D74 | Synthetic suites and live authorized Excel read distinguished; TiDB/browser/Databricks/device checks explicitly pending |
| D75 | Loopback startup/status and populated 1000/500 ASGI dashboard/filter/report/commission CPU/RSS measured; browser import slowdown fixed; live/equivalent end-to-end V1 comparison pending |
| D76 | Current manual backend/Flutter/worker/source/cache/backup/push setup documented; independent complete installation acceptance pending |
| D77 | Persistent progress/report, source path assistance and sanitized evidence; remaining external validation gates recorded |
| D78 | Business decisions unchanged; technical compatibility fixes isolated to V2 and explained; no main/deployment authorization assumed |
| D79 | False-by-default elevated exception, TiDB-only parsing and exact SQL boundary tested; owner file confirmed and bounded live validation passed; residual risk documented |
| D80 | Owner chose half-even monetary ties; actual policy validation enforces half_even, exact cent rounding tested; historical inputs remain unset |
| D81 | Owner chose zero-target pending Superadmin review; no 0% achievement or zero payout fabricated; tests enforce pending state |
| D82 | Owner chose stable active Motos ID counts over Autos duplicate grouping; mapped projection, cancellation/reschedule exclusion and duplicate fixture tested |
| D83 | Owner confirmed unchanged Motos classifier after live service aggregate inspection; unmatched descriptions remain INDETERMINADO for explicit policy eligibility |
| D84 | Owner approved known creation dates with manual review for unresolved within-day missing time; ephemeral sort keys never replace unknown source time; cases tested |
| D85 | Exact day+8 00:00 Lima cutoff, initial-backfill suppression, idempotent matured change API/acknowledgement and source-timestamp safeguards tested; Flutter review/ack UI implemented |
