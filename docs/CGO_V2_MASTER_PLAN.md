# CGO Call Center V2 — Master Plan

**Updated:** 2026-12-13 | **Status:** Business requirements approved through D83; implementation in Codex Local; see progress/report for verified checkpoints; production cutover not authorized
**Repository:** https://github.com/walther-leonardo/cgo_callcenter
**Production:** `main` (existing Streamlit application)
**Development branch:** `feature/cgo-v2` (created from `main` at `2f6657e93732f6d9385ac61c69a660d2c64f6d21`)
**Related system:** https://github.com/walther-leonardo/citas_motos_v2

## 1. Purpose and scope

Build a maintainable, low-cost management platform for PanaAutos Call Center in Lima, Peru. Preserve production continuity while adding independent Autos and Motos modules, near-real-time appointment and communication monitoring, effectiveness and target management, centralized administration, management access, and historical commissions. Whaticket analytics is deferred to a future release (D38). Reuse validated Python logic rather than rewrite business rules. Citas Motos V2 remains a separate transactional application. CGO is analytical; it does not book appointments or manage customer messages.

## 2. Confirmed decision register

| ID | Decision | Requirements / implications |
|---|---|---|
| D01 | Independent applications | Citas Motos V2 handles appointments; CGO handles analytics independently; D70 supersedes API-only access with dedicated read-only TiDB SQL access. No transactional writes. |
| D02 | Separate business units | Autos and Motos have distinct views and business configurations; share processing logic wherever reliable. No consolidated business dashboard required. Physical separation confirmed in D23. |
| D03 | Flutter Web + Python API | Gradual replacement of Streamlit presentation, preserving applicable Python logic. |
| D04 | Separate V2 development branch | Keep `main` available for production fixes; develop backend/frontend in `feature/cgo-v2`; review production fixes for propagation. No cutover before validation and approval. |
| D05 | Automated testing | Assistant/agent runs API tests when execution access exists; pytest and GitHub Actions proposed. User primarily validates business behavior. Cover permissions, calculations, data isolation, invalid requests, failures and regression. |
| D06 | Isolated development database | Never connect development writes to production. Use isolated copies or fixtures for testing; D16 supersedes any assumption that full legacy history must be migrated. |
| D07 | Self-hosted infrastructure | Secondary Windows laptop initially with manual startup (D76); dedicated mini PC and automated startup later. Cloudflare Tunnel; web/API available when host and internet are available. No Firebase Hosting required; Linux intended for permanent server. |
| D08 | Roles and unit permissions | Superadmin, Admin, Supervisor, Viewer. Viewer cannot export. Enforce role and unit access in API; see updated matrix and D32–D35. |
| D09 | Local authentication | Username/password, administrator-created accounts, password change at first login, admin reset, secure hashing, rate limiting, session expiry and activity logs. No mandatory 2FA for now. |
| D10 | Centralized configuration | Manage routine rules, agents, sites, goals, schedules, frequencies and notifications via web UI; validate and audit changes; apply without restart where practical. Secrets stay protected server-side. |
| D11 | Agent master | Permanent agent ID, external identifiers, primary assignment, authorized units and actual activity unit; support cross-unit work and supervisor coverage; preserve assignments/history. Separate user accounts and agent records. |
| D12 | Adjustable targets | Default and date/unit-specific adjustments; support absences, vacations, partial days and temporary support; audit changes. Separate scheduled/effective appointment targets where applicable. |
| D13 | Monthly targets and daily limits | Distribute monthly targets using fixed day weights (D43 supersedes working-hour allocation); support optional workshop/date-specific upper appointment limit and closures. CGO monitors and warns; does not block external booking systems. |
| D14 | Proportional target reduction | Full closures reduce baseline day targets; partial capacity reductions require approved percentages per D42. Preserve original and adjusted values, reason, approval and audit history. Avoid double counting overlapping restrictions. |
| D15 | Preserve effectiveness rules | Existing Streamlit matching, attribution and manual-review rules are baseline. Adapt Motos only as needed; discuss changes before implementing. Validate against legacy outputs. Do not invent new measurement-date rules. |
| D16 | Minimal data persistence | Operational flow: minutes, only current/previous operational day and restart/delta needs. No full operational history migration or historical operational reports. Effectiveness flow: Databricks, days/weeks/months, refresh at least twice daily. Maintain efficient local historical cache. |
| D17 | Rolling retention | Default seven calendar days for operational snapshots, configurable. Preserve last valid state and previous operational-day comparison even across longer closures/outages. |
| D18 | Independent fault-tolerant scheduler | Central scheduler with source-specific schedules; keep other jobs working during source failures. Expired ClearMechanic session warns and allows manual renewal. No Windows Task Scheduler dependency. Windows now, Linux later. |
| D19 | PWA and push | Responsive Flutter Web, installable PWA, desktop/mobile/TV modes, Web Push notifications. No native apps required initially. WhatsApp optional/manual sharing; no personal-account automation dependency. |
| D20 | Whaticket exclusively analytical | Future release per D38: read-only collection and KPIs; no outbound customer messaging, ticket assignment or chat management. |
| D21 | Efficient synchronization | Incremental synchronization where reliable; full snapshots where required; checkpoints after successful persistence; handle updates/cancellations, duplicates, paging, retries and reconciliation. |
| D22 | Shared SAP/Databricks effectiveness source | Both units use the same SAP tables: Autos sector 13, Motos sector 14. Parameterize sector in shared query; validate matching fields and isolation. |
| D23 | Three separate SQLite databases | config.db for shared administration; autos.db and motos.db for respective business data. Separate database sets per environment. Reuse access/processing logic. |
| D24 | Local backup only | Daily local backups of all three databases; default seven-day configurable retention, pre-migration backup, integrity checks, Superadmin-only manual backup/restore, failure alerts. External backups out of scope; disk loss risk accepted. |
| D25 | Clean initialization | No legacy database records, snapshots, manual corrections, agent configurations or targets migrated. Existing effectiveness functionality was never deployed to production (user report). Preserve matching, attribution, commission logic, manual review, and scorecard/table presentation; reconstruct history from sources. Validate parity and escalate business-rule defects before changing them. |
| D26 | Historical initialization | Start January 1, 2026 for both units, subject to reliable source coverage; process month by month, configurable starting date per unit. Retain historical effectiveness as it grows; not a rolling 12-month deletion rule. Never invent historical targets or commissions. |
| D27 | Balanced reconciliation and historical alerts | Current month at least twice daily; previous month daily; older months on demand. Preserve existing matching window; alert on detected changes after normal maturation, especially commission impact. Preserve manual corrections; source modification detection feasibility pending. |
| D28 | Monthly commission closing | Option B approved: Open (recalculate), Closed (approved amount preserved), Pending adjustment (subsequent change requires review). Analytical results may update; closed commission baseline cannot be silently overwritten. Display differences and alerts; payroll adjustments outside scope. Closing authority, timing and adjustment workflow resolved in D29–D32. |
| D29 | Controlled monthly closing | Manual closing no earlier than day 8 of following month, after successful reconciliation, resolved attribution conflicts and valid targets/policies. Authority superseded by D32: Superadmin only. Record approved amount, date and user. |
| D30 | Adjustment register | Preserve original approved amount; record agent/unit/month, recalculated amount, signed difference, reason, pending/approved/rejected status, decision user/date. Authority superseded by D32: Superadmin only. No payroll execution. |
| D31 | Independent editable commission engines | Both units start with shared legacy logic; independently editable formulas, targets, base incentives, thresholds and eligible services; preserve effective-dated policy versions. |
| D32 | Exclusive commission administration | Superadmin alone configures policies, closes periods, views adjustment register, approves/rejects adjustments and receives adjustment alerts. Monetary visibility superseded by D34. |
| D33 | Restricted formula editor | Superadmin-only mathematical expressions using allowlisted business variables and functions; validate syntax, simulate and test boundaries before activation; no arbitrary Python or code execution. Preserve policy history. |
| D34 | Roles and individual visibility | Walther = Superadmin; managers = Admin; call center supervisor = Supervisor; agents/operators = Viewer. Admin/Supervisor see agent monetary commissions and effectiveness within authorized units; Viewer only own individual results and commissions. Enforce in API, exports, push and TV. No new Operator role. |
| D35 | Viewer team awareness | Own individual indicators plus authorized unit aggregated team indicators; no peer individual results or rankings, no exports. Use existing indicators rather than adding KPIs. |
| D36 | Legacy KPI and table parity | Preserve existing Streamlit operational, CloudTalk, daily/monthly effectiveness tables, filters, classifications and chart analytical purpose. Inventory before migration. No new tracking indicators in initial release except historical commissions; Whaticket deferred per D38. |
| D37 | Distinct history boundaries | Effectiveness from 2026-01-01; commissions from 2026-11-01. Reconstruct November for review and December progress; subsequent months continue. Never assume reconstructed amount was paid or invent missing parameters. |
| D38 | Whaticket deferred | Whaticket remains read-only analytics objective for future release only; exclude all Whaticket API work, tables, jobs, dashboards, KPIs and tests from initial implementation. No speculative implementation. |

| D39 | General monthly targets | All agents in each unit serve all its workshops interchangeably. Effective appointment targets have no workshop or service-type allocation; retain existing eligibility rules. |
| D40 | Workshop capacity configuration | Independent workshop IDs, weekday/Saturday capacities and date-specific total workshop caps. Autos: San Isidro and San Miguel reference 60–70 weekdays, 30–35 Saturdays; San Lorenzo no defined ceiling. Motos: San Miguel and Surquillo same reference ranges. Exact capacities configurable, not inferred from ranges. |
| D41 | Independent commercial targets | Initial reference per agent: Autos 600, Motos 510 effective appointments/month; two agents each (team totals 1200 and 1020). Management reviewing targets; configurable, not derived from workshop capacity. |
| D42 | Approved target reductions | For temporary workshop caps or individual closures suggest proportional unit capacity loss when all needed capacities are known; authorized user approves/modifies reduction. Undefined capacity: manual reduction only. Full unit closure or non-operating holiday deducts full baseline day target. Audit all adjustments. |
| D43 | Fixed daily weights | Supersedes D13 hours-based allocation: Mon–Fri 1, Saturday 0.5, Sunday 0; calculate baseline before holiday/closure/absence reductions; no redistribution. |
| D44 | Precision | Preserve unrounded target calculations; display daily targets to one decimal, actual appointments integer, commission achievement uses unrounded adjusted target; monetary commission displayed/rounded to two decimals. D80 resolves monetary ties as half-even. |
| D45 | Approved absences | Reduce individual targets for approved vacation, medical leave, authorized personal leave and operational support, full/partial days or ranges; not unauthorized absence or inactivity. Prevent duplicate overlapping deductions. No HR attendance system. |
| D46 | Cross-unit support | Reduce primary unit target proportionally to authorized support period, no automatic target transfer or additional target; attribute actual appointments/effectiveness to activity unit and preserve historical assignments. |
| D47 | Cross-unit commission | Commission uses primary unit effectiveness and adjusted target only; supported-unit results contribute to that unit operational performance, no automatic extra commission. |
| D48 | Retroactive monthly targets | Authorized user can revise specific historical/current/future month without mandatory propagation. Preserve versions and audit, recalculate affected baseline and reapply approved adjustments; closed commission unchanged, monetary difference goes to Superadmin-only pending adjustment workflow. |

| D49 | Largest overlapping reduction | Apply only the largest approved reduction per agent/date, retaining all underlying records; never add or multiply percentages. |
| D50 | Direct operational adjustment authority | Superadmin, Admin and Supervisor may register, modify and approve target reductions within authorized units; immediate effect, mandatory reason and audit of previous/new values, actor and timestamp. Closed monetary adjustments remain Superadmin-only. |
| D51 | Independent commission adjustments | New signed difference = latest recalculated commission minus original approved amount and sum of approved adjustments. Preserve independent records; repeated identical refresh must not duplicate pending amounts. |
| D52 | Rejected adjustments | Preserve rejection and justification; no repeat pending record or alert for unchanged monetary difference; changed difference may generate a new pending adjustment. Rejections never alter approved balance. |
| D53 | Commission presentation | Show actual-to-date provisional commissions, not forecasts; historical approved totals include approved adjustments. Preserve all legacy commission calculation tables, terminology, applicable thresholds and active tier, alongside daily/monthly effectiveness tables; adjustment details Superadmin-only. |
| D54 | Historical policy initialization | Migrate legacy calculation logic; Superadmin configures applicable Autos/Motos policy parameters independently for November and December 2026 and future periods. Missing inputs show pending configuration, never fabricated zero. |
| D55 | Notification configuration | Predefined event catalog, configurable activation, recipients and delivery schedules; no custom rule engine. Superadmin/Admin configure authorized operational notifications; technical and confidential adjustment alerts remain Superadmin-only, subject to D57 content restriction. Deduplicate repeats. |
| D56 | Operational summary schedules | Independently configurable by business unit and recipient, Lima timezone. Defaults weekdays 12:00 and 19:05; Saturday 13:05 only; Sunday and non-working holidays disabled. |
| D57 | Simple push content | Push displays only aggregated operational results, no individual/financial/detail content; users enter authenticated web for details. Prior technical alerts remain Superadmin-only with brief diagnostic direction to CGO; clarify any non-operational push event before implementation. |
| D58 | General TV mode | Read-only full-screen operational dashboard, selectable Autos or Motos, existing aggregated KPIs, large readable text, auto refresh and visible last successful update; no individual or financial information, no rotation or new KPIs. Session/access mechanism resolved in D59. |

| D59 | Dedicated TV authentication | Superadmin authorizes and revokes device credentials restricted to one business unit and aggregate read-only endpoints; extended sessions survive browser restarts subject to expiration/revocation. Not a fifth role. |
| D60 | Responsive Flutter application | Single codebase, same authorized functionality desktop/mobile, responsive navigation, charts and scrollable tables; preserve all columns and indicators. Dedicated TV layout only. |
| D61 | Modern corporate visual identity | Spanish UI, PanaAutos/Honda branding, clean compact tables, consistent components, light/dark modes with persistent preference; no dashboard builder. |
| D62 | Periodic polling | No WebSockets; centrally configurable defaults: operational, CloudTalk and TV 60 seconds; effectiveness/commissions 5 minutes. Check data version before fetching, preserve filters/navigation, no auto-refresh during configuration editing; retain last valid data on failure. |
| D63 | Data freshness | Per-source last successful timestamp and status: Actualizado, Desactualizado, Sin datos, Fuera de horario. Evaluate against configured schedule; distinguish missing data from zero, preserve unaffected functionality. Technical diagnostics Superadmin only. |
| D64 | Limited automatic recovery | Default three retries after initial recoverable failure, configurable delay and source-specific constraints; prevent overlap, preserve last valid data, notify Superadmin after exhausted retries, continue normal schedule. Non-recoverable authentication/schema errors alert immediately. Manual correction on host (D65). |
| D65 | Read-only integration monitoring | Superadmin sees integration status, last success, next scheduled execution and error logs. No web controls to run, pause, resume or restart jobs; no remote commands. User intervenes remotely on mini PC/secondary laptop. Supersedes manual execution button/recovery controls in earlier proposals. |
| D66 | Preserve CloudTalk collection | Reuse existing browser-based collection, extend to Motos, preserve indicators/calculations, centrally map agents, maintain authentication on host; defer official API migration. Verify compatibility before changes. |
| D67 | CloudTalk attribution | Calls and duration attributed to primary business unit effective on call date, even during temporary support; preserve historical permanent assignment changes. Appointments/effectiveness attributed to actual unit; commission primary unit only. |
| D68 | Manual external identifier mapping | Central agent and workshop masters with immutable internal IDs, manually configured source identifiers, prefer stable IDs, validate ambiguity/duplicates and preserve mapping history. Flag unknown identifiers for review; continue valid records without misattribution. No automated matching engine. |

| D69 | Historical Motos appointments | User confirms Citas Motos V2 contains historical appointments; validate coverage and completeness from January 2026, including relevant cancellations/rescheduling and matching window. No separate legacy recovery planned. |
| D70 | Read-only TiDB integration | Supersedes D01 API-only access. Dedicated least-privilege read-only TiDB account, encrypted connection, secrets outside Git, isolated Python collector, efficient incremental SQL where reliable, local motos.db persistence; no transactional writes or live dashboard queries. |
| D71 | Independent appointment collection schedules | Autos and Motos independently configurable by Superadmin; identical defaults: weekdays 08:00–17:00 every 5 min, 17:00–19:00 every 3 min; Saturday 08:00–12:00 every 5 min, 12:00–13:00 every 3 min; outside hours disabled. America/Lima. Independent failure isolation. |
| D72 | Parallel operation and controlled migration | Preserve V1 production during V2 development/testing/business validation; avoid duplicate browser collectors and resource contention. Explicit user approval before cutover; V1 available as fallback. |
| D73 | Autonomous incremental implementation | Work implements ordered milestones M0–M8, tests, corrects failures, documents and commits validated changes to feature/cgo-v2; no routine milestone approvals. Escalate material blockers, business ambiguity, credentials, major architecture changes or production approval. |
| D74 | Hybrid testing | Use isolated simulated fixtures first; live tests when access available; distinguish PASS — Live, PASS — Simulated, FAIL and BLOCKED; required live validations before production approval. Continue independent tasks when blocked. |
| D75 | Measured performance | Measure startup, API/dashboard/filter/report latency and host resource usage when accessible; compare equivalent legacy workload where possible, investigate significant regressions, report conditions and actual results. No arbitrary latency thresholds. |
| D76 | Manual installation initially | Secondary laptop now; document reproducible manual setup, independent environments/folders, build, startup, tests, configuration, updates and recovery. No hardcoded absolute paths, mandatory Docker, automated deployment scripts or automatic service startup in initial release. Mini PC automation deferred. |
| D77 | Permanent report and collaborative live validation | Maintain docs/CGO_V2_IMPLEMENTATION_REPORT.md. Work uses authorized local project root connected to repository if available; verify local filesystem/execution access before implementation. Walther assists with credentials/authentication/actions after simulated tests; request specific intervention, evidence and verification steps. Secrets remain local. |
| D78 | Binding business scope and autonomous technical decisions | Master plan is single source of truth. Work may select libraries, implement/refactor within scope, test/debug/optimize and commit to feature/cgo-v2. Explicit approval for business rules, KPI definitions, commission formulas, permissions, major architecture, additional costs or production deployment. Document out-of-scope ideas for later; no scope creep. |
| D79 | Explicit TiDB elevated-account exception | Supersedes D70's mandatory dedicated read-only account: owner cannot create another account and explicitly authorizes the existing root account solely to retrieve Motos appointment information. Default remains a dedicated read-only account; elevated credentials require explicit local configuration. Use only predefined parameterized SELECTs, necessary metadata inspection and consistent-read transaction control; no arbitrary SQL, source DDL/DML/migrations, user/grant changes or write probes. TLS certificate/hostname verification, bounded efficient queries/timeouts and isolated local SQLite persistence remain mandatory. Credentials stay in ignored local configuration, never Flutter/API/logs/GitHub; never load unrelated Citas Motos authentication secrets. Residual risk accepted: application-level read-only behavior does not supply database-enforced protection against source modifications. Replacing root later must require credentials/configuration only. |
| D80 | Half-even monetary rounding | Owner resolves D44 tie rule: round commissions to two decimals using half-even; exact S/1.005 becomes S/1.00. Preserve unrounded target/achievement calculations until monetary rounding. |
| D81 | Zero adjusted target review | When approved reductions yield a zero adjusted monthly target, achievement and commission remain pending Superadmin review; never fabricate 0% achievement or zero payout. Actual effectiveness counts remain available. |
| D82 | Motos active appointment identity | Owner explicitly chooses each active TiDB appointments.id as a separate operational appointment, even when booking details match another ID. Exclude cancelled rows and old rescheduled rows from active counts; retain raw identities and rescheduling lineage. This adapts D15's Autos duplicate grouping for Motos only. |
| D83 | Preserve Motos service classifier | After bounded live service inspection, owner confirms the unchanged existing service classifier for Motos effectiveness/commissions. Unmatched descriptions, including otherwise unrecognized Reparaciones Generales and Otros Servicios, remain INDETERMINADO for explicit policy eligibility. No inferred Correctivo alias or automatic eligibility. |

### Permissions (D08, D32–D35, D50)

| Permission | Superadmin | Admin | Supervisor | Viewer |
|---|---|---|---|---|
| View aggregated dashboards within authorized unit(s) | Yes | Yes | Yes | Yes |
| View individual effectiveness, targets and monetary commissions | All | Authorized units | Authorized units | Own agent only |
| Configure commission policies / formulas | Yes | No | No | No |
| Close monthly commissions | Yes | No | No | No |
| View, approve or reject commission adjustments | Yes | No | No | No |
| Receive commission adjustment alerts | Yes | No | No | No |
| Export reports | Yes | Yes | Yes | No |
| Configure targets | Yes | Yes | Yes | No |
| Register, modify and approve operational reductions | Yes | Yes | Yes | No |
| View operational adjustment history | All | Authorized units | Authorized units | Own |
| Manual effectiveness corrections | Yes | Yes | Yes | No |
| Configure business rules | Yes | Yes | No | No |
| Manage regular users | Yes | Yes | No | No |
| Configure notifications | Yes | Yes | No | No |
| Configure collection schedules | Yes | No | No | No |
| View technical integration status / logs (D65) | Yes | No | No | No |
| Manage administrators | Yes | No | No | No |

Superadmin authorizes/revokes restricted TV device credentials; technical job execution and recovery are host-only (D65). No web process controls. Prevent privilege escalation; precise account provisioning and audit visibility rules remain to be specified. Bind Viewer account to its agent ID server-side, deny peer-level drilldowns and exports, and enforce unit authorization. Aggregates must not expose peer individual records. TV uses restricted read-only access; no individual or financial data in TV mode regardless of user role. Commission adjustment details are Superadmin-only even when other roles can view monetary results.

## 3. Architecture and data handling

- **Confirmed:** Flutter Web/PWA, Python backend, self-hosted local server, Cloudflare Tunnel, independent worker/scheduler, local authentication, independent development data, Autos/Motos separation.
- **Proposed technical defaults (not final approvals):** FastAPI, SQLite, APScheduler (already used in V1), Playwright, Caddy, pytest, GitHub Actions, Argon2id, WinSW on Windows and systemd on Linux (future mini PC migration only; D76 defers service automation). Validate browser automation compatibility with background services; do not assume interactive sessions work under service accounts.
- One origin for frontend/API preferred. HTTPS, restricted access, protected credentials, backup and recovery required before management rollout. Never put customer data, browser profiles, tokens or credentials in Git.
- Temporary Windows laptop/PC may be powered off or disconnected. Startup must serve last committed valid data immediately, identify stale sources, resume collection independently, calculate deltas on refresh, and never replace valid data with zeros after a failed job.
- Operational sources: ClearMechanic (Autos); read-only TiDB SQL collector for Citas Motos V2 (Motos); CloudTalk. Each has independent timestamps, checkpoints, error status and schedules. D71 confirms independent appointment collector schedules with identical 5-minute normal / 3-minute intensive defaults; verify source capacity and limits. Existing weekday hours 08:00–19:00, intensive from 17:00; Saturday 08:00–13:00, intensive from 12:00; Sunday off, all configurable.
- Effectiveness: Databricks historical initialization, current-period updates at least twice daily, previous-month daily reconciliation and on-demand historical recalculation. Historical corrections may occur; do not assume immutable source rows. Preserve V2 manual overrides, configurations and target history that cannot be reconstructed externally. D25 confirms no legacy migration.
- Keep compact operational snapshots/events sufficient for today's trend, last successful snapshot, deltas and previous operating-day same-time comparison. No long-term operational reporting. Cleanup must not remove recovery-critical data.
- Future release only (D38), not initial scope: Whaticket KPI candidates: incoming/outgoing volume, conversations, open/pending/resolved states, first/average response time, agent productivity, backlog, hourly patterns, appointment linkage only if reliably attributable. Separate bot/system events from human activity where available. No claim of inactivity merely from missing events.
- Push: operational summaries/alerts and technical alerts with configurable recipients, schedules, deduplication and restricted content; predefined catalog and schedules per D55–D57; push contains aggregated operational results only; brief Superadmin technical failure alerts retained per D57/D64; other sensitive detail in authenticated web app; event activation defaults to be configured. PWA service worker and target browser compatibility need tests, especially iOS and office TVs.

- Frontend: D60–D63 single responsive Spanish Flutter app, persistent light/dark preference, version-aware periodic polling and schedule-aware per-source freshness. D64–D65 limited retries and read-only technical monitoring; host-only manual intervention. D66–D68 preserve browser CloudTalk collection, historical primary-unit attribution and centralized manual identity mapping.

## 4. Existing production baseline — preliminary read-only review

GitHub `main` inspected during conversation; exact commit and local runtime state not pinned. Existing modules identified:

| Component | Current responsibility | Evidence status |
|---|---|---|
| `scheduler.py` | APScheduler blocking scheduler, one-minute controller review, max_instances=1, coalescing, exception handling | Source inspected |
| `controlador.py`, `actualizador.py` | Orchestration and ClearMechanic refresh | Repository listing / notes; detailed review pending |
| `database.py` | SQLite persistence for snapshots, appointment master, first detection, changes, metrics, CloudTalk, effectiveness and matching overrides | Source excerpts inspected |
| `collector.py`, `procesamiento.py`, `metricas.py` | Collection, processing and KPIs | Repository listing; detailed review pending |
| `matching_efectividad.py` | Candidate matching, commercial priorities, conflict/manual review logic | Source excerpts inspected |
| `efectividad_reportes.py` | Detail, monthly/daily scorecards, targets, accumulated performance, commissions | Source excerpts inspected |
| `actualizador_efectividad.py` | Databricks effectiveness refresh | Source excerpts inspected |
| `actualizador_cloudtalk.py`, `cloudtalk_dashboard.py` | Telephone activity | Repository listing; detailed review pending |
| `app.py` | Streamlit UI and operational reports | Source excerpts inspected |

### Known working / problematic behavior

- Existing Streamlit and Python collection system are reported in production; not independently runtime-tested in this session.
- Windows Task Scheduler previously failed per user; avoid relying on it.
- ClearMechanic session expires after hours and requires manual renewal; other jobs must continue and warn.
- Current laptop can lose connectivity or shut down; recovery from saved state is essential.
- Current configuration is scattered across Python modules; centralize in V2.
- Previous ClearMechanic column header compatibility issue was discussed; resolution not verified here.
- V2 branch and document verified through GitHub; no V2 implementation, API tests, migration or deployment verified. Existing effectiveness module was never deployed to production, per user.

## 5. Approved milestone sequence — detailed technical plan to be produced by Work

| Milestone | Deliverables | Status |
|---|---|---|
| M0 | Verify authorized local root/branch, inspect repository and source contracts, inventory legacy KPIs and tables, prepare detailed technical plan and tests | Accessible-source discovery complete; live integration validation remains gated |
| M1 | Backend, three isolated databases, authentication, permissions, configuration and test foundation | Backend foundation implemented/tested; later business configuration and UI pending |
| M2 | Autos operational monitoring and legacy parity | Partial: cache/API/export adapter, real supplied-export parity; complete monitoring acceptance pending |
| M3 | Motos read-only TiDB collector and operational parity | Live TLS/schema/index/history reads passed under D79; D82 ID projection simulated-tested; real mapped business acceptance pending |
| M4 | Historical effectiveness, targets and commissions | Exact target/policy/immutable ledger, matching cache, period coverage and source-to-ledger bridge tested; historical ingestion and full scorecard acceptance pending |
| M5 | Responsive Flutter UI and TV | Core Spanish responsive views, configuration/target/reduction/commission forms, TV and browser push implemented in part; complete UI parity/device acceptance pending |
| M6 | Notifications, scheduler reliability and read-only technical monitoring | Isolated jobs/retries/backups/retention/local reconciliation and restricted Web Push tested; remaining source jobs/live delivery pending |
| M7 | Integration, regression, security and performance tests; documentation | Incremental regression/permission/migration/fault tests pass; full live/performance acceptance pending |
| M8 | Manual installation preparation and business validation; parallel operation | Backend manual guide exists; independent complete installation and business validation pending |

D73 authorizes autonomous technical sequencing within these milestones once launched in Work. Test and document each milestone before proceeding; preserve V1. Dependency-driven ordering may be refined without changing business scope. Mini PC deployment automation and Whaticket are future work, not M8 requirements.

### Progress register
| Date | Completed | Evidence / remaining |
|---|---|---|
| 2026-12-08 | Branch and master plan created | `feature/cgo-v2` created from `2f6657e93732f6d9385ac61c69a660d2c64f6d21`; document verified at commit `fa112134a6c28f008ff7caef84513b85cb491216`. |
| 2026-12-08 | D22 recorded | Commit `2c5953317c046f77bb2e0471b026b1908ed1b381`; latest repository document blob verified as `1de2528010978333c3387da7a3c3ea2fbba37ee8`. |
| 2026-12-10 | D23–D28 confirmed; source excerpts reviewed; updated planning handoff prepared | Local Markdown delivery only; not committed. No software implementation or tests run. |
| 2026-12-10 | D29–D38 confirmed; local planning document updated | No repository changes or software tests in this session; D28 registration not independently verified. |
| 2026-12-10 | D39–D48 confirmed; local planning document updated | No repository writes or software tests; uploaded D38 plan used as baseline. |
| 2026-12-11 | D49–D58 confirmed; local planning document updated | Uploaded D48 plan used as baseline; no repository writes or software tests. |

| 2026-12-11 | D59–D68 confirmed; local planning document updated | Uploaded D58 plan used as baseline; decision register and handoff sections updated; no repository writes or software tests. |

| 2026-12-13 | D69–D78 confirmed; final planning document updated | Local D68 document used as baseline; no repository writes or software tests; implementation launch remains to be carried out in Work. |

## 6. Validation register

| ID | Validation | Status / evidence |
|---|---|---|
| V01 | Production repository listing and selected source excerpts | Completed, read-only inspection; not a full audit |
| V02 | Actual legacy runtime and KPI baseline | Not run |
| V03 | TiDB read-only SQL contract, including changes/cancellations | Not verified |
| V04 | Databricks schemas and effectiveness rules for both units | Not verified in full |
| V05 | CloudTalk capabilities/rate limits (Whaticket deferred) | Not verified in full |
| V06 | Automated API and permissions tests | Not implemented or run |
| V07 | Scheduler isolation, retries, restart/cache and expired sessions | Not run |
| V08 | Target adjustments, retention and legacy effectiveness parity | Not run |
| V09 | PWA/push and target TV/mobile browsers | Not run |
| V10 | Backup/restore, deployment and security | Not run |

Record real test commands, environment, commit, pass/fail counts and evidence here once available. Never describe unexecuted tests as passing.

## 7. Implementation verification dependencies (not authorization to invent business rules)

- D22 confirms Motos source; verify actual sector filters, matching fields, historical appointment coverage and exact V1 month attribution.
- Verify TiDB tables/columns, read-only grants, encrypted connectivity, indexed queries, update timestamps, cancellation and rescheduling behavior; inspect actual CloudTalk contracts (Whaticket deferred).
- D23 confirms physical segmentation; finalize schemas, cross-database references and recovery consistency.
- D39–D48 resolve target allocation, day weights, precision, approved reductions, support and retroactivity. D49–D50 resolve overlap and authority. Remaining: zero-target achievement behavior and exact historical target inputs (especially November).
- D25 confirms clean start; no legacy records migrated. Verify historical source coverage and commission configuration availability.
- Closing authority/date, adjustment workflow and visibility confirmed D29–D35; specify formula variable/function allowlist, activation/versioning, rounding, historical policy inputs, historical input availability, pending adjustment supersession/concurrency details, alert detection of older source changes and handling of aggregate privacy in small teams.
- D55–D58 define notification configuration, operational summary schedules, push privacy and TV content. Finalize event activation defaults within D57/D64 privacy limits, TV credential expiry duration, secure provisioning/revocation details and device compatibility (D59 confirms restricted extended sessions).
- Verify manual startup on Windows, backups, restore and browser session renewal. Automated service startup/Linux migration are deferred.
- Work must verify local execution access and source contracts, finalize detailed technical design/test plan, and escalate material business ambiguities. No production changes before approval.

## 8. Session handoff and maintenance protocol

**Last confirmed decision:** D83 preserves the existing Motos service classifier/INDETERMINADO eligibility. D82 active IDs, D81 zero-target review, D80 half-even and D79 default-off elevated TiDB exception remain approved.
**Current phase:** Codex Local implementation resumed from the existing branch; backend foundation and partial Autos/Motos source work implemented. Detailed evidence and unfinished gates are in the progress/report documents.
**Next action:** Resume the exact checkpoint and next action in docs/CGO_V2_IMPLEMENTATION_PROGRESS.md; reuse saved validated source findings, complete outstanding integrations/UI/acceptance. TiDB live reads already passed under D79. No production cutover authorized.

For each future session:
1. Read this file first; consult only relevant source files or earlier context if needed to resolve gaps. Treat it as a working record, not a substitute for current code or security checks.
2. Append confirmed decisions with stable IDs; identify proposals separately. Supersede outdated decisions explicitly.
3. Update roadmap and validation register after meaningful work. Record commands/results, failed attempts, blockers, actual changes and next action; do not mark tasks done without evidence.
4. Keep the document concise and avoid sensitive information. Link detailed design/test evidence when it becomes necessary.
5. Once the V2 branch exists, maintain this record at `docs/CGO_V2_MASTER_PLAN.md` in that branch. Do not commit it to production `main` without explicit agreement.

**Document delivery status:** Repository baseline D22 previously verified; this local update includes D01–D78 for user transfer to Work chat. Latest repository revision has not been verified in this session; reconcile any newer repository edits before registration. No repository edits in this batch. Business requirements approved; actual implementation and production deployment are separate steps.


## 9. Implementation handoff specification (approved business scope; execution starts in Work)

The following six sections consolidate approved execution requirements. D78 governs scope; Work may resolve routine reversible technical details autonomously after launch. Escalate material business ambiguities rather than inventing rules. Production cutover requires separate explicit approval.

### 9.1 Context and objective

Current production: Streamlit operational Autos monitoring, Python collection and SQLite persistence. Effectiveness/commission code exists but was never deployed to production (user confirmation). V2 adds independent Autos/Motos dashboards, effectiveness and commission management, centralized configuration, role-based access, historical commissions, responsive PWA/TV and notifications. Keep existing production independently maintainable. Exclude Whaticket integration and new tracking KPIs other than historical commissions; exclude legacy data migration, historical operational reporting, booking or customer chat management, native apps, mandatory 2FA, external backups, automatic personal WhatsApp messaging and payroll processing. No production cutover without approval.

### 9.2 Architecture and affected files

Confirmed: Flutter Web/PWA, Python API, independent scheduler, three SQLite databases per isolated environment, self-hosted secondary Windows laptop with manual setup/startup initially, Cloudflare Tunnel; mini PC automation and eventual Linux migration deferred. Proposed paths: `backend/` (API, services, integrations, persistence, tests), `frontend/` (Flutter lib, assets, tests), `docs/`, `.github/workflows/`. Inspect current imports and preserve existing modules wherever practical: `matching_efectividad.py`, `efectividad_reportes.py`, `actualizador_efectividad.py`, `database.py`, `collector.py`, `procesamiento.py`, `metricas.py`, `scheduler.py`, `controlador.py`, `actualizador.py`, `actualizador_cloudtalk.py`, `cloudtalk_dashboard.py`, `app.py`, Databricks diagnostic scripts and dependencies. Proposed dependencies remain those listed in section 3; verify versions and browser compatibility. Environment-variable names are not approved contracts; inventory existing settings first and document actual names for environment selection, database paths, source URLs/tokens, TiDB read-only host/port/database/user/password and TLS settings, session secret, Databricks access and Web Push keys in a secrets-free example file. Never commit real credentials or profiles. Keep unit identity explicit in API and cross-database references; SQLite cannot enforce ordinary cross-file foreign keys, so validate references in application services and test restore consistency.

### 9.3 Functional requirements and business rules

- Startup: load last valid committed state before remote refresh; show freshness and unavailable states; failed imports never replace valid data with zeros. Independent jobs, retry recoverable failures, alert on expired sessions, prevent overlapping executions. Preserve only operational data needed for today, previous operating day, deltas and recovery; default seven-day cleanup with exceptions for last valid state.
- Clean start: initialize schemas and configuration from scratch; historical effectiveness beginning 2026-01-01 only where reliable source inputs exist. Historical appointments may need to come from source systems, not old snapshots. Absence of data is not zero. No historical targets or commissions without valid configuration.
- Effectiveness baseline verified in `matching_efectividad.py` (`clasificar_nivel`, lines 19–55): difference = attendance date minus scheduled appointment date, in calendar days. N1 = 0; N2 = -1 or +1..+3; N3 = -4..-2 or +4..+7; otherwise ineligible. Candidates match normalized plate. Preserve one-to-one matching and optimization hierarchy: maximize total matches, then N1, then minimize N3, then temporal distance, business priority and deterministic tie-break. Same-agent equivalent candidates: later scheduled time for N1, unique preventive candidate, earliest creation, smaller appointment number. Different-agent conflicts may require manual review. Inspect full code before asserting exact behavior; preserve manual overrides.
- `actualizador_efectividad.py` currently recalculates current month plus seven previous days, with additional attendance context. V2 current month twice daily minimum, previous month daily, older months on demand. Include cross-month context for both appointments and attendance, avoid duplicates and ensure global matching parity across partitions; do not blindly treat seven days as sufficient for all chained conflicts. Compare prior and new results; alert on detected changes after maturation (scheduled date +7 calendar days, exact cutoff/time semantics to confirm), including changed attribution or commission impact. Detection of changes outside scanned months depends on reliable source change tracking; explicitly report coverage gaps. Deduplicate alerts. Preserve previous valid results on failure.
- Commission: preserve `calcular_comision_agente` and its dependencies, including current TODOS filter and eligible service-type configuration; inspect exact tiers, rounding, date attribution and missing-configuration behavior before implementing. Existing code is reference, not proof of correctness. Preserve table/scorecard information hierarchy and formulas. Open commissions recalculate; closed baseline is immutable under automatic updates; new results produce a pending adjustment and difference, with original amount retained. Payroll is out of scope. Closing is Superadmin-only after day 7 of following month, successful reconciliation, resolved conflicts and valid configuration; record immutable approved baseline. Adjustment register is Superadmin-only with signed differences and pending/approved/rejected decisions. Historical commissions start 2026-11-01, November reconstructed for review and December progress; no commission before November. Independent effective-dated policy/formula per unit, restricted expression evaluator (no eval/exec or arbitrary code), validated syntax, allowlisted variables/functions, simulation and boundary tests before activation. Exact formula grammar and monetary rounding tie-breaking pending; D51–D52 define adjustment delta and rejection deduplication; use unrounded adjusted targets for achievement and primary-unit-only commission attribution (D44, D47). Monetary results visible to Admin/Supervisor within authorized units and Viewer for own agent only; no adjustment detail outside Superadmin. Preserve existing daily/monthly effectiveness tables and existing tracking KPIs; inventory all legacy views and filters before migration; no Whaticket or speculative KPIs. Do not assume closed means paid.
- Monthly targets and capacity per D39–D50 supersede earlier allocation assumptions. Set general per-agent monthly effective target T; standard day weight w=1 Mon–Fri, 0.5 Saturday, 0 Sunday. Baseline daily target = T × w / sum of standard weights across month, before closure/holiday/absence exceptions. Do not redistribute lost targets. Zero denominator requires explicit unavailable handling. Temporary workshop cap is a total for that workshop, not per agent; suggested unit reduction = (normal total capacity − restricted total capacity) / normal total capacity when all capacities are defined and denominator positive; otherwise manual only. Suggestions are not approved deductions. Record date, workshop/unit, capacity values, reason, approved percentage, user and timestamp. Full unit closure/non-operating holiday deducts full baseline day. Individual approved absence/support reduces primary target proportionally; no transfer, activity belongs to actual unit. Preserve unrounded daily and accumulated calculations, show daily targets to one decimal and money to two decimals. D49: adjusted daily target = baseline × (1 − largest approved reduction fraction); retain all underlying records. D50: Superadmin/Admin/Supervisor can directly approve operational reductions with reason and audit, within authorized units. Version monthly target modifications, reapply existing approved exceptions and route closed-period monetary changes to adjustment register. No workshop/service target allocations. Initial targets/capacities in D39–D41 are configurable references, not hardcoded historical facts. Permissions per matrix; Viewer cannot export. Backup three databases daily, local only, retention seven days default, integrity checks, pre-migration backup, Superadmin restore, alerts. Restore must not leave cross-file data inconsistent. Protect customer data and password hashes.

- D51–D54: calculate signed adjustment against original approved amount plus all approved adjustments; never duplicate identical pending or rejected differences. Preserve rejection reasons; a changed monetary difference can trigger new review. Ensure stale pending records cannot be approved against obsolete calculation (technical design pending). Present provisional actual-to-date commissions, historical approved totals including approved adjustments, no forecasts. Preserve all legacy commission calculation tables and active thresholds; use selected month policy. Superadmin configures historical policies for November/December independently by unit; missing inputs are pending configuration.
- D55–D58: predefined notification catalog, configurable operational schedules/recipients by unit, defaults weekdays 12:00/19:05 and Saturday 13:05, no Sunday/non-working holiday summaries; America/Lima. Push content aggregated operational results only; no individual or financial data. Technical alerts Superadmin-only, brief direction to authenticated diagnostics; clarify non-operational push scope. TV read-only full-screen, selected unit, existing aggregate operational KPIs, readable typography, automatic refresh, last successful update, no rotation or individual/financial detail. TV restricted device authentication confirmed in D59.

- D59–D68: D59: Superadmin authorizes and revokes device credentials restricted to one business unit and aggregate read-only endpoints; extended sessions survive browser restarts subject to expiration/revocation. Not a fifth role.
- D60: Single codebase, same authorized functionality desktop/mobile, responsive navigation, charts and scrollable tables; preserve all columns and indicators. Dedicated TV layout only.
- D61: Spanish UI, PanaAutos/Honda branding, clean compact tables, consistent components, light/dark modes with persistent preference; no dashboard builder.
- D62: No WebSockets; centrally configurable defaults: operational, CloudTalk and TV 60 seconds; effectiveness/commissions 5 minutes. Check data version before fetching, preserve filters/navigation, no auto-refresh during configuration editing; retain last valid data on failure.
- D63: Per-source last successful timestamp and status: Actualizado, Desactualizado, Sin datos, Fuera de horario. Evaluate against configured schedule; distinguish missing data from zero, preserve unaffected functionality. Technical diagnostics Superadmin only.
- D64: Default three retries after initial recoverable failure, configurable delay and source-specific constraints; prevent overlap, preserve last valid data, notify Superadmin after exhausted retries, continue normal schedule. Non-recoverable authentication/schema errors alert immediately. Manual correction on host (D65).
- D65: Superadmin sees integration status, last success, next scheduled execution and error logs. No web controls to run, pause, resume or restart jobs; no remote commands. User intervenes remotely on mini PC/secondary laptop. Supersedes manual execution button/recovery controls in earlier proposals.
- D66: Reuse existing browser-based collection, extend to Motos, preserve indicators/calculations, centrally map agents, maintain authentication on host; defer official API migration. Verify compatibility before changes.
- D67: Calls and duration attributed to primary business unit effective on call date, even during temporary support; preserve historical permanent assignment changes. Appointments/effectiveness attributed to actual unit; commission primary unit only.
- D68: Central agent and workshop masters with immutable internal IDs, manually configured source identifiers, prefer stable IDs, validate ambiguity/duplicates and preserve mapping history. Flag unknown identifiers for review; continue valid records without misattribution. No automated matching engine.

- D69–D71: user confirms historical Motos appointments exist; verify actual coverage, completeness and boundary inputs. Dedicated read-only TLS TiDB collector supersedes Motos API access; use incremental extraction only when reliable, reconcile deletions/cancellations/rescheduling, never query TiDB from dashboard requests. Separate local cache and source health. Identical default appointment schedules per D71, independently configurable.
- D72: parallel V1/V2 validation with no unnecessary duplicate authenticated browser collections; avoid impacting production or sharing writable databases. Use read-only exports/fixtures or a validated non-interfering collection strategy. V1 remains fallback; no cutover without approval.
- D76: manual installation/startup/update/recovery on secondary laptop; any directory with isolated DB paths and virtual environment. Automated deployment/service startup deferred to mini PC. No mandatory Docker.

### 9.4 Data/API/schema contracts (conceptual, not final)

| Contract | Confirmed / proposed behavior | Pending verification |
|---|---|---|
| Databricks | shared SAP tables, sector 13 Autos / 14 Motos; parameterized sector and period | exact tables, fields, query predicates, timestamps, source coverage and matching identifiers |
| Appointments | ClearMechanic Autos; dedicated read-only TiDB SQL Motos; local persistence only | actual SQL schema, history, cancellation/update semantics, stable keys/checkpoints, TLS, read-only grants, indexed bounded queries and connection limits |
| Matching inputs | normalized plate, appointment ID/number, scheduled date/time, creation time, agent, motives; presence ID, visit date, source | exact types, nulls, time zones, identifiers, source mappings |
| Matching output | appointment/presence association, level, delta days, agent, conflict/manual status | exact legacy columns, scorecard and commission schema |
| Shared config DB | users, roles/unit access, restricted TV device credentials, agent/workshop masters and versioned source mappings, targets, schedules, capacity, notifications, versioned commission policies, audit | exact tables, constraints, versioning |
| Unit DBs | operational snapshots/events, effectiveness detail, synchronization state; commission baseline/adjustment records and historical policy references | exact table definitions, placement and references |
| API | authenticated unit-scoped reads, authorized configuration writes, exports, read-only freshness/diagnostics and authorized business review actions (no job execution or remote process control) | routes, request/response schemas, HTTP status conventions; specify before coding |

No invented endpoints or SQL columns. TiDB uses least privilege by default, with D79's explicit elevated-account exception, bounded reads and verified source keys; no source DDL/DML or unapproved source changes. Validate grants without attempting destructive writes. Work agent must inspect actual source contracts and produce explicit schemas and fixtures for approval where business semantics differ. Use Lima time for business dates; verify timestamp conversion against existing rules.

### 9.5 Autonomous testing plan

Proposed pytest, Flutter tests and GitHub Actions; actual commands must be documented from the implemented repository. Use isolated temporary DB sets and sanitized/synthetic fixtures; never write to production. Before delivery execute:

| Test suite | Acceptance criteria |
|---|---|
| Legacy reference parity | identical inputs produce equivalent matching, attribution, scorecards, commission tiers/rounding and table data, except explicitly approved changes; document any baseline defects |
| Matching boundaries | test -5, -4, -2, -1, 0, +1, +3, +4, +7, +8; expected levels as in 9.3; test cross-month/year, overlapping candidates, duplicates, manual review/overrides and partition parity |
| Reconciliation/commission | repeated refresh is idempotent; late additions/removals/reassignments generate deduplicated alerts; closed approved amount unchanged, difference correct; day 7 closing denied/day 8 allowed only after prerequisites; non-Superadmin closing/adjustment denied; test formula invalid syntax, forbidden code, division by zero, thresholds and policy isolation/versioning; no invented commission when inputs missing; older unscanned months explicitly marked; approved adjustment baseline, negative differences, repeated pending/rejected refresh deduplication and changed differences; historical missing-policy state |
| Data isolation/auth | unit filters and role permissions enforced server-side, Viewer export denied, peer individual access denied, own results allowed, Admin/Supervisor authorized unit monetary access allowed, Superadmin-only commission administration and adjustment alerts, unauthorized accesses rejected, separate dev/test/prod paths, no secret exposure |
| Scheduler/cache | simulate expired session, timeout, invalid file, overlap, interrupted writes, restart and stale data; unaffected jobs continue; previous valid data remains; test three bounded retries, immediate non-recoverable alert, deduplication, resumed normal schedule, schedule-aware freshness and absence of web recovery endpoints |
| Targets/capacity | test weekday/Saturday weights and exact monthly sum, holiday/full closure without redistribution, workshop cap suggestion and manual approval, undefined capacity, overlapping partial reductions (largest only), authorized direct adjustment audit, unauthorized absence, cross-unit support and primary-only commission, unrounded achievement, retroactive month isolation and immutable closed commission |
| Backup/restore | daily/pre-migration backups valid; restore on temporary environment preserves all three DB relationships; retention and permission tests pass; failure alerts visible |
| Integration contracts | mocked tests plus read-only live checks where authorized; pagination, cancellation, source isolation and checkpoint recovery; missing credentials explicitly blocked; verify CloudTalk browser collection parity, primary-unit assignment on call date, temporary support, duplicate/unknown identifier handling and historical mapping changes |
| Flutter/PWA/TV | test navigation, responsive layouts, role restrictions, stale indicators, scorecard parity, install/push and target browsers where environment permits; verify configurable Lima schedules, no duplicate notifications, no individual/financial push content, TV aggregate-only read-only access and stale timestamp, no rotation; verify TV credential revocation/expiry, browser restart, denied non-aggregate endpoints, responsive full table content, persistent theme, version-aware polling and preservation of edits/filters |

Record command, environment, commit, pass/fail/skip totals and actual evidence; do not claim unrun live/device tests passed. No critical regression, security failure or unresolved business-rule discrepancy before acceptance. User reviews business behavior and final rollout.

Additional acceptance gates (D72–D75): preserve all existing indicators/tables/filters/calculations except approved changes; verify historical coverage and commission policy initialization; test TiDB collector using fixtures and authorized live read-only checks, including TLS, grants, cancellation/update reconciliation, missing history, retry/checkpoint and isolation. Measure startup, dashboard/API/filter, monthly effectiveness and historical commission report latency, plus CPU/memory on accessible host; record workload, dataset, environment, actual measurements and equivalent V1 comparison where available. Investigate significant regressions; no invented thresholds. Validate manual installation in a clean independent directory and parallel operation without disrupting V1. Required live checks must pass before production approval. Record each test as PASS — Live, PASS — Simulated, FAIL or BLOCKED (and explicitly note not-run checks); simulated success is not live validation.

### 9.6 Work protocol and final delivery

1. Verify access to the authorized local project root on Walther's secondary laptop, Git branch/remote, worktree status, and actual local execution capability. GitHub connector access is not proof of local access. Reconcile latest repository plan and preserve unrelated changes. If local access is unavailable, explicitly report the blocker and request the minimum action needed; do not claim local execution. No production writes.
2. Execute M0–M8 autonomously once launched by the user in Work. Inspect existing code, inventory legacy UI/KPIs, specify real contracts, schemas, exact paths, dependencies, environment variables and test commands. Use safe reversible technical defaults; implement/test/debug/retest per milestone, document evidence and commit validated changes to feature/cgo-v2. No routine approval gates between milestones. Do not silently alter business semantics.
3. Use isolated fixtures first, then authorized live tests. If credentials/authentication/connectivity are missing, state integration, successful simulated checks, exact required user action, and verification procedure. Walther is available to assist. Keep secrets in local secure configuration, never Git or unnecessary chat. Continue unrelated work when blocked. Escalate material business ambiguity, security/permission changes, major architecture, costs, destructive operations and production deployment; no bypassing permissions or fabricating success.
4. Provide manual Windows installation documentation for arbitrary independent folders: clone/branch, Python venv/dependencies, Flutter dependencies/build, environment configuration and credentials, three SQLite database initialization, backend/frontend/scheduler startup, external integrations, tests, safe update/backup/restore and troubleshooting. No hardcoded absolute paths or mandatory deployment scripts/Docker. Document Cloudflare Tunnel configuration as applicable; automatic startup and mini PC automation are future work.
5. Maintain `docs/CGO_V2_IMPLEMENTATION_REPORT.md` with executive summary, decision-by-decision traceability, final architecture and data flows, file changes, exact executed test commands/environments/counts/evidence, live vs simulated vs failed/blocked results, actual performance measurements, security validation, known limitations/technical debt, installation guide references, required user actions, quick independent review steps with expected outcomes, branch and validated commit references, rollback/recovery guidance. Provide executive summary in Work chat. Never equate completed code with validated production readiness.
6. Preserve V1 throughout development and parallel validation. Only Walther can approve production cutover after mandatory live checks and business review. Record future improvements outside this release without implementing them. Master plan is binding for business rules; D78 grants technical autonomy only within scope.

Planning completed through D78 on 2026-12-13. This document is the final planning handoff, not evidence of completed implementation. Register it on the feature branch through Work; no repository writes performed in this planning update. Any subsequent business changes require explicit approval and a new recorded decision. Whaticket, automated deployment and remote recovery controls remain deferred.
