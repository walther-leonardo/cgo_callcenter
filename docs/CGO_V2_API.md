# CGO V2 internal API contract

M1 contract specified 2026-12-13 before route implementation. These are local application
interfaces, not assumed external source endpoints. Base `/api/v2`. JSON requests reject
extra fields. Identity, role, unit access and own-agent binding come only from persisted
server-side accounts. All authenticated responses use Cache-Control: no-store.

Authentication uses a random opaque bearer token, returned only on successful login and
stored as SHA-256 server-side. No authentication cookie, URL token or client-provided role.
HTTPS is required outside loopback; no permissive CORS. Human sessions expire after eight
hours, revoked on password change/reset/deactivation. First login permits only me/password/
logout until password changed. Configurable technical defaults can be revisited without
altering business permissions. Login throttling persists per normalized username and socket
address (ignore forwarded address unless a future trusted proxy implementation validates it).

| Method/path | Request / result | Authorization |
|---|---|---|
| GET /health | service availability only, no paths/diagnostics | public |
| POST /auth/login | username,password → access_token,token_type,expires_at,must_change_password | throttled; generic 401 failure |
| GET /auth/me | user_id,role,units,agent_id,must_change_password | active human session |
| POST /auth/password | current_password,new_password; revokes all sessions | active human session, including first change |
| POST /auth/logout | revoke current token, 204 | human session |
| POST /users | username,password,role,units,agent_id → id | Superadmin; Admin may create Supervisor/Viewer only in own units; Viewer requires valid agent |
| POST /users/{id}/reset-password | password; force first change, revoke sessions | same provisioning boundary, Admin cannot reset privileged or broader-unit accounts |
| POST /agents | display_name,primary_unit → immutable id | Superadmin/Admin within unit |
| GET /users | manageable accounts only, no hashes/tokens | Superadmin, Admin restricted to Supervisor/Viewer entirely within own units |
| PUT /users/{id}/access | role,units,agent_id,active,reason; revoke sessions | same before/after management boundary; preserve one active Superadmin |
| POST /agents/{id}/assignments | unit,effective_from,reason; append effective-date history | Superadmin/Admin authorized for every affected agent unit |
| POST /workshops | unit,display_name → immutable id | Superadmin/Admin authorized unit |
| POST /mappings | source,external_id,agent_id or workshop_id,effective_from,effective_to,reason | Superadmin/Admin authorized for affected master |
| PUT /mappings/{id}/end | effective_to,reason; shorten/close validity with audit | same master scope; original mapping remains stored |
| GET /units/{unit}/settings | configured values and update metadata | Superadmin/Admin authorized unit |
| PUT /units/{unit}/settings/{name} | value,reason → saved setting | validated catalog, Superadmin/Admin per type; audited old/new |
| GET /units/{unit}/status | source freshness timestamps/state; no errors/checkpoints | any authorized human, Viewer requires agent binding |
| GET /units/{unit}/integrations | technical source state,error code,checkpoint | Superadmin only |

Settings initial catalog: `polling` (operational/cloudtalk/tv 60 sec, effectiveness 300 sec),
`retention` (operational seven days), and `appointment_schedule` (D71 normal/intensive weekday
and Saturday windows, Sunday off, Lima). Initial values are technical defaults, not historical
target/policy inputs. Only Superadmin may change appointment schedules; Admin may change
authorized unit polling/retention. Unknown names, malformed payloads and out-of-range values
are rejected. No secrets can be saved in the setting catalog. Later configuration domains
require explicit schema additions and tests before routes are added.

No operational KPI or individual-results endpoint until cached M2 contracts are implemented;
do not return fabricated zero data. No run/restart/pause/resume endpoints.

TV provisioning and its aggregate-only freshness contract are implemented together:

| Method/path | Contract | Authorization |
|---|---|---|
| POST /tv/devices | label,unit,lifetime_days (default 90, 1–365) → id,device_token,expires_at,unit; token returned once | Superadmin |
| DELETE /tv/devices/{id} | revoke credential, 204 | Superadmin |
| GET /tv/units/{unit}/status | unit and source/last_success_at/state only | valid non-revoked device credential for that exact unit |

Device tokens persist server-side as hashes, survive API/browser restart and expire/revoke.
They cannot authenticate as humans or access configuration, individual/monetary data, exports
or diagnostics. Human tokens cannot authenticate at TV endpoints. Aggregate KPI routes follow
with M2 cache contracts. Device provisioning must occur over HTTPS and never through URLs.

Agent creation also accepts `authorized_units` (primary is always included) and optional
`effective_from` ISO date. If omitted, initial assignment begins on current Lima date; it
does not backfill historical assignments. Source attribution resolves latest assignment at
the actual source date. Unknown earlier assignment remains unavailable. Mapping intervals
are [effective_from,effective_to), external IDs are exact strings, agents/workshops have
separate namespaces, overlapping ambiguous mappings are rejected. No automatic name matching.
Initial mapping/master configuration is empty, not inferred from source identities or V1 names.

Errors: 401 invalid/missing/expired session; 403 role/unit/first-change violation; 404 missing;
409 uniqueness/state conflict; 422 schema validation; 429 login throttle with Retry-After.
Passwords never appear in errors/audit. Unexpected database/transport exceptions must remain
server-side. Account changes audit actor/action/subject/time without password/hash/token.

## M2 Autos persisted operational read contract

Specify before implementation: GET `/units/autos/operational/version` returns version or null,
last_success_at and source state; authenticated authorized aggregate access. GET
`/units/autos/operational` returns available:false and summary:null when never collected,
otherwise latest valid aggregate summary plus observed timestamp/version/source state. Successful
empty data yields explicit zero counts with available:true. Failure retains last valid counts.
Summary includes only existing AGENDA_ACTUAL/date buckets, last-cut new/disappeared/state-change/
reschedule counts and new-since-day-start buckets. No customer or agent records in aggregate.
ETag/If-None-Match permits 304 on unchanged representation. No source queries from API requests.

GET `/units/autos/reports/services?date=YYYY-MM-DD` and `/units/autos/reports/channels?date=...`
return legacy local-cache table contracts: full MultiIndex column tuples serialized as arrays,
row values separately; no flattening/removal of columns. Restricted to roles permitted to
export/see unit individual tables; Viewer denied. No caller can choose a database path/source.
TV `/tv/units/autos/operational` uses device token validation only and the exact aggregate
projection; no table/customer/individual/monetary fields. Motos operational endpoints await M3.
No operational writes/job execution on HTTP; host importer only, isolated fixture/export first.
GET `/units/autos/operational/trend` returns current persisted business-date trend points and
the preceding successful operational snapshot date comparison, using latest prior-day sample
at or before current Lima cutoff. Missing reference returns null, never zero. Aggregate
authorized access; no customer/person fields. This implements the D17 operational-day
comparison, explicitly differing from V1 CloudTalk's calendar-day reference.

## M4 local business contracts

GET `/units/{unit}/agents/{agent_id}/targets?month=YYYY-MM`: own-only Viewer or authorized
individual access; missing configuration is explicit pending, exact fractions accompany decimal
representations. POST same path accepts month,amount(decimal string),reason; targets permission.
POST `/units/{unit}/reductions`: agent_id (nullable for unit closure),from_date,to_date inclusive,
fraction(decimal string),kind,reason,supersedes_id; reductions permission. No unauthorized absences.
POST `/units/{unit}/commission-policies`: month,expression,base_incentive,rounding,
eligible_services,reason; Superadmin only, syntax/boundary simulation before version activation.
POST `/units/{unit}/commission-simulation`: expression,result,target,base_incentive,rounding;
Superadmin only, simulation does not persist analytical results or enable closing.
GET `/units/{unit}/agents/{agent_id}/commission?month=...`: individual authorization;
approved original/adjusted totals and provisional result, no confidential adjustment details.
POST `/units/{unit}/agents/{agent_id}/commission/close`: month only, Superadmin; all prerequisites
come from persisted worker results, never caller-supplied payout/reconciliation assertions.
GET `/units/{unit}/commission-adjustments`: Superadmin register only.
POST `/units/{unit}/commission-adjustments/{id}/decision`: approve(bool),reason; Superadmin;
reject obsolete calculations. No HTTP route permits writing arbitrary calculated commission.
Historical targets/policies remain unset until an authorized user configures them. Zero-target
achievement remains pending until the open business decision is resolved. Explicit monetary
rounding required on each simulated policy; synthetic choices do not initialize real policies.

D80/D81 resolve those decisions: actual policies/simulation accept half_even only; zero target
means pending Superadmin review, never fabricated 0% or zero commission.

## M6 technical monitoring contract

GET `/units/{unit}/jobs` returns source,state,last attempt/success,next scheduled timestamp,
structured error code and retry count. GET `/units/{unit}/integration-alerts` returns deduplicated
technical alert state. Both Superadmin only. No write/process-control route. Source freshness
is derived from persisted timestamps and configured Lima appointment schedules; source writes
remain host worker operations only. Backup and cleanup jobs are host-only and local to CGO.

GET `/units/{unit}/preferences` returns public validated polling intervals only (authorized
aggregate access); TV `/tv/units/{unit}/preferences` requires unit-restricted device auth.
GET `/units/{unit}/agents` returns authorized unit agent IDs/display names for management;
Viewer denied. No authentication material or cross-unit results are included. Motos operational/
version/TV reads return explicit unavailable until a mapped projection is validated; no source SQL.

## M4 historical effectiveness cache contract

GET `/units/{unit}/effectiveness?start=YYYY-MM-DD&end=exclusive-date&agent_id=optional` reads
cached detail only; Viewer is bound to own server-side agent ID and cannot select peers.
GET `/units/{unit}/effectiveness/summary` returns existing unit aggregate period KPIs with
explicit available:false before verified cache exists. POST `/units/{unit}/matching-overrides`
accepts presence_id,appointment_id,reason; manual-correction permission, candidate eligibility
and one-to-one constraints. Recalculation uses local canonical input cache, not source requests
or scheduler/process controls. Manual overrides persist; incompatible updated source context
blocks replacement of the previous valid result. Unknown agent identities require review.

## M6 Web Push opt-in contracts

GET `/push/public-key`: authenticated human; returns public VAPID key/available only, never
private key/path/contact or database credentials. POST `/units/{unit}/push-subscriptions`:
endpoint,p256dh,auth; authorized human aggregate access, restricted HTTPS provider URLs and
key shapes. DELETE `/push-subscriptions`: endpoint, authenticated owner only. PUT
`/units/{unit}/notification-rules`: user_id,event,enabled,weekday_times,saturday_times;
notification permission with active authorized recipient; technical_alert requires both actor
and recipient Superadmin. Default rules absent/disabled. No custom rule/payload/body endpoint.
Predefined aggregate payloads ignore all financial/individual fields; confidential technical
push uses fixed brief text directing the Superadmin to authenticated diagnostics. Outbox is
deduplicated, delivery rechecks account/unit/role/opt-in, and restore revokes subscriptions.

## M3 Motos operational projection (D82)

Existing Motos operational/version/TV routes now project only the last complete local TiDB
snapshot with explicitly configured source-to-Motos workshop mappings. Count each scheduled
appointment ID once; exclude cancelled/rescheduled source rows, preserve raw lineage. No Autos
duplicate merging. Return the same aggregate count/bucket structure plus explicit date coverage;
partial host-import windows are labelled with their range, never represented as all-source history.
The scheduled operational collector uses the V1 downloader horizon (today through one calendar
month later, inclusive), read in <=31-day indexed chunks within one consistent source transaction.
No API source queries, individual data or credentials. Missing mapping/verified snapshot remains
unavailable; valid empty snapshot is zero. Failure retains the last successful projection.
Delta metrics require identical source branch/date coverage; otherwise return null for comparison.

## M4 management reads and local calculation safeguards

GET `/units/{unit}/commission-policies?month=YYYY-MM`: Superadmin only; version history for the
selected month, known legacy service catalog and legacy expression for explicit simulation/editing.
No policy is activated by reading or simulating. GET `/units/{unit}/reductions?agent_id=optional`:
management sees unit reductions/history; Viewer must be bound to own agent and receives only own
and unit-wide reductions. No peer absence/reason leakage. Existing POST contracts write versions.
Commission calculation state persists zero-target review. Closing/adjustment approval rechecks
source-result/manual-override/configuration signatures; stale reductions or source changes block
approval until host reconciliation. Cached reconciliation coverage is tracked by actual period;
unscanned months remain unavailable. Worker reconciles locally configured months without source
queries; host `reconcile-commissions` supports the same operation without closing/policy activation.

## M2/M3 CloudTalk cache and attribution

GET `/units/{unit}/cloudtalk?date=YYYY-MM-DD`: authorized aggregate access, existing call-count/
connected-duration indicators only, explicit source timestamp/coverage/attribution review status;
no agent list/phone/customer records. GET `/units/{unit}/cloudtalk/agents?date=...`: export-authorized
management only, complete legacy per-agent KPI columns. No direct source/browser requests.
Host adapter accepts a complete bounded day export with actual observation time. Reuses legacy
normalization/count/duration rules. Manual cloudtalk identifiers use stable ID when supplied,
otherwise explicit `name:<exact cleaned source label>` mappings; no fuzzy/automatic name matching.
Calls belong to dated primary unit, including temporary support. Unknown/missing assignments
remain unattributed/review-required and cannot fabricate unit zero. No legacy DB import or second
browser collector is enabled. Noninterfering live collection remains an acceptance gate.
Covered units must be explicitly declared on host import. An Autos-filtered export cannot
establish an empty Motos day. `/cloudtalk/version?date=...` provides a cheap local version read.

## Administration reads and shared maintenance settings

GET `/units/{unit}/masters`: Superadmin/Admin only, manageable agents/authorized units/assignment
history, unit workshops and source mappings. Admin cannot retrieve broader-unit masters they
cannot manage. GET `/tv/devices`: Superadmin only, label/unit/expiry/revocation, no token/hash.
GET/PUT `/shared-settings/backup`: Superadmin only; `{value:{retention_days:7},reason}` on PUT,
bounded 1–365 days and previous/new audited values. Three-file backup retention is global.
Unit settings add `recovery` (retries 3 after initial failure, 0–10; delay_seconds 5, 0–3600),
Superadmin writes only. Worker reloads source recovery settings for each run; source-specific
constraints remain enforced. Summary queue suppresses configured unit nonworking holidays.

GET `/units/{unit}/agents/{agent_id}/results/version?month=...`: own-bound Viewer or authorized
individual access; opaque version of local source/configuration/calculation inputs only.
Commission reads include the persisted calculation's actual eligible count, exact adjusted target,
achievement/base/formula, and preserved legacy tier/next-threshold fields when the legacy formula
is active. Missing/zero-target inputs stay null/pending; custom formulas do not invent legacy tiers.
No recalculation on HTTP and no confidential adjustment register in individual projections.

## Workshop capacity versions and approval evidence

POST `/workshops/{id}/capacity`: effective_from,weekday_capacity(nullable nonnegative integer),
saturday_capacity(nullable nonnegative integer),reason; Superadmin/Admin for workshop unit.
POST `/workshops/{id}/date-caps`: on_date,capacity(nullable integer),reason; same permission.
Zero is an explicit closure/cap, null means undefined normal capacity or clear date override.
Versions/audit are preserved; no external booking system writes or automatic target deduction.
GET `/units/{unit}/capacity-suggestion?date=...`: target-management permission (SA/Admin/Supervisor),
normal/restricted workshop values and version references, exact loss fraction only when all needed
references are known/valid; otherwise manual reduction required. Every suggestion requires approval.
Existing approved `workshop_capacity` reductions retain a server-generated capacity/version/date
evidence snapshot alongside actor/reason/fraction. Later capacity edits cannot rewrite that evidence.
Reduction requests may explicitly accept a one-day server suggestion with
`use_capacity_suggestion:true,capacity_version:<returned version>`; stale capacity versions are
rejected and the server stores the exact rational fraction, never the displayed rounded decimal.
Numeric strings support bounded exact rationals such as `1/3`; malformed/huge exponent/precision
inputs are rejected before large-number allocation. Decimal text is presentation only.

## Historical reconciliation and in-app review

Period coverage is unavailable when a later source read changes its matching context. Cached
detail remains reviewable; unavailable coverage never becomes a zero. Global closed components
are persisted together, with one current claim per presence. Manual corrections can use any
valid retained period context and preserve the original source observation timestamp.
GET `/units/{unit}/effectiveness/alerts`: manual-correction permission; up to 500 unacknowledged
post-maturation changes plus stale periods. No Viewer/TV access or individual/financial push.
POST `/units/{unit}/effectiveness/alerts/{id}/acknowledge`: `{reason}`; audited acknowledgement
only, without resolving matching conflicts, reconciling sources or approving commissions.
Maturity begins scheduled date +8 at 00:00 America/Lima. Initial backfill does not create alerts.
Commission reads expose `calculation_fresh`; changed source/config guards hide the stale
provisional result until worker reconciliation. Approved closing baselines remain preserved.

Unit settings add `historical_schedule` (Superadmin writes): `enabled:false`,
`start_date:"2026-01-01"` (first of a month, never before January 2026),
`current_times:["12:00","19:00"]` (2–8 distinct Lima daily times), `previous_time:"03:00"`.
The explicit worker `--databricks-config` option enables source-session capability; local settings
and verified complete workshop mappings are still required. Initialization handles one missing
older month per invocation, current month at least twice daily, previous month daily; older
reconciliation is also available through bounded host commands. HTTP does not launch jobs/OAuth.

GET `/units/{unit}/effectiveness/scorecards?year=2026&month=11&agent_id=...&group=TODOS&services=...`:
cached monthly/daily tables, filtered detail, source coverage and current-month cumulative chart.
Groups are TODOS/PREVENTIVO/NO_PREVENTIVO; services are comma-separated legacy classifier values.
Viewer is forced to its own agent; management may choose authorized agents or unit total. Missing
source coverage blanks results; missing targets remain null. Targets/achievement use approved V2
exact adjusted targets; D39's general target remains the same under service filters. Team targets
sum explicitly configured dated-primary agent targets only when all required targets exist. Original
and adjusted goals are returned separately; daily goals display one decimal, calculations stay exact.
No legacy target defaults or service/workshop target allocation.
GET `/units/{unit}/effectiveness/version?year=2026&agent_id=...`: opaque cached input version;
frontend checks every configured effectiveness interval (default 300 seconds), refetching only
on change. No source reads, commission calculation or job execution on either route.
GET `/units/{unit}/effectiveness/candidates?appointment_id=...`: manual-correction permission,
eligible candidates from a valid retained context, original creation precision and internal agent
display names. Invalid/stale context requires source reconciliation. The existing matching-overrides
POST applies explicit reviewed selection with a required reason; no automatic correction.

GET `/units/{unit}/notification-rules`: notification-admin permission; eligible active recipients
(ID, username, role, opted-in device count) and saved unit rules. Admin sees aggregate-summary
rules; Superadmin also sees technical rules for Superadmin recipients. Never returns endpoints,
subscription keys or tokens. Existing PUT explicitly updates recipient/event/enabled/schedule;
viewing the form never enables delivery. Browser opt-in remains a separate user action.

Unit setting `cloudtalk_schedule` uses the existing appointment-schedule schema and defaults,
but stores independent values per source/unit; Superadmin writes only. CloudTalk worker timing
and freshness use this setting, while appointment collectors keep `appointment_schedule`.

GET `/units/motos/reports/{services|channels}?date=...`: authorized management/export only,
cached active TiDB IDs (D82), explicitly mapped workshop/creator labels, unchanged service
classification and unknown advisor/direction preserved. Missing coverage/mapping is unavailable.
Uses the existing service/channel table purpose without injecting Autos advisor/agent defaults.
GET `/units/motos/operational/trend`: unit aggregate permission; current-day cached snapshots,
new appointments relative to the first comparable successful cut, previous successful operating
day at the same local cutoff. Changed/incomplete branch scope has no invented comparison.
GET `/tv/units/{unit}/operational/trend`: corresponding unit-only device credential; aggregates only.
