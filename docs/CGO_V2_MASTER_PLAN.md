# CGO Call Center V2 — Master Plan

**Updated:** 2026-12-08 | **Status:** Requirements discovery; design not yet approved
**Repository:** https://github.com/walther-leonardo/cgo_callcenter
**Production:** `main` (existing Streamlit application)
**Development branch:** `feature/cgo-v2` (created from `main` at `2f6657e93732f6d9385ac61c69a660d2c64f6d21`)
**Related system:** https://github.com/walther-leonardo/citas_motos_v2

## 1. Purpose and scope

Build a maintainable, low-cost management platform for PanaAutos Call Center in Lima, Peru. Preserve production continuity while adding independent Autos and Motos modules, near-real-time appointment and communication monitoring, effectiveness and target management, centralized administration, management access, and Whaticket analytics. Reuse validated Python logic rather than rewrite business rules. Citas Motos V2 remains a separate transactional application. CGO is analytical; it does not book appointments or manage customer messages.

## 2. Confirmed decision register

| ID | Decision | Requirements / implications |
|---|---|---|
| D01 | Independent applications | Citas Motos V2 handles appointments; CGO consumes its API and handles analytics. No direct dependency on its production database. |
| D02 | Separate business units | Autos and Motos have distinct views and business configurations; share processing logic wherever reliable. No consolidated business dashboard required. Physical database layout by unit not yet decided in this conversation. |
| D03 | Flutter Web + Python API | Gradual replacement of Streamlit presentation, preserving applicable Python logic. |
| D04 | Separate V2 development branch | Keep `main` available for production fixes; develop backend/frontend in `feature/cgo-v2`; review production fixes for propagation. No cutover before validation and approval. |
| D05 | Automated testing | Assistant/agent runs API tests when execution access exists; pytest and GitHub Actions proposed. User primarily validates business behavior. Cover permissions, calculations, data isolation, invalid requests, failures and regression. |
| D06 | Isolated development database | Never connect development writes to production. Use isolated copies or fixtures for testing; D16 supersedes any assumption that full legacy history must be migrated. |
| D07 | Self-hosted infrastructure | Dedicated mini PC, Cloudflare Tunnel, web/API available 24/7 when server and internet are available; configurable collection hours. No Firebase Hosting required. Windows temporarily, Linux intended for permanent server. |
| D08 | Roles and unit permissions | Superadmin, Admin, Supervisor, Viewer. Viewer cannot export. Enforce role and unit access in API. See permissions matrix. |
| D09 | Local authentication | Username/password, administrator-created accounts, password change at first login, admin reset, secure hashing, rate limiting, session expiry and activity logs. No mandatory 2FA for now. |
| D10 | Centralized configuration | Manage routine rules, agents, sites, goals, schedules, frequencies and notifications via web UI; validate and audit changes; apply without restart where practical. Secrets stay protected server-side. |
| D11 | Agent master | Permanent agent ID, external identifiers, primary assignment, authorized units and actual activity unit; support cross-unit work and supervisor coverage; preserve assignments/history. Separate user accounts and agent records. |
| D12 | Adjustable targets | Default and date/unit-specific adjustments; support absences, vacations, partial days and temporary support; audit changes. Separate scheduled/effective appointment targets where applicable. |
| D13 | Monthly targets and daily limits | Distribute monthly targets across scheduled working hours; support optional workshop/date-specific upper appointment limit and closures. CGO monitors and warns; does not block external booking systems. |
| D14 | Proportional target reduction | Approved full closures and partial capacity reductions proportionally reduce monthly targets. Preserve original and adjusted values, reason, approval and audit history. Avoid double counting overlapping restrictions. |
| D15 | Preserve effectiveness rules | Existing Streamlit matching, attribution and manual-review rules are baseline. Adapt Motos only as needed; discuss changes before implementing. Validate against legacy outputs. Do not invent new measurement-date rules. |
| D16 | Minimal data persistence | Operational flow: minutes, only current/previous operational day and restart/delta needs. No full operational history migration or historical operational reports. Effectiveness flow: Databricks, days/weeks/months, refresh at least twice daily. Maintain efficient local historical cache. |
| D17 | Rolling retention | Default seven calendar days for operational snapshots, configurable. Preserve last valid state and previous operational-day comparison even across longer closures/outages. |
| D18 | Independent fault-tolerant scheduler | Central scheduler with source-specific schedules; keep other jobs working during source failures. Expired ClearMechanic session warns and allows manual renewal. No Windows Task Scheduler dependency. Windows now, Linux later. |
| D19 | PWA and push | Responsive Flutter Web, installable PWA, desktop/mobile/TV modes, Web Push notifications. No native apps required initially. WhatsApp optional/manual sharing; no personal-account automation dependency. |
| D20 | Whaticket exclusively analytical | Read-only collection and KPIs; no outbound customer messaging, ticket assignment or chat management. |
| D21 | Efficient synchronization | Incremental synchronization where reliable; full snapshots where required; checkpoints after successful persistence; handle updates/cancellations, duplicates, paging, retries and reconciliation. |

| D22 | Shared SAP/Databricks effectiveness source | User confirms both units use the same SAP tables: Autos sector 13, Motos sector 14. Parameterize sector in shared query; validate matching fields and sector isolation before implementation. |

### Permissions (D08)

| Permission | Superadmin | Admin | Supervisor | Viewer |
|---|---|---|---|---|
| View dashboards within authorized unit(s) | Yes | Yes | Yes | Yes |
| Export reports | Yes | Yes | Yes | No |
| Configure targets | Yes | Yes | Yes | No |
| Manual effectiveness corrections | Yes | Yes | Yes | No |
| Configure business rules | Yes | Yes | No | No |
| Manage regular users | Yes | Yes | No | No |
| Configure notifications | Yes | Yes | No | No |
| Configure collection schedules | Yes | No | No | No |
| Manage integrations / server health | Yes | No | No | No |
| Manage administrators | Yes | No | No | No |

Prevent privilege escalation; precise account provisioning and audit visibility rules remain to be specified. TV uses restricted read-only access.

## 3. Architecture and data handling

- **Confirmed:** Flutter Web/PWA, Python backend, self-hosted local server, Cloudflare Tunnel, independent worker/scheduler, local authentication, independent development data, Autos/Motos separation.
- **Proposed technical defaults (not final approvals):** FastAPI, SQLite, APScheduler (already used in V1), Playwright, Caddy, pytest, GitHub Actions, Argon2id, WinSW on Windows and systemd on Linux. Validate browser automation compatibility with background services; do not assume interactive sessions work under service accounts.
- One origin for frontend/API preferred. HTTPS, restricted access, protected credentials, backup and recovery required before management rollout. Never put customer data, browser profiles, tokens or credentials in Git.
- Temporary Windows laptop/PC may be powered off or disconnected. Startup must serve last committed valid data immediately, identify stale sources, resume collection independently, calculate deltas on refresh, and never replace valid data with zeros after a failed job.
- Operational sources: ClearMechanic (Autos); Citas Motos V2 API (Motos); CloudTalk; Whaticket. Each has independent timestamps, checkpoints, error status and schedules. Default 5-minute normal / 3-minute intensive intervals are proposals based on current scheduling; verify source capacity and limits. Existing weekday hours 08:00–19:00, intensive from 17:00; Saturday 08:00–13:00, intensive from 12:00; Sunday off, all configurable.
- Effectiveness: Databricks historical initialization, current-period updates at least twice daily, recent closed-period reconciliation and on-demand historical recalculation. Historical corrections may occur; do not assume immutable source rows. Preserve V2 manual overrides, configurations and target history that cannot be reconstructed externally. Confirm legacy override migration needs separately.
- Keep compact operational snapshots/events sufficient for today's trend, last successful snapshot, deltas and previous operating-day same-time comparison. No long-term operational reporting. Cleanup must not remove recovery-critical data.
- Whaticket KPI candidates: incoming/outgoing volume, conversations, open/pending/resolved states, first/average response time, agent productivity, backlog, hourly patterns, appointment linkage only if reliably attributable. Separate bot/system events from human activity where available. No claim of inactivity merely from missing events.
- Push: operational summaries/alerts and technical alerts with configurable recipients, schedules, deduplication and restricted content; exact event catalog pending. PWA service worker and target browser compatibility need tests, especially iOS and office TVs.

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
- V2 branch and documentation placement verified at GitHub; no V2 implementation, API tests, migration or deployment yet.

## 5. Proposed roadmap — not yet approved implementation plan

| Phase | Deliverables | Status |
|---|---|---|
| 0. Requirements and discovery | Decision register, inspect source contracts and existing rules, resolve open questions, compare architecture approaches, approve design | In progress |
| 1. Foundation | Create/verify V2 branch, isolated environment and DB, API skeleton, Flutter skeleton, authentication/RBAC, test harness/CI, configuration foundation | Branch and plan placement completed; software implementation not started |
| 2. Operational monitoring | Normalize sources, Autos parity, Motos API adapter, rolling snapshots, deltas, startup cache, independent scheduler and freshness | Not started |
| 3. Performance | Databricks effectiveness, preserve attribution, scorecards, target distribution, capacity adjustments, agent master, manual review | Not started |
| 4. Communication analytics | CloudTalk parity, Whaticket integration, activity timeline and verified KPI definitions | Not started |
| 5. Management experience | Desktop/mobile/TV layouts, PWA installability, Web Push, restricted access, export rules | Not started |
| 6. Operational readiness | Security review, backup/restore, Windows process supervision, Linux migration plan, end-to-end validation and approved cutover | Not started |

Sequence is provisional; finalize after design approval. Existing production remains operational and independently maintainable throughout.

### Progress register

| Date | Work completed | Evidence / remaining work |
|---|---|---|
| 2026-12-08 | Created `feature/cgo-v2` from `main` at `2f6657e93732f6d9385ac61c69a660d2c64f6d21` and placed this decision record at `docs/CGO_V2_MASTER_PLAN.md`. | Verified committed file content at `fa112134a6c28f008ff7caef84513b85cb491216`; branch was one commit ahead of `main`, with only this document added. Design discovery and all software phases remain open. |

## 6. Validation register

| ID | Validation | Status / evidence |
|---|---|---|
| V01 | Production repository listing and selected source excerpts | Completed, read-only inspection; not a full audit |
| V02 | Actual legacy runtime and KPI baseline | Not run |
| V03 | Citas Motos V2 API contract, including changes/cancellations | Not verified |
| V04 | Databricks schemas and effectiveness rules for both units | Not verified in full |
| V05 | Whaticket and CloudTalk API capabilities/rate limits | Not verified in full |
| V06 | Automated API and permissions tests | Not implemented or run |
| V07 | Scheduler isolation, retries, restart/cache and expired sessions | Not run |
| V08 | Target adjustments, retention and legacy effectiveness parity | Not run |
| V09 | PWA/push and target TV/mobile browsers | Not run |
| V10 | Backup/restore, deployment and security | Not run |

Record real test commands, environment, commit, pass/fail counts and evidence here once available. Never describe unexecuted tests as passing.

## 7. Open questions / dependencies

- Motos effectiveness source confirmed (D22); verify sector filters, available matching fields, current V1 exact rules and month attribution before changing anything.
- Verify Motos API filtering, update timestamps, cancellation and rescheduling behavior; inspect actual Whaticket/CloudTalk contracts.
- Decide exact physical database segmentation for Autos/Motos and shared configuration, separately from already agreed dev/prod isolation.
- Define workshop-level target allocation and proportional capacity calculation (including shared agents, working hours, overlapping restrictions, rounding and retroactive adjustments).
- Decide whether any irreplaceable legacy manual corrections/targets must be migrated despite no full operational history migration.
- Define management notification triggers, recipients, confidentiality and TV session behavior.
- Verify secure process startup on Windows and Linux, backups, restore and browser session renewal.
- Finalize design alternatives, approved architecture and detailed implementation/testing plan. No production changes before approval.

## 8. Session handoff and maintenance protocol

**Last confirmed decision:** D22, shared SAP/Databricks effectiveness source (Autos 13, Motos 14).
**Current phase:** Requirements discovery / Grill Me; branch and plan setup complete, software implementation not started. One material question at a time, reuse existing answers, provide a recommendation and rationale.
**Next recommended action:** Resolve physical database segmentation for Autos/Motos and shared configuration. Inspect Databricks integration and Motos API contract to validate D22; then settle remaining material decisions, approve design and write implementation plan.

For each future session:
1. Read this file first; consult only relevant source files or earlier context if needed to resolve gaps. Treat it as a working record, not a substitute for current code or security checks.
2. Append confirmed decisions with stable IDs; identify proposals separately. Supersede outdated decisions explicitly.
3. Update roadmap and validation register after meaningful work. Record commands/results, failed attempts, blockers, actual changes and next action; do not mark tasks done without evidence.
4. Keep the document concise and avoid sensitive information. Link detailed design/test evidence when it becomes necessary.
5. Once the V2 branch exists, maintain this record at `docs/CGO_V2_MASTER_PLAN.md` in that branch. Do not commit it to production `main` without explicit agreement.

**Document delivery status:** Master plan committed to `feature/cgo-v2` under `docs/`; design approval remains pending.