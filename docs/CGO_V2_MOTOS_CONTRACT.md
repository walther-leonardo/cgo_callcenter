# Motos read-only source discovery

## Latest verified continuation (supersedes historical gates below)

Live TiDB TLS/schema/index/2026 coverage validation already passed under explicit D79. D82
operational projection counts scheduled IDs individually and excludes cancelled/rescheduled raw
history. Default monthly operational horizon matches the existing Autos downloader. Source branch
and agent/workshop mappings remain manually configured, never inferred from these diagnostics.

New fixed bounded service-category check for branches 2/4, [2026-11-01,2026-12-01) passed Live:
35 grouped service combinations, 2.698s; no customer or agent records. All observed groups were
imported. Values include MEC Mantenimiento Preventivo, MEC Garantía, MEC Reparaciones Generales,
MEC Diagnóstico, accessories/additional/washing services and maintenance kilometer descriptions.
Source importer names the third legacy CSV field TipoLlamada, but observed values there are
service descriptions such as MOT - SERV. -MANT 500; do not treat this as call direction.
call_direction is null in these observed groups. Literal vacio means missing legacy detail, not
an invented service. Distinct current/new appointment service semantics need their own coverage.

Preventivo/Diagnóstico/Garantía match existing classification; some general repairs/other services
remain INDETERMINADO. Owner's D15 classification choice is pending; no guessed Correctivo alias
or policy eligibility has been activated. Artifact: CGO_V2_MOTOS_SERVICE_CONTRACT.json.
Imported creator names are preserved separately from new app user IDs; mapping must distinguish
legacy source identity from importer/system ownership, without automatic name matching.

Owner resolved the classification question as D83: use the unchanged existing classifier;
unmatched services remain INDETERMINADO for explicit policy eligibility. Do not add inferred
Correctivo aliases. Earlier pending-question language above retains the diagnostic sequence only.

## Current amendment D79

The owner explicitly authorizes root solely for fixed Motos reads because a dedicated user
cannot currently be created. `CGO_V2_TIDB_ALLOW_ELEVATED_ACCOUNT=true` is required; default mode
retains the original grant restrictions. All extraction uses fixed parameterized SELECTs,
necessary metadata and consistent-read transaction control. No source DDL/DML/user/grant
operations or write probes, no JWT loading, and no credential disclosure. TLS CA/hostname
verification and time/query bounds remain mandatory. Exact SQL execution registration adds
an application boundary even in elevated mode. Residual risk: no database-enforced write
protection for root. Replacing credentials and disabling the flag restores dedicated-account
mode without architectural changes. The original discovery notes below retain their dates;
D79 supersedes their mandatory read-only-account statements. Live checks await file readiness.

2026-12-13. Source repository access confirmed through GitHub connector after branch discovery.
The initial README 404 was a missing file on `main`, not evidence of missing repository permission.
`main` holds planning only. Inspected implementation: `feature/v2-foundation`, commit
`3e0cafb7378503e11bd02573ec78fe4471da1681`. No source code or TiDB data was modified.

Inspected files at that commit:

- `backend/migrations/001_initial_schema.sql`, blob f1ee92bf7ff92a565c021463be7af9ba9c6ed121.
- `backend/migrations/004_call_attribution.sql`, blob 92b592817a9c1141aafbf54fb794c8a08253cee7.
- `backend/migrations/006_legacy_history.sql`, blob d7a01fe97de58409d95986cb124881f54b0e1b1e.
- `backend/app/database.py`, `backend/app/call_center.py`, `backend/app/appointments.py`.
- `docs/ESQUEMA_BASE_DATOS_V2.md`, `docs/ESTADO_TI_DB_DEV.md`, `docs/CARGA_HISTORIAL_LEGACY.md`.

## Actual schema contract (repository, not live validation)

`appointments.id` unsigned BIGINT PK is stable V2 identity; `legacy_id_lg` is separate nullable
unique legacy identity (IDs may have been remapped). `branch_id` references `branches.id`;
branches have `code`, `name`, `timezone_name`. Source seed includes PAN, SM, SM_MML and SUR;
CGO Motos currently requires San Miguel/Surquillo, so configure explicit source→CGO workshop
mapping and do not silently include PAN/SM_MML in CGO totals.

Scheduled DATE + nullable TIME are Lima wall-clock. `created_date` plus nullable `created_time`
are historical creation fields; do not invent midnight for unknown legacy times. `updated_at`
and `cancelled_at` are nullable DATETIME(6); source documentation says UTC audit metadata.
Validate live session timezone and observed conversions before an incremental watermark.

Status enum at application level: scheduled/cancelled/rescheduled. Cancellation retains the
row and updates status, cancelled metadata and updated_at. Rescheduling retains the previous
row as rescheduled, creates a new ID and links it through rescheduled_from_appointment_id.
Do not infer physical deletion from missing a partial page. Active operational counts must
not double count old/new rescheduling rows; effectiveness attribution must retain raw lineage
and be reviewed against legacy matching semantics before enabling live results.

Analytical fields available: plate, phone, vehicle_model; service_level_1_snapshot,
service_level_2_snapshot, service_level_3_snapshot; created_by_user_id nullable and
legacy_created_by_name; call_direction/campaign_snapshot nullable after migration 004.
Use manually configured immutable agent/workshop mappings. Never join or select password_hash,
tokens, client secrets or unrelated customer document/email/comment fields without a validated
analytical need. Source current app_users identity can be mapped by ID; legacy name is a distinct
manual identifier, not an automatic name match.

Indexes in supplied DDL: primary id; planner (branch_id,scheduled_date,scheduled_time,status);
created_date, plate/document/phone/name/service/rescheduled_from; call_direction/campaign;
legacy_id_lg unique. No supplied updated_at index. Do not alter source indexes/schema. Inspect
live EXPLAIN for bounded branch/date/keyset reads before selecting a polling query. Prefer
complete bounded operational snapshots if timestamp deltas cannot capture creations, edits,
cancellations, moved-out-of-range records and removals reliably. Local checkpoint advances
only after a complete successful atomic persistence; page failure preserves prior valid state.

Read-only historical diagnostics, once dedicated credentials are configured: verify TLS cipher,
current account/grants, applied table/column/index contracts, min/max scheduled_date, counts by
month/status/branch, NULL times, unmapped identifiers, Jan-2026 coverage and complete matching
boundary context. No DDL/DML or test write to validate grants. Credentials must lack writes,
DDL, FILE, administrative grants and GRANT OPTION. TLS CA and hostname verification mandatory.

Source history documentation describes a Dec-6 trial CSV of 83,178 rows with 46 unknown times,
and planned controlled replacement at cutover. These are external documented observations,
not current CGO live results or confirmation that the connected database is production.
Confirm exact source database/environment and whether trial rows have been replaced before
claiming complete history or business acceptance. Do not clean up/migrate source data from CGO.

## Remaining gate

Dedicated read-only account, host/port/database, trusted CA, source environment confirmation,
live grants/schema/EXPLAIN/coverage checks and manual identity/workshop configuration are not
yet available. Static contract discovery is PASS — Live repository read; TiDB connection/data
validation is NOT RUN/BLOCKED. D70 SQL collection remains read-only and separate from dashboards.

Update after owner assistance: operational source environment confirmed; CA exists in the local
Citas Motos checkout, whose branch/HEAD match the pinned source. A supplied root username was
refused; no root connection/password access. Owner is preparing a dedicated SELECT-only account.
Collector prototype and tests now exist in cgo_v2/tidb.py, with dotenv fields in .env.example.
Live grants, actual deployed schema/index efficiency and historical coverage remain blocked.
TiDB documentation states READ ONLY transaction syntax still permits writes; grant verification
and fixed allowlisted reads are mandatory. Source: https://docs.pingcap.com/tidb/stable/sql-statement-start-transaction/
