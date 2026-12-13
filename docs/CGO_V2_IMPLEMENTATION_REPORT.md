# CGO V2 implementation report

Updated: 2026-12-13 (Lima). Status: M0 discovery in progress; no deployment or production cutover.

## Codex Local resumption verification — 2026-12-13

### M2 local Autos cache checkpoint

`operational.py` reuses pure V1 normalization/deduplication/bucket/comparison/report functions,
stores complete raw snapshots separately from operational projection in isolated autos.db,
advances source checkpoint atomically, retains valid counts on failure, distinguishes absent
cache from a successful zero-row import, rejects out-of-order/conflicting duplicate snapshots,
serves version/ETag/aggregate/trend and complete service/channel column structures. Viewer/TV
cannot read individual table endpoints. Host-only export importer reads Excel without browsers.
Schema 4 adds snapshots to each unit DB; Motos has no speculative analytical projection yet.
Retention preserves all samples of latest and preceding successful operational day even beyond
default seven days, supporting recovery and same-time reference after long closures.

Full suite: `.venv\Scripts\python.exe -m pytest -q` → **62 passed in 24.72s, PASS — Simulated**.
Includes execution of V1 `guardar_analitica_snapshot` against a patched temporary fixture DB
and parity of actual persisted aggregate counts for agenda/new/disappeared/state/rescheduled/
new-since-start; no production path opened. Tests also cover dedup priorities, missing keys,
cache restart/failure, unit isolation, valid zero, table serialization, ETag/privacy and
retention. The exact legacy reschedule metric counts unique appointments, not changed fields.

M2 is partial: full agent/origin dimension parity, complete dashboard presentation, manual source
mapping application, CloudTalk, actual export/header/date parity and independent browser
collection are still gates. No live appointment data or business acceptance claimed.

Security update: live GitHub repository metadata confirms `cgo_callcenter` is public. Treat
previously tracked authentication/session stores as potentially exposed. Owner must review
CloudTalk session revocation/saved credentials and coordinate host reauthentication. Current
profile tracking was removed without deleting local data; old history remains, no push/rewrite.

### Backend foundation extension after M0 commit f46d5ff

Subsequent M1 extension (after f44b2a8): account lifecycle, filtered account listing,
deactivation/role/unit changes with immediate session revocation, last-active-Superadmin guard;
manual workshop/agent identities, authorized units, dated primary assignments, nonoverlapping
effective-dated source mappings and audited mapping closure. Schema 3; no existing agent
history is fabricated. Account-creation return regression was caught by tests, corrected,
and full suite rerun: **57 passed in 25.09s, PASS — Simulated** (one upstream warning).

`.venv\Scripts\python.exe scripts/smoke_v2_backend.py` passed real loopback HTTP using only
one synthetic account/empty source cache in a temporary independent instance. Windows build
26300/Python 3.15.2: startup 2.4612s, 20 authenticated status reads min/mean/max
7.365/8.330/9.735ms. Checked health/login/forced change/password reset boundary/logout/revocation.
Server stopped and temporary files removed by the script. Raw measured artifact:
`CGO_V2_BACKEND_SMOKE.json`. CPU/memory, populated dashboards/reports, V1 comparison,
mobile/TV browsers and external integration performance remain unmeasured (M7 gates).

M1 foundation validation permits dependent local M2 work; it is not full milestone acceptance
of later business configuration, live identity workflows or UI. Masters are configured empty,
and missing historical assignments/mappings return unavailable instead of inferred values.

Added `auth.py`, `api.py`, `settings.py`, `locking.py`, host CLI, API/install contracts and
schema-2 migration. Reuses original storage/policy package. Implemented authentication and
forced password change, generic failures, hashed expiring/revocable human/device tokens,
persistent throttling, scoped user provisioning/reset, agent creation, allowlisted non-secret
settings with audit, restricted source status/diagnostics and unit-specific TV status.
There are no process-control or external collection HTTP endpoints.

Backup now serializes all cooperating V2 access across files/processes. A complete manifest
is written only after three integrity/foreign-key-checked SQLite snapshots. Restore verifies
hash/schema/integrity before replacement, creates a pre-restore backup, fails closed with
a recovery marker on interruption and revokes restored human/device tokens. Manual host CLI
requires a current Superadmin password; restore additionally requires exact instance path.
Schema-1 migration preserves agent records and backs up first. Daily scheduling/retention
and alerts remain M6 work. The lock deliberately serializes short DB operations; workload
performance and noncooperating external-writer behavior remain separate validation gates.

Executed: `.venv\Scripts\python.exe -m pytest -q` → **54 passed in 12.50s, PASS — Simulated**;
one upstream Starlette warning about future httpx2 TestClient migration. Includes real ASGI
requests with temporary synthetic DBs, persistent throttle/restart, expired/revoked sessions,
first-change restrictions, Admin escalation denial, Viewer agent binding/unit isolation,
secret-free errors/audit, validated setting isolation/audit, TV expiry/revocation/restart and
human-token separation, migration backup, corruption rejection, concurrent backup locking and
interrupted-restore recovery. compileall, pip check, git diff --check passed. No claim of
live external data, device/browser behavior, production deployment or full security acceptance.

Motos discovery correction: repository access confirmed; `main` has planning only and no README.
Schema/implementation found on `feature/v2-foundation` at 3e0cafb7378503e11bd02573ec78fe4471da1681.
Contract/lineage/index/history caveats in `CGO_V2_MOTOS_CONTRACT.md`. Static discovery does not
prove deployed schema, read-only grants or source history. Those live checks remain blocked.

M1 is still in progress; account lifecycle/master mapping/history and later milestone features
remain unfinished. Installation guide deliberately covers only runnable implemented backend.

This section supersedes prior environment-blocker statements below. M0 discovery deliverables
are complete for accessible sources; see `CGO_V2_TECHNICAL_PLAN.md` for precise contracts,
source gates, detailed sequencing and security disposition. The static inventory captures
15 source hashes/function/UI/table contracts without production execution.

| Check | Independently observed result |
|---|---|
| Repository | correct Documents checkout, origin walther-leonardo/cgo_callcenter, feature/cgo-v2, starting HEAD fb52bba; existing modifications preserved |
| Existing validation | unittest 8/8 PASS — Simulated; compileall and git diff --check passed |
| Expanded reference validation | `.venv\Scripts\python.exe -m pytest -q`: 38 passed in 1.82s, PASS — Simulated; matching boundaries/year, commission tiers/missing policy, KPI denominator/buckets |
| Package network | sandbox DNS access denied; scoped elevated pip downloaded/installed requirements-v2 runtime/test libraries successfully; actual internet is available |
| Flutter | scoped `flutter --version --machine`: 3.47.0 stable, Dart 3.13.0, PASS — Live CLI only |
| Git writes | scoped elevated git add succeeded; ordinary sandbox .git remains read-only; use narrow Git approvals |
| Profile risk | filename-only review identified authentication/session stores; 281 paths removed from index, local Cookies path preserved; zero paths remain tracked; old history remains a potential exposure |
| TiDB source discovery | no local checkout; related repository README via GitHub connector 404 and schema search empty; source schema/access BLOCKED |

No V1 source file was changed or V1 runtime/collector started. requirements-v2.txt isolates
new backend dependencies from the existing production requirements. New reference tests execute
pure legacy functions on synthetic data; this is not full V2 parity or live integration acceptance.
Remaining user-dependent actions: TiDB source contract and dedicated TLS read-only credentials,
external authenticated live checks, historical targets/policies and unresolved business rules
listed in the technical plan. Earlier history below remains for interruption recovery context.

## Environment and repository

| Check | Actual result | Status |
|---|---|---|
| Host and OS | `LEONARDO`, Microsoft Windows 10.0.26300, PowerShell 7.7.0 | PASS — Live |
| Authorized root | `C:\Users\walth\Documents\PythonProjects\cgo_callcenter_v2` | PASS — Live |
| Read/write/terminal | Listed files; wrote, read back and removed a unique temporary file; executed PowerShell locally | PASS — Live |
| Git | 2.56.1.windows.2; remote `origin=https://github.com/walther-leonardo/cgo_callcenter.git`; active branch `feature/cgo-v2`; initial tree clean at `fb52bba` | PASS — Live |
| Git staging/commits | Cannot create `.git/index.lock`: permission denied, even after user consent in chat. Sandbox still specifies read access for `.git`. Project file writes work. | BLOCKED |
| Python | `C:\Python315\python.exe`, 3.15.2; an ignored local `.venv` was created; pytest and V1 third-party packages unavailable | PASS — Live / dependency setup BLOCKED |
| Flutter | `flutter.bat` found; local cache declares framework 3.47.0. `flutter --version` stalled without output and was stopped. | BLOCKED (CLI check) |

The approved attached D78 plan was copied into `docs/CGO_V2_MASTER_PLAN.md`. Its requirements are unchanged from the existing branch plan; its progress register differs from repository history and needs reconciliation against Git commits as implementation proceeds.

## M0 baseline and traceability

| Requirement cluster | Legacy source / evidence | V2 validation target |
|---|---|---|
| D15, D25, D36: operational KPIs | `app.py` (operational and agenda reports); `metricas.py` (snapshot/bucket/agent/origin metrics); `procesamiento.py`, `clasificaciones.py`, `reportes.py` | Fixture-level parity of counts, filters, origin and cancellation behavior, plus equivalent legacy output comparison |
| D15, D22, D25, D36: effectiveness | `matching_efectividad.py` candidate matching/priorities/manual review; `efectividad_reportes.py` detail, monthly/daily scorecards and commission; `pages/2_Efectividad.py` presentation | Preserve existing matching window, attribution, tables, service eligibility and manual overrides; compare both sectors with fixtures and live sources |
| D66–D68: CloudTalk | `actualizador_cloudtalk.py`, `extraer_cloudtalk.py`, `metricas_cloudtalk.py`, `cloudtalk_dashboard.py` | Daily counts/duration, timeline, primary-unit historical assignment; browser collector isolated from V1 |
| D16–D18, D21, D23–D24, D63–D65 | `database.py` single `data/callcenter.db`; `scheduler.py` one-minute controller; `controlador.py` | Three independent V2 SQLite files, retention/backup/recovery, source-specific scheduler and freshness |
| D70–D71: Motos | No current Motos collector in this repository | Read-only encrypted TiDB contract, incremental/cancellation/reconciliation tests with simulated and later live data |
| D08–D14, D28–D35, D39–D62 | No V2 backend/frontend yet; legacy effectiveness contains commission function and UI | API role/unit boundary tests, historical target/commission cases, Spanish responsive Flutter/TV/push review |

Legacy UI inventory observed: operational dashboard has manual review, intraday agenda and origin views, current/next two days tabs, tables and charts. Effectiveness page has summary/detail/review tabs, daily/monthly scorecards, accumulated progress, commission and conflict tables. CloudTalk dashboard has KPI and timeline rendering. Exact labels, column lists, denominators and representative output values still require extraction during M0/M2/M4 before parity sign-off.

## Architecture and implementation sequencing

M0: inventory data contracts, KPI definitions, test fixtures and isolation boundaries. M1: separate V2 package with three SQLite files, authenticated API, roles, central configuration and tests. M2–M3: Autos then Motos collectors, snapshot/cache and parity. M4: historical effectiveness, targets, policies and immutable closing/adjustment records. M5: Flutter UI/TV. M6: resilient jobs, freshness and restricted push. M7: integrated security/performance/regression checks. M8: reproducible manual installation, parallel business review and cutover readiness. Existing V1 entry points remain untouched until V2 parity is established.

M1 partial implementation: `cgo_v2/storage.py` accepts an explicit instance root, creates `config.db`, `autos.db`, `motos.db` with schema version checks, foreign keys, WAL and connection cleanup. Shared user/agent/unit/config/audit tables live only in config; source status and raw appointment events live in unit databases. Backups use SQLite's online backup API and per-file integrity checks, refusing overwrite. Cross-database point-in-time consistency, scheduled retention, pre-migration backups and restore are not implemented yet.

`cgo_v2/permissions.py` defines a deny-by-default, unit-scoped role policy. Viewer individual access requires a matching server-side agent ID, and commission adjustments/technical access are Superadmin only. It is currently a pure policy function, not yet enforced at API routes; user provisioning and TV device rules remain to implement.

## Validation register

| Area | Result | Evidence / next validation |
|---|---|---|
| Local execution and file access | PASS — Live | Temporary file written, read and removed in authorized root |
| Source inspection | PASS — Live | Module/function inventory above; no V1 runtime launched |
| Storage and permission tests | PASS — Simulated | `.venv\Scripts\python.exe -m unittest discover -s tests -v`: 8 passed; isolation, role/unit constraints, own-only Viewer access, unknown schema, backup and idempotence. `compileall` and `git diff --check` passed. |
| API and broader automated tests | NOT TESTED | API not implemented; pytest unavailable due PyPI DNS failure |
| ClearMechanic / CloudTalk / Databricks / TiDB | NOT TESTED | Simulated contracts first; live credentials/access afterward |
| Historical calculations / commissions | NOT TESTED | Legacy formulas identified, no execution or comparison yet |
| Permissions / security / responsive UI / performance | NOT TESTED | Pending implementation and measured runs |
| Commit | BLOCKED | `.git/index.lock` creation denied by environment |

Package installation attempt: `.venv\Scripts\python.exe -m pip install fastapi uvicorn pytest httpx argon2-cffi` failed because DNS could not resolve `pypi.org`; retries were stopped. No packages were installed by that command. This is an external connectivity blocker, not evidence of a package or application defect.

## Security and limitations

`browser_profile_cloudtalk/` contains 281 files tracked by Git in the pre-existing repository. An ignore rule has been added locally, but tracked files remain tracked because Git staging is blocked. Do not read, commit, upload or delete the local profile. Once Git write access is restored, untrack it with `git rm --cached -r -- browser_profile_cloudtalk`, verify the local directory remains, and commit the removal. Ignoring/removing current tracking does not erase prior Git history; session revocation and history remediation require separate assessment.

No business data, integration credentials, live results, timing measurements or production rollout have been validated. Actual installation commands and independent-instance review guide will be filled in as implementation artifacts become runnable.

## Required user action

Change the workspace filesystem permission for this session so the repository's `.git` directory is writable (the current sandbox grants read only). A chat permission reply alone did not change that boundary. Recheck by staging only the intended files; never supply credentials in chat text. Once internet is restored, send `INTERNET RESTORED — RESUME CGO V2` if this session stops; live integration assistance will be requested with exact steps after simulated validation.
