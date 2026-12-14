# CGO V2 manual development installation

This guide covers the runnable V2 components. Independent local installation passed; full M8
business/device acceptance remains pending.
V1 remains independent. Do not replace V1 startup, databases, collectors or browser profiles.
Backend, Flutter and worker components are runnable below; complete parity, independent full
business acceptance, target-device validation and production publication remain pending.

## Independent folder and Python environment

Clone the repository into an independent directory and select `feature/cgo-v2`.
Use Python 3.15 (tested 3.15.2 on Windows) and a separate virtual environment. An environment
outside the checkout is supported; substitute its absolute interpreter path for `python`.
Do not activate or upgrade the V1 environment. From the V2 checkout:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-v2.txt
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe -m pytest -q
```

No system service, Task Scheduler job, Docker or deployment script is required. Keep instance
and backup folders accessible only to the host account/authorized administrators. Backups
contain account password hashes and eventually business data; never upload them to Git.

Choose a new empty instance directory, separately for development/test/production. Example
below uses `instances/development`, ignored by Git. Never point it at V1 `data/` or a shared
writable production directory. Initialization performs no external source connection.

```powershell
.venv\Scripts\python.exe -m cgo_v2 initialize --instance instances/development
.venv\Scripts\python.exe -m cgo_v2 bootstrap --instance instances/development
```

Bootstrap prompts locally for the username and temporary password; nothing goes in shell
arguments/history. It refuses any instance that already has users. It creates no default
password. First login must change the password; all sessions are then revoked and login
with the new password is required.

## Manual API startup

```powershell
$env:CGO_V2_INSTANCE_ROOT = (Resolve-Path instances/development).Path
.venv\Scripts\python.exe -m uvicorn cgo_v2.api:from_environment --factory --host 127.0.0.1 --port 8012
```

Use a free loopback port distinct from V1. `GET http://127.0.0.1:8012/api/v2/health` returns
`{"service":"cgo-v2","status":"ok"}` without credentials or filesystem diagnostics.
API routes/JSON contracts are in [CGO_V2_API.md](CGO_V2_API.md). Live source status starts
empty, not zero appointments. No collector or scheduler starts with the API.

Bearer credentials must stay in the authenticated client, never URL/query/logs. HTTP is
for host-loopback development only. Do not expose this checkpoint directly to a LAN or
Internet. A later approved rollout must serve frontend/API on one HTTPS origin behind
Cloudflare Tunnel with validated origin/proxy settings and all live acceptance checks.
No tunnel, firewall or production configuration was changed by this implementation.

## Manual backup, update and restore

All V2 access participates in a cooperative per-instance process lock. Snapshot creation
holds it across all three SQLite backups; readers/writers wait up to ten seconds. This is
additional consistency protection, not permission to open the databases with external writers.
Manual maintenance uses current Superadmin authentication and local password prompts.

```powershell
.venv\Scripts\python.exe -m cgo_v2 backup --instance instances/development --backup backups/manual-001
```

Destination must not contain an existing set. Success requires all three files, SQLite
integrity/foreign-key checks and a SHA-256 manifest. A partial backup without a manifest
is not restorable. Worker daily backups, configurable retention and read-only alerts now exist.

Automatic daily, pre-migration and pre-restore sets are isolated at
`<instance-parent>/backups/<instance-name>/`. Manifests include ownership of the resolved
instance path. Restore rejects another instance's backup before mutation; retention only removes
complete sets owned by this instance. Keep the instance path stable for restoration. Older backups
without ownership metadata remain untouched and require local ownership review; do not edit their
manifests to bypass the check. Manual backup destinations may be chosen explicitly.

Before updating: stop API and any future V2 worker, create a verified backup, review the
feature branch changes, install dependencies in the V2 environment, then run initialize.
Supported older instances are backed up before migration to current schema 12. Unknown/newer or
incomplete sets are refused. Do not rerun initialization to repair an incomplete set.
Restart and verify health/login, preserving V1 independently.

For restore, stop **all V2 processes**. Use a verified backup with the same schema version.
Pass the exact absolute destination path; the CLI prompts for Superadmin credentials.

```powershell
$instancePath = (Resolve-Path instances/development).Path
.venv\Scripts\python.exe -m cgo_v2 restore --instance $instancePath --backup backups/manual-001 --confirm-instance $instancePath
```

Restore verifies checksums/schema/foreign keys before changing the instance, makes a complete
pre-restore backup, stages replacements and blocks access while applying the complete set.
Successful restore revokes all human sessions and device credentials to prevent old tokens
from being resurrected. Sign in again and reprovision TV devices when appropriate.

If replacement is interrupted, `RESTORE_INCOMPLETE` prevents database access. Do not remove
the marker manually or run the API. Its text identifies the verified pre-restore backup.
With V2 processes stopped, repeat the restore command using **that recorded backup** and the
same confirmed instance path. The CLI authenticates read-only against the recovery backup,
then restores the full set. Interrupted `.restore` files may remain for host review; they
are ignored by Git. For pre-migration rollback, use the matching earlier code/schema and
verified pre-migration set offline; current restore deliberately rejects mismatched schemas.

## Verification and unresolved external setup

The automated suite uses synthetic data and isolated temporary DBs; it never opens V1
business data or launches browsers. Compilation: `python -m compileall -q cgo_v2 tests`.
Check `git diff --check` before committing. Use `python scripts/inventory_v2_baseline.py`
only when intentionally refreshing reviewed source hashes/contracts.

Databricks, ClearMechanic and CloudTalk require host authentication and a noninterfering
collection strategy. TiDB uses a dedicated read-only account by default; the explicit D79 elevated
exception is also approved, with fixed read-only application behavior and mandatory trusted
CA/hostname verification. Follow the current TiDB section below; no JWT or unrelated secrets.
The implemented Flutter, scheduler and push setup follows in this guide. Source/browser/device
business acceptance remains separate from passing build and simulated checks.

## M2 manual export adapter (no browser collector)

Use a legitimate ClearMechanic `reporte CGO` Excel export with its actual observation time.
The importer reads the file only and persists into isolated autos.db. Do not substitute a
file modification time or current time for an unknown export observation time.

```powershell
.venv\Scripts\python.exe -m cgo_v2 import-autos --instance instances/development --file <export-path.xlsx> --observed-at <actual-ISO-timestamp-with-offset>
```

Required columns and normalized contracts are in CGO_V2_BASELINE_INVENTORY.json. Validation
rejects duplicate appointment IDs and malformed headers before committing a new snapshot.
Failed imports mark structured source error and retain the previous valid state. Raw cancelled
rows remain in snapshots; active KPI counts use the unchanged legacy deduplication rules.
Read aggregate/version/trend and authorized service/channel tables through the API contract.
This adapter is not live browser-collection acceptance or complete M2 dashboard parity.

## M3 TiDB collector and D79 account exception

D79 permits the explicit elevated-account exception to the default dedicated-account requirement.
Use [CGO_V2_TIDB_LOCAL_SETUP.md](CGO_V2_TIDB_LOCAL_SETUP.md) for exact current-laptop file path,
required variables and TLS setup. Dedicated SELECT-only credentials remain the default; the
explicit `CGO_V2_TIDB_ALLOW_ELEVATED_ACCOUNT=true` setting permits the owner's approved elevated
account exception. False/absent still rejects elevated credentials. No source modification,
arbitrary SQL, migration, grant change or write probe is permitted in either mode. Root does not
supply database-enforced write protection; this residual risk is accepted under D79.

The inspected schema is on Citas Motos `feature/v2-foundation`; see CGO_V2_MOTOS_CONTRACT.md.
Never use the source application's JWT secret. Prefer a dedicated account
with SELECT-only grants for appointments/branches (and schema metadata visibility), trusted
CA certificate and hostname verification. Copy only the non-secret field names from
`.env.example` into an ignored `.env.tidb-readonly` file; populate it locally. Set the explicit
source environment after verifying the intended database. CGO never creates users/grants or
changes source indexes/schema. Without the D79 flag, root or unverifiable/write-capable accounts are rejected.

Collector preflight checks TLS cipher, SHOW GRANTS, required columns and an actual EXPLAIN.
Source query-plan efficiency and complete history still need live review before enabling
periodic collection. TiDB READ ONLY transaction syntax does not itself prohibit writes;
dedicated verified privileges and fixed allowlisted reads are the safeguards. Source pages
share a transaction snapshot and roll back on exit; local checkpoint advances after complete
atomic persistence only. No source transaction writes are issued.

Manual command, after credentials/schema/branch identifiers and query plan are validated:

```powershell
.venv\Scripts\python.exe -m cgo_v2 collect-motos --instance instances/development --credentials .env.tidb-readonly --branch-id <verified-ID> --from-date <YYYY-MM-DD> --to-date <exclusive-YYYY-MM-DD>
```

Repeat --branch-id for explicitly mapped branches; do not infer IDs from seed order. Maximum
window is 31 days; use month-by-month historical reads. Page/row bounds prevent unbounded
collection; interrupted pages preserve previous cache/checkpoint. Raw cancellations,
rescheduling lineage and missing historical times remain unchanged. No Motos analytical
results are shown until manual master/service mappings and effectiveness semantics are
validated. Existing other source databases continue independently.

## Current Flutter, worker and management setup

These instructions supersede earlier pending-feature notes. Tested Flutter 3.47.0/Dart 3.13.0,
Python 3.15.2, Windows. Start from the V2 checkout, after isolated initialization/bootstrap:

```powershell
Set-Location frontend
flutter pub get
flutter analyze
flutter test
flutter build web --release --no-web-resources-cdn
Set-Location ..
node --test frontend/test/push_worker_test.cjs
$env:CGO_V2_INSTANCE_ROOT = (Resolve-Path instances/development).Path
$env:CGO_V2_FRONTEND_BUILD = (Resolve-Path frontend/build/web).Path
.venv\Scripts\python.exe -m uvicorn cgo_v2.api:from_environment --factory --host 127.0.0.1 --port 8012
```

Open the loopback URL. Flutter/API share an origin; only compiled public assets are mounted,
never the repository/instance root. First password change is mandatory. Human sessions stay
in memory; theme and restricted TV credential may persist. No business history/configuration
is seeded. Node 26.13.1 was used for push renderer tests; Node is not a server dependency.

Maestros manages agents, authorized units, dated primary assignments, workshops and exact manual
source mappings. Omitted initial agent assignment date means today in Lima, never backfilled
history. External TiDB branch/agent IDs are distinct workshop/agent namespaces. Prefer stable
CloudTalk IDs; otherwise map `name:<exact cleaned source label>` explicitly. Review unknown IDs.
Do not infer historical assignments from current units. Temporary support is a target reduction,
not a permanent primary assignment change. No V1 configuration/database records are imported.

In a separate PowerShell terminal from the checkout:

```powershell
.venv\Scripts\python.exe -m cgo_v2 worker --instance instances/development
```

This starts local daily backup at 02:00 Lima, cleanup, configured-period commission reconciliation
and opt-in notification queuing. After verified workshop mappings, add `--credentials .env.tidb-readonly`
to enable D79 fixed read-only Motos collection. Operational horizon matches V1: today through
one calendar month later inclusive, <=31-day chunks in one transaction. D82 counts each scheduled
ID separately; cancelled/rescheduled rows remain raw but are excluded from active counts.
Failures preserve the last valid cache/checkpoint. No V1 browser/profile/database is opened.

Recovery settings reload per source run (default three retries after initial recoverable failure,
five-second delay). Authentication/schema errors alert immediately. Per-source process locks prevent
overlap. Ctrl+C stops this manual worker; no service/automatic startup is installed. Complete
historical jobs and automatic noninterfering ClearMechanic/CloudTalk collection remain pending.
Superadmin Integraciones offers read-only job/source/alert status, global backup retention,
unit recovery settings and TV provisioning/revocation; no web process controls.

## CloudTalk complete-day CSV adapter

Legacy fields: `fecha`, `hora`, `duracion`, `tipo_llamada`, `agente`, `telefono_contacto`;
optional stable `agent_external_id`. Use complete source exports and actual observation timestamps:

```powershell
.venv\Scripts\python.exe -m cgo_v2 import-cloudtalk --instance instances/development --file <complete-source.csv> --observed-at <actual-ISO-timestamp-with-offset> --from-date <YYYY-MM-DD> --to-date <exclusive-YYYY-MM-DD> --covered-unit autos
```

Maximum two dates; repeat `--covered-unit motos` only with verified complete Motos coverage.
An Autos-filtered export cannot establish a zero-call Motos day. Legacy normalization/KPIs are
reused; attribution follows primary unit on call date, including during temporary support.
Unknown/missing assignments remain review-required and cannot fabricate zero. No second browser
collector or V1 SQLite migration is enabled. Real browser/export acceptance remains pending.

## Targets, policies and commission reconciliation

Metas versions explicit monthly targets/reductions with reasons, largest overlap and no
redistribution. Reference targets/capacities are not historical facts. Superadmin Comisiones
supports version reads, restricted expression simulation, explicit policy activation, closing
and independent adjustment decisions. Reading/simulating never activates or closes. Missing
coverage/assignments/targets/policies remains pending; zero target requires Superadmin review.
Money rounds half-even. Immutable original closing is allowed only after day 7 with all persisted
prerequisites. No closing is a payroll payment. Source/mapping changes require source reconciliation.

```powershell
.venv\Scripts\python.exe -m cgo_v2 reconcile-commissions --instance instances/development --unit autos --agent-id <internal-ID> --month 2026-11
```

The host command/worker recalculates from verified local cache; no source query, activation or
closing. Complete historical ingestion and scorecard/live parity acceptance remain pending.

## Optional Web Push and HTTPS devices

```powershell
.venv\Scripts\python.exe -m cgo_v2 push-key --instance instances/development
```

The local key command refuses overwrite. Create ignored `.env.push` with only
`CGO_V2_VAPID_PRIVATE_KEY_PATH` (absolute instance `push_keys/private.pem` path) and
`CGO_V2_VAPID_SUBJECT` (`mailto:actual-admin-contact@example.com` or a real HTTPS contact origin
without a path). Use your actual contact; the example is not a default. The installed VAPID library
rejects HTTPS paths. Local key/contact validation runs before subscription or delivery. Keep
key/configuration outside public assets; never regenerate an existing private key as troubleshooting.

```powershell
$env:CGO_V2_PUSH_CONFIG = (Resolve-Path .env.push).Path
.venv\Scripts\python.exe -m cgo_v2 worker --instance instances/development --push-config .env.push
```

Use the same file for API and worker. Users explicitly enable browsers in Notificaciones;
administrators separately configure predefined events/recipients/schedules. Rules default disabled.
Defaults weekdays 12:00/19:05, Saturday 13:05; no Sunday/configured nonworking holiday summaries.
Push renders fixed aggregate fields only, no individual/financial text/URL. Technical alerts are
Superadmin-only. Subscriptions stay local and restore revokes them; browser logout disables the
subscription and shared-browser switching detaches the prior owner. After enabling, the recipient
device count refreshes without discarding rule drafts. `Consultar estado del navegador` reads only
permission, subscription and active notification count, never provider endpoint/key/content.
Provider acceptance confirms receipt by the push service, not display on Windows. If permission is
allowed and registration exists, inspect Chrome's Windows notification permission and No molestar /
Notification Center before repeating tests. Zero active browser notifications can also mean a notice
was dismissed; it does not prove delivery failure.
The explicit Probar aviso local button creates a fixed local notice without Internet delivery;
verify its display separately. Sunday suppression applies to scheduled operational summaries,
not manual technical/local tests. Real HTTPS/device delivery,
installed iOS PWA, permission denial and TV restart/revocation require live acceptance.

No Cloudflare tunnel/domain/production publishing was performed. An approved rollout needs an
owner-controlled HTTPS hostname forwarding to this same loopback origin, protected tunnel
credentials, validated proxy/rate limiting and all mandatory live/business gates. This is a runnable
development guide, not M8 acceptance or cutover authorization.

## Historical reader foundation (full multi-period acceptance pending)

Host-only bounded commands, after explicit date-valid source workshop/creator mappings:

```powershell
.venv\Scripts\python.exe -m cgo_v2 refresh-autos-history --instance instances/development --databricks-config .env.databricks --from-date 2026-11-01 --to-date 2026-12-01
.venv\Scripts\python.exe -m cgo_v2 refresh-motos-history --instance instances/development --databricks-config .env.databricks --credentials .env.tidb-readonly --from-date 2026-11-01 --to-date 2026-12-01
```

The ignored Databricks file contains only DATABRICKS_SERVER_HOSTNAME/DATABRICKS_HTTP_PATH.
OAuth may reuse browser SSO; if needed complete host sign-in. No password/PAT/token in arguments,
Git or logs; no token file cache. Motos uses one read-only TiDB transaction for its context, separate
from operational snapshots. Autos quotations use category 358, Motos 359; SAP sectors remain 13/14.
Missing workshop mappings fail before authentication. Original Motos creators use explicit
`legacy-name:<original source name>` agent mappings; new app user IDs remain separate. Never credit
the importer/system owner as the original creator. Unknown identities require review.

D83 retains the existing service classifier; unmatched descriptions remain INDETERMINADO for
explicit policy eligibility. D84 compares known creation dates and flags uncertain within-day
ties for manual review, preserving unknown source time. Graph closure may extend beyond the
requested month; every read is bounded and only additional needed ranges are queried. Publication
requires successful reads/closure and unchanged mappings. Successive-period authority, retained
manual-review contexts and periodic jobs are fixture-tested. Source/customer live reconciliation
remains pending; do not treat these commands as accepted historical/commission initialization.

Optional host worker history capability (manual launch, no service/deployment):

```powershell
.venv\Scripts\python.exe -m cgo_v2 worker --instance instances/development --databricks-config .env.databricks --credentials .env.tidb-readonly
```

In Configuración, Superadmin explicitly enables historical reconciliation per unit, chooses the
initial month (default January 2026) and at least two daily current-month times. Previous month
is reconciled daily; initialization handles one missing older month at a time. Older periods can
be reconciled using the bounded host commands above. All jobs share a serialized in-memory OAuth
session; missing complete workshop mappings fail before sign-in. Authentication failure latches
until the host manually restarts the worker after renewing sign-in; independent jobs continue.
Source changes invalidate dependent period coverage. Cached old details remain visible as
unavailable, and matured changes are available to authorized reviewers via the in-app alert API.
Acknowledgement never approves financial adjustments or resolves matching conflicts.

Workshop capacity references/topes are now versioned in Maestros; approval happens separately in
Metas. Accepting a server suggestion checks its version and retains its exact fraction plus original
capacity/date evidence. A changed cap requires a new review; undefined capacity requires a manual
percentage. No booking system writes or automatic target deductions are performed. Stored math
supports bounded exact rationals such as 1/3; presentation decimals are not calculation inputs.

## Independent browser collectors

V2 reuses the existing ClearMechanic report selectors and CloudTalk DOM parsing, with separate
Chrome profiles under the explicit instance's `profiles/clearmechanic` and `profiles/cloudtalk`.
ClearMechanic uses normal host Chrome with its own ephemeral loopback CDP port; the first
Playwright-launched profile received 403 before app rendering on this laptop. The targeted normal-
Chrome compatibility fix passed actual authentication and collection. CloudTalk retains its
independent persistent browser context. A 403/empty error document is never accepted as sign-in.
It never connects to V1's CDP port or opens/copies its writable authentication profiles.
Host-only commands `authenticate-browser --source clearmechanic|cloudtalk` allow manual sign-in;
`collect-browser --source ...` performs one bounded read, and worker `--browser-collectors`
explicitly enables scheduled collection. No browser starts from an HTTP request or import.
Use the instance argument on all commands. Authentication requires a visible host Chrome window.

ClearMechanic collects today's through next-month date horizon and imports a newly generated
reporte CGO with the actual collection observation time. Temporary Excel files are removed after
processing. CloudTalk requires manual numeric source-agent IDs and exact `name:<source name>`
aliases covering active agents' dated primary-unit assignments. It reads today and yesterday,
retains previous valid cached operating days and refuses incomplete pagination/mapping scopes.
CloudTalk unit jobs reuse the existing 5/3-minute collection windows; cached frontend polling is
independent. Source authentication/schema/timeout failures preserve the last valid snapshot and
produce the existing structured status/alerts. Browser/live parity remains a separate check.

Superadmin configures `cloudtalk_schedule` separately from `appointment_schedule` in Configuración;
both reuse the existing weekday/Saturday 5/3-minute defaults, with independent stored values and
freshness evaluation. Browser jobs stay disabled unless the manual worker flag is supplied.
For the current local preview, the owner bootstrapped `instances/development`; the loopback-only
API/frontend is at `http://127.0.0.1:8766`. First sign-in requires changing the temporary password.
No service, production replacement or deployment was installed.

## Routine operation and acceptance

See [CGO_V2_OPERATIONS.md](CGO_V2_OPERATIONS.md) for configuration order, cached report behavior,
November pilot prerequisites, device checks and the exact current recovery point.

Independent local installation evidence is in CGO_V2_INSTALLATION_SMOKE.json: a fresh venv,
pinned dependencies, three-file initialization, fresh Flutter build and synthetic Chrome runtime
passed without copying credentials or source profiles. Existing host SDKs/Chrome were reused;
a new machine and external business/device acceptance remain separate gates.
