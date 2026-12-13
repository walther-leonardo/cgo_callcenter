# CGO V2 decision traceability — implementation checkpoint

2026-12-13. Evidence reflects implemented/tested scope, not production acceptance.
Master plan D01–D79 remains binding. Partial and pending rows must not be treated as complete.

| Decision | Current evidence and remaining gate |
|---|---|
| D01 | TiDB collector isolated/read-only design; no source writes or dashboards querying source; live account pending |
| D02 | Separate Autos/Motos DBs and unit policy tests; independent complete UI/configuration pending |
| D03 | FastAPI backend implemented; Flutter pending |
| D04 | All implementation commits on feature/cgo-v2; no main merge/deployment |
| D05 | Automated pytest/ASGI/parity/fault tests; CI/Flutter/full regression pending |
| D06 | Explicit instance roots, temporary test DBs, V1 data untouched |
| D07 | Host-local manual backend startup verified; tunnel/permanent host pending |
| D08 | Deny-by-default role/unit policy and implemented route enforcement; future business routes must enforce same policy |
| D09 | Argon2id, bootstrap/provisioning, first-change/reset, opaque sessions/expiry/revocation/throttle/audit; UI pending |
| D10 | Validated audited polling/retention/appointment schedule and manual masters; remaining business configuration/UI pending |
| D11 | Separate users/agents, immutable IDs, authorized units, dated primary assignments; actual activity attribution pending |
| D12 | Targets/absences pending M4 |
| D13 | Monthly targets and workshop caps pending M4 |
| D14 | Approved capacity/closure target reductions pending M4 |
| D15 | Matching boundaries/reference commission tiers tested; real Autos operational aggregate/table parity; full effectiveness parity pending |
| D16 | Local operational cache and complete failed-import preservation; Databricks historical effectiveness/cache pending |
| D17 | Autos cleanup protects latest/prior successful operational-day samples across long closures; scheduled cleanup pending |
| D18 | Independent scheduler pending M6; API starts no jobs |
| D19 | Flutter PWA/Web Push pending M5/M6 |
| D20 | No Whaticket collection or customer messaging implemented |
| D21 | Atomic/idempotent Autos snapshots and bounded paginated Motos fixture collector; full reconciliation/live validation pending |
| D22 | Existing SAP contracts inventoried; sector-14 applicability/live isolation pending |
| D23 | config.db/autos.db/motos.db initialized separately; isolated instance tests |
| D24 | Full-set locked backup, manifest/integrity checks, pre-migration/pre-restore backup and fail-closed restore tested; daily scheduling/retention/alerts pending |
| D25 | Clean initialization; no legacy data migration; partial rule/table preservation verified; full matching/commission parity pending |
| D26 | Jan-2026 initialization and actual source coverage pending; no fabricated history |
| D27 | Historical reconciliation/change alerts/manual correction preservation pending M4/M6 |
| D28 | Immutable commission closing pending M4 |
| D29 | Closing prerequisites/day-8/Superadmin workflow pending M4 |
| D30 | Adjustment ledger pending M4 |
| D31 | Independent effective-dated commission engines pending M4 |
| D32 | Superadmin-only policy function tested; commission administration routes not yet exposed |
| D33 | Restricted formula evaluator/simulation pending M4 |
| D34 | Implemented unit/role/account boundaries; own-only pure policy tested; monetary/individual data routes pending |
| D35 | Autos aggregate route available to bound Viewer; full own-result UI pending; peer tables denied |
| D36 | Static 15-file UI/KPI/table inventory; Autos source aggregate/table parity on populated month samples; full views/dimensions pending |
| D37 | No historical commission fabricated; November boundary pending M4 |
| D38 | Whaticket excluded from implementation, tests, routes and jobs |
| D39 | General effective targets pending M4; no invented workshop/service targets |
| D40 | Empty workshop master implemented; capacity values/weekday/date configuration pending |
| D41 | No hardcoded historical commercial targets; configurable targets pending M4 |
| D42 | Suggested/approved unit capacity reductions pending M4 |
| D43 | Fixed weighted daily target engine pending M4 |
| D44 | Legacy precision behavior inventoried; exact unrounded target engine/money presentation pending; tie rounding remains open |
| D45 | Approved absences/reduction rules pending M4 |
| D46 | Authorized agent units and primary history exist; temporary support/target adjustments pending |
| D47 | Primary-only commission attribution pending M4 |
| D48 | Retroactive target versioning/recalculation pending M4 |
| D49 | Largest-overlap reduction pending M4 |
| D50 | Reduction role policy tested; audited reduction service pending M4 |
| D51 | Independent signed adjustment balance/deduplication pending M4 |
| D52 | Rejection history/repeat suppression pending M4 |
| D53 | Legacy misleading forecast label documented for replacement; provisional actual UI/closed totals pending |
| D54 | No missing policies converted to zero; policy initialization UI/history pending |
| D55 | Notification catalog/configuration/deduplication pending M6 |
| D56 | Lima summary delivery schedules pending M6 |
| D57 | No push implemented or sensitive push sent; aggregated-only content gate remains |
| D58 | Aggregate-only TV credential/API projection implemented; fullscreen TV UI pending |
| D59 | Superadmin-issued one-unit hashed expiring/revocable device credentials; restart/negative tests; real browser/device validation pending |
| D60 | Responsive Flutter views/tables pending M5 |
| D61 | Spanish API messages; branded UI/theme persistence pending M5 |
| D62 | Backend version/ETag and polling configuration exist; frontend polling/edit preservation pending |
| D63 | Persisted source state/timestamps and missing-vs-valid-zero API; schedule-aware freshness pending M6 |
| D64 | Structured collector errors, bounded reads and last-valid preservation tested; independent retries/alerts pending M6 |
| D65 | Superadmin-only read diagnostics, no run/pause/restart routes; full scheduler next-run logs pending |
| D66 | CloudTalk source/DOM/KPIs inventoried; V2 collector parity/authentication pending |
| D67 | Dated primary assignment lookup returns unavailable for unknown history; call attribution integration pending |
| D68 | Manual exact source mappings/intervals/history/ambiguity rejection tested; collector application/review UI pending |
| D69 | Actual source repository/schema read, owner confirms operational DB; live historical coverage pending dedicated account |
| D70 | Fixed parameterized SQL, TLS/identity/grant/schema/paging/transaction/local-cache tests; root refused before network; live checks blocked |
| D71 | Independent unit D71 schedule settings validated/audited; scheduler execution pending M6 |
| D72 | V1 source files unchanged, no duplicate browser collection, no deployment; simultaneous business validation still pending |
| D73 | Autonomous incremental changes/test/fix/checkpoints/feature commits; M4–M8 not complete |
| D74 | Synthetic suites and live authorized Excel read distinguished; TiDB/browser/Databricks/device checks explicitly pending |
| D75 | Measured temporary backend startup/status HTTP latency only; representative dashboard/report CPU/memory/V1 comparison pending |
| D76 | Manual backend install/bootstrap/start/update/backup/restore/import docs; clean independent full Flutter/scheduler installation pending |
| D77 | Persistent progress/report, source path assistance and sanitized evidence; remaining external validation gates recorded |
| D78 | Business decisions unchanged; technical compatibility fixes isolated to V2 and explained; no main/deployment authorization assumed |
| D79 | Approved elevated-account exception implemented with explicit false-by-default flag, TiDB-only loading, exact registered SQL boundary and elevated-account negative tests; live validation awaits confirmed credentials file; residual risk documented |
| D80 | Owner chose half-even monetary ties; actual policy validation enforces half_even, exact cent rounding tested; historical inputs remain unset |
| D81 | Owner chose zero-target pending Superadmin review; no 0% achievement or zero payout fabricated; tests enforce pending state |
