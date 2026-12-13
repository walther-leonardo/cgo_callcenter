# CGO V2 manual installation — current backend checkpoint

This guide covers the implemented backend, not completed M8 installation acceptance.
V1 remains independent. Do not replace V1 startup, databases, collectors or browser profiles.
Flutter dashboards, live integrations and production tunnel publication remain pending.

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
is not restorable. Retention/daily scheduling and failure alerts are M6 work, still pending.

Before updating: stop API and any future V2 worker, create a verified backup, review the
feature branch changes, install dependencies in the V2 environment, then run initialize.
Supported schema-1 instances are backed up before schema-2 migration. Unknown/newer or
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
collection strategy. TiDB requires a dedicated read-only account, trusted CA/hostname
verification and schema/grant/coverage checks. Do not reuse a source application's write
credentials. Environment examples for live collectors will be documented with the implemented
collector; no placeholder SQL, secret values or unverified live setup commands are supplied.
Flutter installation/production build/startup, scheduler startup, push and Cloudflare
configuration will be added as their milestones are implemented and tested.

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

D79 supersedes the dedicated-account requirement in the original checkpoint instructions below.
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
