# CGO V2 implementation progress

Updated: 2026-12-13 (Lima). Branch: `feature/cgo-v2`. Binding requirements: `docs/CGO_V2_MASTER_PLAN.md` D01–D78.

## Current checkpoint

### Codex Local verified checkpoint — 2026-12-13

- M2 Autos adapter/cache implemented and fixture-validated: atomic snapshots + success
  checkpoints, empty-vs-missing, idempotence, cancelled/raw delta handling, legacy service/channel
  tables, aggregate API/ETag/trend and restricted TV read. Retention protects latest and previous
  successful operational-day samples across long closures. Manual read-only Excel import CLI.
- Full suite: 62 passed in 24.72s, PASS — Simulated. A V1 reference DB was created only in a
  temporary directory to run real legacy metric persistence and compare six aggregate metrics;
  actual V1 data/paths never opened. M2 remains partial (source mappings, full UI/dimension parity,
  CloudTalk and live export/collection checks pending); current code is not production-ready.
- Awaiting local TiDB read-only config path/environment confirmation and current ClearMechanic
  export path/observation time. Continue independent verified-schema M3 fixture work meanwhile.
- GitHub metadata confirms cgo_callcenter is public. Earlier tracked profile history must be
  treated as potentially exposed; owner session/credential review and planned reauthentication
  required. No push or history rewrite was performed.

- M1 backend foundation now includes account listing/access changes/deactivation, session
  revocation, last-Superadmin protection, immutable master IDs, dated agent primary assignments,
  authorized agent units and exact manual source mappings with nonoverlap/history/audit.
  Schema 3 supported with pre-migration backups. Master/config features for targets/policies
  will be added with M4, scheduler/backup schedules with M6; UI still pending.
- Latest suite: 57 passed in 25.09s (PASS — Simulated). A dropped user-ID return regression
  was caught and fixed before this passing run. One upstream TestClient deprecation warning.
- Loopback HTTP smoke passed on Python 3.15.2/Windows build 26300 with a temporary instance;
  startup 2.4612s; 20 authenticated empty-source status reads mean 8.330ms (min 7.365/max 9.735).
  Health, first-change, password change, revocation and logout checked over actual HTTP;
  no external source or V1 runtime. Evidence `CGO_V2_BACKEND_SMOKE.json`.
- Validated committed foundation f44b2a8; newer lifecycle/master/transport checkpoint staged
  after verification. Next dependency: M2 isolated snapshot cache and synthetic legacy parity;
  external source credentials/authentication remain required before live acceptance.

- Latest foundation extension: authenticated FastAPI, Argon2id, hashed opaque sessions,
  expiry/revocation/first-change, persistent throttling, unit-scoped provisioning, validated
  audited settings, restricted TV device credentials, cooperative cross-process DB locking,
  checksum/integrity-verified full backups, fail-closed restore and pre-migration backup.
  `.venv\Scripts\python.exe -m pytest -q` — 54 passed in 12.50s, PASS — Simulated; one
  upstream Starlette httpx deprecation warning. Compileall, pip check and diff check pass.
  Manual backend setup/maintenance documented in `CGO_V2_INSTALLATION.md`.
- Correction to initial Motos blocker: repository access works; README 404 was absence on
  main. Implementation schema found on feature/v2-foundation at 3e0cafb7378503e11bd02573ec78fe4471da1681.
  See `CGO_V2_MOTOS_CONTRACT.md`; live TLS/grants/source environment/coverage still blocked.
- M1 remains in progress: master history/mappings, broader configuration/account lifecycle,
  backup scheduling (M6), and integration/UI acceptance are not complete. No M2–M8 completion claim.
- Last committed checkpoint: f46d5ff (M0). Current changes validated before next scoped commit.

- M0 repository discovery completed: `CGO_V2_TECHNICAL_PLAN.md` and reproducible
  `CGO_V2_BASELINE_INVENTORY.json` (15 V1 source files). Live contracts remain explicit gates.
- Correct root/remote/feature branch independently verified; prior 8 tests, compileall and
  diff check passed. Expanded baseline: `.venv\Scripts\python.exe -m pytest -q` — 38 passed,
  PASS — Simulated. No production process or collector launched.
- Scoped Git staging approval resolved index.lock restriction; scoped pip approval resolved
  package access (sandbox DNS returned access denied, outside-sandbox PyPI download succeeded).
  Installed isolated dependencies in requirements-v2.txt. Flutter CLI verified live: 3.47.0,
  Dart 3.13.0; no longer stalled with SDK-cache permission.
- 281 browser-profile files untracked under scoped approval; local Cookies path confirmed
  present, tracked profile count now zero. Historical exposure remains under review; no push,
  profile content read, profile deletion or history rewrite.
- Motos source schema not accessible: no local checkout found, GitHub connector returned
  404/no matches. Credentials/schema/TLS/read-only grants required before live M3 work.
- Next: M1 authenticated API and configuration, preserving existing storage/policy foundation.
- Earlier checkpoint below is retained as handoff history; its environment blockers are
  superseded by the verified results above. Implementation commit recorded in Git history.

- Milestone: M0 inventory; M1 isolated storage foundation started independently.
- Completed: verified local Windows filesystem and terminal; identified project root and Git branch/remote; synchronized the attached D78 plan; inspected the Streamlit entry points, processing, matching, effectiveness, CloudTalk, database and scheduler modules; identified tracked browser profile risk. Created three isolated V2 SQLite schemas and server-side permission policy with eight passing tests.
- In progress: exact KPI/data-contract inventory; remaining M1 authentication, API, permissions and configuration.
- Files modified: `docs/CGO_V2_MASTER_PLAN.md`, `.gitignore`.
- Files created: this progress file, `docs/CGO_V2_IMPLEMENTATION_REPORT.md`, `cgo_v2/__init__.py`, `cgo_v2/storage.py`, `cgo_v2/permissions.py`, `tests/test_storage.py`, `tests/test_permissions.py`. Ignored local `.venv` created.
- Latest successful tests: `.venv\Scripts\python.exe -m unittest discover -s tests -v` — 8 passed (PASS — Simulated); `.venv\Scripts\python.exe -m compileall -q cgo_v2 tests` and `git diff --check` passed. Local access/source inspections PASS — Live.
- Pending tests: Flutter CLI version (command stalled, cache reports 3.47.0); pytest not installed; API/integration/security/UI and legacy parity not yet tested.
- Known errors: `git rm --cached` and `git add` both fail because Git cannot create `.git/index.lock` (permission denied), including after verbal user authorization. Pip failed resolving `pypi.org`; retries stopped. This is connectivity, not a software failure.
- Latest validated Git commit: `fb52bba` (plan only, pre-implementation). No V2 implementation commit.
- Uncommitted changes: plan synchronization, ignore rule, docs, V2 storage and tests. Verify with `git status --short` before resuming.
- Blockers: sandbox grants `.git` read only despite user consent, so staging/commits cannot proceed; PyPI DNS currently unavailable. Existing tracked CloudTalk profile has 281 files; local files were neither read nor deleted. Historic commits may already contain sensitive material.
- Next action: finish exact M0 KPI/contract inventory and M1 authentication/API after dependencies become available. After filesystem grant changes, untrack browser profile from the index without deleting local files, run validation, commit scoped work. Retry package installation only after internet restoration.

## Resume procedure

Read this file and the implementation report; check `git status --short --branch`, `git log -1 --oneline`, active processes and the current source files. Verify network before remote operations. Preserve all uncommitted work. Repeat only interrupted or invalidated checks. Do not run the legacy scheduler alongside V2 collectors.
