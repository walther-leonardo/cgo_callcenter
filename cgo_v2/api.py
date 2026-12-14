"""CGO V2 API factory; never launches collectors or opens V1 databases."""
from __future__ import annotations

import json
import os
import secrets
from datetime import datetime, date
from zoneinfo import ZoneInfo
import sqlite3
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import Field,ValidationError

from .auth import AccessError, IdentityService, Session, audit, digest
from .permissions import allowed
from .settings import CATALOG, StrictModel, validate_setting,BackupRetention
from .storage import DatabaseSet, SCHEMA_VERSION
from .masters import MasterService, iso_date
from .operational import AutosCache
from .motos_operational import MotosCache
from .cloudtalk import CloudTalkCache
from .targets import TargetService
from .commissions import CommissionService
from .formulas import evaluate, money_cents
from .scheduling import freshness
from .effectiveness import EffectivenessService
from .notifications import NotificationService
from .capacity import CapacityService

UnitName = Literal["autos", "motos"]
RoleName = Literal["superadmin", "admin", "supervisor", "viewer"]


class Login(StrictModel):
    username: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=1, max_length=256, repr=False)


class ChangePassword(StrictModel):
    current_password: str = Field(min_length=1, max_length=256, repr=False)
    new_password: str = Field(min_length=12, max_length=256, repr=False)


class ResetPassword(StrictModel):
    password: str = Field(min_length=12, max_length=256, repr=False)


class NewUser(Login):
    role: RoleName
    units: list[UnitName] = Field(max_length=2)
    agent_id: int | None = Field(default=None, gt=0)


class NewAgent(StrictModel):
    display_name: str = Field(min_length=1, max_length=120)
    primary_unit: UnitName
    authorized_units: list[UnitName] = Field(default_factory=list, max_length=2)
    effective_from: str | None = None


class AccessChange(StrictModel):
    role: RoleName
    units: list[UnitName] = Field(max_length=2)
    agent_id: int | None = Field(default=None, gt=0)
    active: bool
    reason: str = Field(min_length=1, max_length=500)


class Assignment(StrictModel):
    unit: UnitName
    effective_from: str
    reason: str = Field(min_length=1, max_length=500)


class NewWorkshop(StrictModel):
    unit: UnitName
    display_name: str = Field(min_length=1, max_length=120)


class WorkshopCapacity(StrictModel):
    effective_from: str
    weekday_capacity: int | None = Field(default=None,ge=0,le=100000)
    saturday_capacity: int | None = Field(default=None,ge=0,le=100000)
    reason: str = Field(min_length=1,max_length=500)


class WorkshopCap(StrictModel):
    on_date: str
    capacity: int | None = Field(default=None,ge=0,le=100000)
    reason: str = Field(min_length=1,max_length=500)


class NewMapping(StrictModel):
    source: Literal["clearmechanic","cloudtalk","databricks","tidb"]
    external_id: str = Field(min_length=1, max_length=200)
    agent_id: int | None = Field(default=None, gt=0)
    workshop_id: int | None = Field(default=None, gt=0)
    effective_from: str
    effective_to: str | None = None
    reason: str = Field(min_length=1, max_length=500)


class EndMapping(StrictModel):
    effective_to: str
    reason: str = Field(min_length=1, max_length=500)


class MonthlyTarget(StrictModel):
    month: str
    amount: str
    reason: str = Field(min_length=1,max_length=500)


class Reduction(StrictModel):
    agent_id: int | None = Field(default=None,gt=0)
    from_date: str
    to_date: str
    fraction: str
    kind: str
    reason: str = Field(min_length=1,max_length=500)
    supersedes_id: int | None = Field(default=None,gt=0)
    use_capacity_suggestion: bool = False
    capacity_version: str | None = Field(default=None,max_length=64)


class Policy(StrictModel):
    month: str
    expression: str = Field(max_length=2000)
    base_incentive: str
    rounding: Literal["half_even"] = "half_even"
    eligible_services: list[str]
    reason: str = Field(min_length=1,max_length=500)


class Simulation(StrictModel):
    expression: str = Field(max_length=2000)
    result: str
    target: str
    base_incentive: str
    rounding: Literal["half_even"] = "half_even"


class MonthRequest(StrictModel):
    month: str


class AdjustmentDecision(StrictModel):
    approve: bool
    reason: str = Field(min_length=1,max_length=500)


class MatchingCorrection(StrictModel):
    presence_id: str = Field(min_length=1,max_length=200)
    appointment_id: str = Field(min_length=1,max_length=200)
    reason: str = Field(min_length=1,max_length=500)


class AlertAcknowledgement(StrictModel):
    reason: str = Field(min_length=1,max_length=500)


class Subscription(StrictModel):
    endpoint: str = Field(max_length=4096)
    p256dh: str = Field(max_length=200,repr=False)
    auth: str = Field(max_length=200,repr=False)


class SubscriptionRemoval(StrictModel):
    endpoint: str = Field(max_length=4096)


class NotificationRule(StrictModel):
    user_id: int = Field(gt=0)
    event: Literal["operational_summary","technical_alert"]
    enabled: bool
    weekday_times: list[str] | None = None
    saturday_times: list[str] | None = None


class SettingChange(StrictModel):
    value: dict
    reason: str = Field(min_length=1, max_length=500)


class NewDevice(StrictModel):
    label: str = Field(min_length=1, max_length=120)
    unit: UnitName
    lifetime_days: int = Field(default=90, ge=1, le=365)


def create_app(instance_root: Path, *, identity: IdentityService | None = None) -> FastAPI:
    """Explicit isolated instance; initialization/migration is a separate host command."""
    databases = DatabaseSet(Path(instance_root).resolve())
    legacy_data = Path(__file__).resolve().parents[1] / "data"
    if databases.root == legacy_data or databases.root.is_relative_to(legacy_data):
        raise ValueError("V2 instance must be separate from legacy data")
    for name in ("config", "autos", "motos"):
        if not databases.path(name).is_file():
            raise RuntimeError("Initialize the isolated V2 instance before serving")
        with databases.connect(name) as connection:
            if connection.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
                raise RuntimeError("Run host-only schema migration before serving")
    identity = identity or IdentityService(databases)
    if identity.databases.root.resolve() != databases.root:
        raise ValueError("Identity service must use the same isolated instance")
    app = FastAPI(title="CGO V2", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.identity = identity
    masters = MasterService(databases,identity.clock)
    autos = AutosCache(databases)
    targets = TargetService(databases,identity.clock)
    commissions = CommissionService(databases,identity.clock)
    effectiveness = EffectivenessService(databases)
    notifications = NotificationService(databases,clock=lambda:datetime.fromtimestamp(identity.clock(),ZoneInfo("America/Lima")))
    prefix = "/api/v2"

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        if request.headers.get("content-length", "0").isdigit() and int(request.headers.get("content-length", "0")) > 16384:
            return JSONResponse({"detail": "Solicitud demasiado grande"}, status_code=413)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(AccessError)
    async def access_error(request: Request, error: AccessError):
        headers = {"Retry-After": str(error.retry_after)} if error.retry_after else {}
        if error.status == 401:
            headers["WWW-Authenticate"] = "Bearer"
        return JSONResponse({"detail": error.message}, status_code=error.status, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError):
        # Default validation includes input values, potentially passwords. Strip them.
        return JSONResponse({"detail": [{"loc": list(e["loc"]), "type": e["type"]}
                                        for e in error.errors()]}, status_code=422)

    @app.exception_handler(sqlite3.Error)
    async def database_error(request: Request, error: sqlite3.Error):
        return JSONResponse({"detail": "Servicio temporalmente no disponible"}, status_code=503)

    def session(request: Request) -> Session:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer":
            raise AccessError(401, "Sesión requerida")
        return identity.authenticate(token)

    def ready(current: Session = Depends(session)) -> Session:
        if current.must_change_password:
            raise AccessError(403, "Debe cambiar su contraseña")
        return current

    def require(current: Session, action: str, unit: str):
        if not allowed(current.principal, action, unit):
            raise AccessError(403, "Acceso denegado")

    @app.get(prefix + "/health")
    def health():
        return {"service": "cgo-v2", "status": "ok"}

    @app.post(prefix + "/auth/login")
    def login(data: Login, request: Request):
        return identity.login(data.username, data.password, request.client.host if request.client else "unknown")

    @app.get(prefix + "/auth/me")
    def me(current: Session = Depends(session)):
        return dict(user_id=current.principal.user_id, role=current.principal.role,
                    units=sorted(current.principal.units), agent_id=current.principal.agent_id,
                    must_change_password=current.must_change_password)

    @app.post(prefix + "/auth/password", status_code=204)
    def password(data: ChangePassword, current: Session = Depends(session)):
        identity.change_password(current, data.current_password, data.new_password)
        return Response(status_code=204)

    @app.post(prefix + "/auth/logout", status_code=204)
    def logout(current: Session = Depends(session)):
        identity.logout(current)
        return Response(status_code=204)

    @app.post(prefix + "/users", status_code=201)
    def users(data: NewUser, current: Session = Depends(ready)):
        return {"id": identity.create_user(current.principal, data.username, data.password, data.role,
                                           set(data.units), data.agent_id)}

    @app.post(prefix + "/users/{user_id}/reset-password", status_code=204)
    def reset(user_id: int, data: ResetPassword, current: Session = Depends(ready)):
        identity.reset_password(current.principal, user_id, data.password)
        return Response(status_code=204)

    @app.put(prefix + "/users/{user_id}/access", status_code=204)
    def update_access(user_id: int, data: AccessChange, current: Session = Depends(ready)):
        identity.update_access(current.principal,user_id,data.role,set(data.units),data.agent_id,data.active,data.reason)
        return Response(status_code=204)

    @app.get(prefix + "/users")
    def list_users(current: Session = Depends(ready)):
        if current.principal.role not in {"superadmin","admin"}:
            raise AccessError(403,"Acceso denegado")
        result = []
        with databases.connect("config") as connection:
            for user_id, username, role, agent_id, active in connection.execute("SELECT id,username,role,agent_id,active FROM users ORDER BY id"):
                units = {r[0] for r in connection.execute("SELECT unit FROM user_units WHERE user_id=?",(user_id,))}
                if identity.can_manage(current.principal,role,units):
                    result.append(dict(id=user_id,username=username,role=role,agent_id=agent_id,active=bool(active),units=sorted(units)))
        return {"users":result}

    @app.post(prefix + "/agents", status_code=201)
    def agents(data: NewAgent, current: Session = Depends(ready)):
        require(current, "business_rules", data.primary_unit)
        units = set(data.authorized_units) | {data.primary_unit}
        masters.require(current.principal,units)
        effective_from = iso_date(data.effective_from) if data.effective_from else datetime.fromtimestamp(identity.clock(),ZoneInfo("America/Lima")).date().isoformat()
        if not data.display_name.strip():
            raise AccessError(422, "Nombre requerido")
        with databases.connect("config") as connection:
            cursor = connection.execute("INSERT INTO agents(display_name,primary_unit) VALUES (?,?)",
                                        (data.display_name.strip(), data.primary_unit))
            agent_id = cursor.lastrowid
            connection.executemany("INSERT INTO agent_authorized_units VALUES (?,?)",[(agent_id,unit) for unit in sorted(units)])
            connection.execute("INSERT INTO agent_assignments VALUES (?,?,?,?,?)",
                               (agent_id,effective_from,data.primary_unit,current.principal.user_id,"Asignación inicial registrada"))
            audit(connection, int(identity.clock()), current.principal.user_id, "agent_created", f"agent:{agent_id}",
                  after=data.model_dump())
            connection.commit()
        return {"id": agent_id}

    @app.post(prefix + "/agents/{agent_id}/assignments", status_code=201)
    def assignment(agent_id: int, data: Assignment, current: Session = Depends(ready)):
        masters.assign(current.principal,agent_id,data.unit,data.effective_from,data.reason)
        return {"effective_from":data.effective_from,"unit":data.unit}

    @app.post(prefix + "/workshops", status_code=201)
    def workshop(data: NewWorkshop, current: Session = Depends(ready)):
        require(current,"business_rules",data.unit)
        if not data.display_name.strip():
            raise AccessError(422,"Nombre requerido")
        with databases.connect("config") as connection:
            try:
                cursor = connection.execute("INSERT INTO workshops(unit,display_name) VALUES (?,?)",(data.unit,data.display_name.strip()))
            except sqlite3.IntegrityError:
                raise AccessError(409,"Taller ya registrado") from None
            workshop_id = cursor.lastrowid
            audit(connection,int(identity.clock()),current.principal.user_id,"workshop_created",f"workshop:{workshop_id}",after=data.model_dump())
            connection.commit()
        return {"id":workshop_id}

    @app.post(prefix + "/workshops/{workshop_id}/capacity",status_code=201)
    def capacity_write(workshop_id: int,data: WorkshopCapacity,current: Session=Depends(ready)):
        return {"version":CapacityService(databases,identity.clock).configure(current.principal,workshop_id,**data.model_dump())}

    @app.post(prefix + "/workshops/{workshop_id}/date-caps",status_code=201)
    def date_cap_write(workshop_id: int,data: WorkshopCap,current: Session=Depends(ready)):
        return {"version":CapacityService(databases,identity.clock).limit(current.principal,workshop_id,**data.model_dump())}

    @app.get(prefix + "/units/{unit}/capacity-suggestion")
    def capacity_read(unit: UnitName,date: date,current: Session=Depends(ready)):
        require(current,"targets",unit)
        return CapacityService(databases,identity.clock).suggestion(unit,date.isoformat())

    @app.post(prefix + "/mappings", status_code=201)
    def mapping(data: NewMapping, current: Session = Depends(ready)):
        return {"id":masters.map_identifier(current.principal,**data.model_dump())}

    @app.put(prefix + "/mappings/{mapping_id}/end", status_code=204)
    def end_mapping(mapping_id: int, data: EndMapping, current: Session = Depends(ready)):
        masters.end_mapping(current.principal,mapping_id,data.effective_to,data.reason)
        return Response(status_code=204)

    @app.get(prefix + "/units/{unit}/settings")
    def settings(unit: UnitName, current: Session = Depends(ready)):
        require(current, "business_rules", unit)
        result = {name: {"value": model().model_dump(), "configured": False} for name, model in CATALOG.items()}
        with databases.connect("config") as connection:
            for name, value, updated_at, updated_by in connection.execute(
                "SELECT name,value_json,updated_at,updated_by FROM settings WHERE unit=?", (unit,),
            ):
                if name in CATALOG:
                    result[name] = dict(value=json.loads(value), configured=True, updated_at=updated_at, updated_by=updated_by)
        return result

    @app.get(prefix + "/units/{unit}/masters")
    def master_list(unit: UnitName,current: Session=Depends(ready)):
        require(current,"business_rules",unit)
        with databases.connect("config") as connection:
            agents = []
            for identifier,name,primary,active in connection.execute("SELECT a.id,a.display_name,a.primary_unit,a.active FROM agents a JOIN agent_authorized_units u ON u.agent_id=a.id WHERE u.unit=? ORDER BY a.id",(unit,)):
                units = [r[0] for r in connection.execute("SELECT unit FROM agent_authorized_units WHERE agent_id=? ORDER BY unit",(identifier,))]
                if current.principal.role!="superadmin" and not set(units)<=current.principal.units: continue
                history = [dict(zip(("effective_from","unit","reason"),r)) for r in connection.execute("SELECT effective_from,unit,reason FROM agent_assignments WHERE agent_id=? ORDER BY effective_from",(identifier,))]
                agents.append(dict(id=identifier,display_name=name,primary_unit=primary,active=bool(active),authorized_units=units,assignments=history))
            workshops = [dict(zip(("id","display_name","active"),r)) for r in connection.execute("SELECT id,display_name,active FROM workshops WHERE unit=? ORDER BY id",(unit,))]
            ids,workshop_ids = {a["id"] for a in agents},{w["id"] for w in workshops}
            cursor = connection.execute("SELECT id,source,external_id,agent_id,workshop_id,effective_from,effective_to,reason FROM source_mappings ORDER BY id")
            names = [d[0] for d in cursor.description]
            mappings = [dict(zip(names,row)) for row in cursor if row[3] in ids or row[4] in workshop_ids]
        return {"agents":agents,"workshops":workshops,"mappings":mappings}

    @app.get(prefix + "/shared-settings/backup")
    def backup_settings(current: Session=Depends(ready)):
        require(current,"integration_status","autos")
        with databases.connect("config") as connection:
            row = connection.execute("SELECT value_json FROM settings WHERE unit='shared' AND name='backup_retention'").fetchone()
        return {"value":BackupRetention.model_validate(json.loads(row[0]) if row else {}).model_dump()}

    @app.put(prefix + "/shared-settings/backup")
    def backup_settings_write(data: SettingChange,current: Session=Depends(ready)):
        require(current,"integration_status","autos")
        if not data.reason.strip(): raise AccessError(422,"Motivo requerido")
        try: value = BackupRetention.model_validate(data.value).model_dump()
        except ValidationError: raise AccessError(422,"Retención inválida") from None
        with databases.connect("config") as connection:
            before = connection.execute("SELECT value_json FROM settings WHERE unit='shared' AND name='backup_retention'").fetchone()
            now = int(identity.clock())
            connection.execute("INSERT INTO settings VALUES ('shared','backup_retention',?,?,?) ON CONFLICT(unit,name) DO UPDATE SET value_json=excluded.value_json,updated_at=excluded.updated_at,updated_by=excluded.updated_by",(json.dumps(value),str(now),current.principal.user_id))
            audit(connection,now,current.principal.user_id,"backup_retention","shared",before=json.loads(before[0]) if before else None,after={"value":value,"reason":data.reason.strip()})
            connection.commit()
        return {"value":value}

    @app.get(prefix + "/tv/devices")
    def tv_device_list(current: Session=Depends(ready)):
        require(current,"integration_status","autos")
        with databases.connect("config") as connection:
            cursor = connection.execute("SELECT id,label,unit,created_at,expires_at,revoked_at FROM tv_devices ORDER BY id")
            names = [d[0] for d in cursor.description]
            return {"devices":[dict(zip(names,row)) for row in cursor]}

    @app.put(prefix + "/units/{unit}/settings/{name}")
    def update_setting(unit: UnitName, name: str, data: SettingChange, current: Session = Depends(ready)):
        require(current, "schedules" if name in {"appointment_schedule","cloudtalk_schedule","recovery","historical_schedule"} else "business_rules", unit)
        if not data.reason.strip():
            raise AccessError(422, "Motivo requerido")
        value = validate_setting(name, data.value)
        now = int(identity.clock())
        with databases.connect("config") as connection:
            connection.execute("BEGIN IMMEDIATE")
            before = connection.execute("SELECT value_json FROM settings WHERE unit=? AND name=?", (unit,name)).fetchone()
            connection.execute(
                "INSERT INTO settings VALUES (?,?,?,?,?) ON CONFLICT(unit,name) DO UPDATE SET "
                "value_json=excluded.value_json,updated_at=excluded.updated_at,updated_by=excluded.updated_by",
                (unit,name,json.dumps(value),str(now),current.principal.user_id),
            )
            audit(connection, now, current.principal.user_id, "setting_changed", f"{unit}:{name}",
                  before=json.loads(before[0]) if before else None, after={"value":value,"reason":data.reason.strip()})
            connection.commit()
        return {"value":value,"updated_at":str(now)}

    @app.get(prefix + "/units/{unit}/status")
    def status(unit: UnitName, current: Session = Depends(ready)):
        require(current, "aggregate", unit)
        with databases.connect(unit) as connection:
            rows = connection.execute("SELECT source,last_success_at,last_attempt_at,state FROM source_status ORDER BY source").fetchall()
        result = [dict(zip(("source","last_success_at","last_attempt_at","state"),row)) for row in rows]
        for source in result:
            if source["source"] in {"clearmechanic","tidb","cloudtalk"}:
                source["state"] = with_freshness(unit,source,'cloudtalk_schedule' if source['source']=='cloudtalk' else 'appointment_schedule')["freshness"]
        return {"sources":result}

    @app.get(prefix + "/units/{unit}/integrations")
    def integrations(unit: UnitName, current: Session = Depends(ready)):
        require(current, "integration_status", unit)
        with databases.connect(unit) as connection:
            rows = connection.execute("SELECT source,last_success_at,last_attempt_at,state,error_code,checkpoint FROM source_status ORDER BY source").fetchall()
        return {"sources": [dict(zip(("source","last_success_at","last_attempt_at","state","error_code","checkpoint"),row)) for row in rows]}

    @app.post(prefix + "/tv/devices", status_code=201)
    def authorize_device(data: NewDevice, current: Session = Depends(ready)):
        if current.principal.role != "superadmin":
            raise AccessError(403, "Acceso denegado")
        if not data.label.strip():
            raise AccessError(422, "Nombre requerido")
        token = secrets.token_urlsafe(32)
        now = int(identity.clock())
        expires = now + data.lifetime_days * 86400
        with databases.connect("config") as connection:
            cursor = connection.execute(
                "INSERT INTO tv_devices(label,unit,token_hash,created_at,expires_at,authorized_by) VALUES (?,?,?,?,?,?)",
                (data.label.strip(), data.unit, digest(token), now, expires, current.principal.user_id),
            )
            device_id = cursor.lastrowid
            audit(connection, now, current.principal.user_id, "tv_authorized", f"tv:{device_id}",
                  after={"unit":data.unit,"expires_at":expires})
            connection.commit()
        return {"id":device_id,"device_token":token,"expires_at":expires,"unit":data.unit}

    @app.delete(prefix + "/tv/devices/{device_id}", status_code=204)
    def revoke_device(device_id: int, current: Session = Depends(ready)):
        if current.principal.role != "superadmin":
            raise AccessError(403, "Acceso denegado")
        with databases.connect("config") as connection:
            cursor = connection.execute("UPDATE tv_devices SET revoked_at=? WHERE id=?",
                                        (int(identity.clock()),device_id))
            if not cursor.rowcount:
                raise AccessError(404, "Dispositivo no encontrado")
            audit(connection, int(identity.clock()), current.principal.user_id, "tv_revoked", f"tv:{device_id}")
            connection.commit()
        return Response(status_code=204)

    def authorize_tv_request(unit: str, request: Request):
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token or len(token) > 256:
            raise AccessError(401, "Credencial de dispositivo requerida")
        with databases.connect("config") as connection:
            device = connection.execute(
                "SELECT unit FROM tv_devices WHERE token_hash=? AND revoked_at IS NULL AND expires_at>?",
                (digest(token),int(identity.clock())),
            ).fetchone()
        if not device:
            raise AccessError(401, "Credencial de dispositivo inválida")
        if device[0] != unit:
            raise AccessError(403, "Acceso denegado")

    @app.get(prefix + "/tv/units/{unit}/status")
    def tv_status(unit: UnitName, request: Request):
        authorize_tv_request(unit,request)
        with databases.connect(unit) as connection:
            rows = connection.execute("SELECT source,last_success_at,state FROM source_status ORDER BY source").fetchall()
        return {"unit":unit,"sources":[dict(zip(("source","last_success_at","state"),row)) for row in rows]}

    def with_freshness(unit,payload,schedule_name='appointment_schedule'):
        from .settings import source_schedule,nonworking_holidays
        now = datetime.fromtimestamp(identity.clock(),ZoneInfo("America/Lima"))
        return {**payload,"freshness":freshness(now,payload.get("last_success_at") or payload.get("observed_at"),source_schedule(databases,unit,schedule_name),nonworking_holidays(databases,unit,now.date()))}

    def operational_payload(unit):
        return with_freshness(unit,autos.latest() if unit=="autos" else MotosCache(databases).latest())

    def operational_response(request: Request,unit="autos"):
        payload = operational_payload(unit)
        tag = '"' + digest(json.dumps(payload,sort_keys=True)) + '"'
        if request.headers.get("if-none-match") == tag:
            return Response(status_code=304,headers={"ETag":tag})
        return JSONResponse(payload,headers={"ETag":tag})

    @app.get(prefix + "/units/autos/operational/version")
    def autos_version(current: Session = Depends(ready)):
        require(current,"aggregate","autos")
        payload = operational_payload("autos")
        return {key:payload[key] for key in ("version","state","last_success_at","freshness")}

    @app.get(prefix + "/units/autos/operational")
    def autos_operational(request: Request, current: Session = Depends(ready)):
        require(current,"aggregate","autos")
        return operational_response(request)

    @app.get(prefix + "/units/autos/operational/trend")
    def autos_trend(current: Session = Depends(ready)):
        require(current,"aggregate","autos")
        return autos.trend()

    @app.get(prefix + "/units/autos/reports/{kind}")
    def autos_report(kind: Literal["services","channels"], date: date, current: Session = Depends(ready)):
        require(current,"export","autos")
        return autos.table(date,kind)

    @app.get(prefix + '/units/motos/reports/{kind}')
    def motos_report(kind: Literal['services','channels'],date: date,current: Session=Depends(ready)):
        require(current,'export','motos')
        return MotosCache(databases).table(date,kind)

    @app.get(prefix + '/units/motos/operational/trend')
    def motos_trend(current: Session=Depends(ready)):
        require(current,'aggregate','motos')
        return MotosCache(databases).trend()

    @app.get(prefix + '/tv/units/{unit}/operational/trend')
    def tv_trend(unit: UnitName,request: Request):
        authorize_tv_request(unit,request)
        return autos.trend() if unit=='autos' else MotosCache(databases).trend()

    @app.get(prefix + "/tv/units/autos/operational")
    def autos_tv_operational(request: Request):
        authorize_tv_request("autos",request)
        return operational_response(request)

    @app.get(prefix + "/units/{unit}/agents/{agent_id}/targets")
    def target_read(unit: UnitName,agent_id: int,month: str,current: Session=Depends(ready)):
        return targets.read(current.principal,unit,agent_id,month)

    @app.post(prefix + "/units/{unit}/agents/{agent_id}/targets",status_code=201)
    def target_write(unit: UnitName,agent_id: int,data: MonthlyTarget,current: Session=Depends(ready)):
        return {"version":targets.set_target(current.principal,unit,agent_id,**data.model_dump())}

    @app.post(prefix + "/units/{unit}/reductions",status_code=201)
    def reduction_write(unit: UnitName,data: Reduction,current: Session=Depends(ready)):
        return {"version":targets.reduce(current.principal,unit,**data.model_dump())}

    @app.get(prefix + "/units/{unit}/reductions")
    def reductions_read(unit: UnitName,agent_id: int | None=None,current: Session=Depends(ready)):
        if current.principal.role=="viewer":
            if agent_id is not None and agent_id!=current.principal.agent_id:
                raise AccessError(403,"Acceso denegado")
            agent_id = current.principal.agent_id
        if not allowed(current.principal,"individual" if agent_id is not None else "export",unit,subject_agent_id=agent_id):
            raise AccessError(403,"Acceso denegado")
        with databases.connect("config") as connection:
            query = "SELECT id,agent_id,from_date,to_date,fraction,kind,reason,actor_user_id,created_at,supersedes_id,capacity_basis_json FROM target_reductions WHERE unit=?"
            parameters = [unit]
            if agent_id is not None:
                query += " AND (agent_id=? OR agent_id IS NULL)";parameters.append(agent_id)
            cursor = connection.execute(query+" ORDER BY id DESC LIMIT 1000",parameters)
            names = [d[0] for d in cursor.description]
            result=[dict(zip(names,row)) for row in cursor.fetchall()]
        from .targets import exact,decimal_text
        for reduction in result:
            value=exact(reduction['fraction'])
            reduction['fraction']=decimal_text(value);reduction['fraction_exact']=[value.numerator,value.denominator]
            basis=reduction.pop('capacity_basis_json')
            reduction['capacity_basis']=json.loads(basis) if basis else None
        return {"reductions":result}

    @app.post(prefix + "/units/{unit}/commission-policies",status_code=201)
    def policy_write(unit: UnitName,data: Policy,current: Session=Depends(ready)):
        return {"version":commissions.policy(current.principal,unit,**data.model_dump())}

    @app.get(prefix + "/units/{unit}/commission-policies")
    def policy_read(unit: UnitName,month: str,current: Session=Depends(ready)):
        from .targets import month_start
        from .formulas import LEGACY_EXPRESSION
        from efectividad_reportes import TODOS_TIPOS_SERVICIO
        require(current,"commission_policy",unit)
        month_start(month)
        with databases.connect("config") as connection:
            cursor = connection.execute("SELECT id,month,expression,base_incentive,money_rounding,eligible_services_json,reason,created_at FROM commission_policies WHERE unit=? AND month=? ORDER BY id DESC",(unit,month))
            names = [d[0] for d in cursor.description]
            versions = [dict(zip(names,row)) for row in cursor.fetchall()]
        for version in versions:
            version["eligible_services"] = json.loads(version.pop("eligible_services_json"))
            from .targets import exact,decimal_text
            version['base_incentive']=decimal_text(exact(version['base_incentive']))
        return {"versions":versions,"service_catalog":list(TODOS_TIPOS_SERVICIO),"legacy_expression":LEGACY_EXPRESSION}

    @app.post(prefix + "/units/{unit}/commission-simulation")
    def simulate(unit: UnitName,data: Simulation,current: Session=Depends(ready)):
        from .targets import exact
        require(current,"commission_policy",unit)
        target = exact(data.target)
        if target<=0:
            raise AccessError(422,"Meta positiva requerida para simulación")
        value = evaluate(data.expression,dict(result=data.result,target=data.target,achievement=exact(data.result)/target,base_incentive=data.base_incentive))
        return {"amount_cents":money_cents(value,data.rounding),"simulation":True}

    @app.get(prefix + "/units/{unit}/agents/{agent_id}/commission")
    def commission_read(unit: UnitName,agent_id: int,month: str,current: Session=Depends(ready)):
        return commissions.read(current.principal,unit,agent_id,month)

    @app.get(prefix + "/units/{unit}/agents/{agent_id}/results/version")
    def individual_version(unit: UnitName,agent_id: int,month: str,current: Session=Depends(ready)):
        if not allowed(current.principal,"individual",unit,subject_agent_id=agent_id):
            raise AccessError(403,"Acceso denegado")
        from .targets import month_start
        month_start(month)
        with databases.connect(unit) as connection:
            calculation = connection.execute("SELECT max(id) FROM commission_calculations WHERE agent_id=? AND month=?",(agent_id,month)).fetchone()[0]
            periods = connection.execute("SELECT report_start,report_end,observed_at,input_version FROM effectiveness_reconciliations ORDER BY report_start,report_end").fetchall()
        return {"version":digest(json.dumps([commissions._input_guard(unit,agent_id,month),calculation,periods]))}

    @app.post(prefix + "/units/{unit}/agents/{agent_id}/commission/close",status_code=201)
    def commission_close(unit: UnitName,agent_id: int,data: MonthRequest,current: Session=Depends(ready)):
        return {"id":commissions.close(current.principal,unit,agent_id,data.month)}

    @app.get(prefix + "/units/{unit}/commission-adjustments")
    def adjustment_list(unit: UnitName,current: Session=Depends(ready)):
        return {"adjustments":commissions.adjustments(current.principal,unit)}

    @app.post(prefix + "/units/{unit}/commission-adjustments/{adjustment_id}/decision",status_code=204)
    def adjustment_decide(unit: UnitName,adjustment_id: int,data: AdjustmentDecision,current: Session=Depends(ready)):
        commissions.decide(current.principal,unit,adjustment_id,data.approve,data.reason)
        return Response(status_code=204)

    @app.get(prefix + "/units/{unit}/jobs")
    def job_list(unit: UnitName,current: Session=Depends(ready)):
        require(current,"integration_status",unit)
        with databases.connect(unit) as connection:
            cursor = connection.execute("SELECT source,state,last_attempt_at,last_success_at,next_scheduled_at,error_code,retries FROM job_status ORDER BY source")
            names = [d[0] for d in cursor.description]
            return {"jobs":[dict(zip(names,row)) for row in cursor.fetchall()]}

    @app.get(prefix + "/units/{unit}/integration-alerts")
    def integration_alerts(unit: UnitName,current: Session=Depends(ready)):
        require(current,"integration_status",unit)
        with databases.connect(unit) as connection:
            rows = connection.execute("SELECT source,error_code,occurred_at,resolved_at FROM integration_alerts ORDER BY occurred_at DESC").fetchall()
        return {"alerts":[dict(zip(("source","error_code","occurred_at","resolved_at"),row)) for row in rows]}

    def public_preferences(unit):
        with databases.connect("config") as connection:
            row = connection.execute("SELECT value_json FROM settings WHERE unit=? AND name='polling'",(unit,)).fetchone()
        return {"polling":validate_setting("polling",json.loads(row[0]) if row else {})}

    @app.get(prefix + "/units/{unit}/preferences")
    def preferences(unit: UnitName,current: Session=Depends(ready)):
        require(current,"aggregate",unit)
        return public_preferences(unit)

    @app.get(prefix + "/tv/units/{unit}/preferences")
    def device_preferences(unit: UnitName,request: Request):
        authorize_tv_request(unit,request)
        return public_preferences(unit)

    @app.get(prefix + "/units/{unit}/agents")
    def unit_agents(unit: UnitName,current: Session=Depends(ready)):
        require(current,"export",unit)
        with databases.connect("config") as connection:
            rows = connection.execute("SELECT a.id,a.display_name FROM agents a JOIN agent_authorized_units u ON u.agent_id=a.id WHERE u.unit=? AND a.active=1 ORDER BY a.display_name",(unit,)).fetchall()
        return {"agents":[{"id":row[0],"display_name":row[1]} for row in rows]}

    @app.get(prefix + "/units/{unit}/cloudtalk")
    def cloudtalk_summary(unit: UnitName,date: date,current: Session=Depends(ready)):
        return with_freshness(unit,CloudTalkCache(databases,identity.clock).read(current.principal,unit,date),'cloudtalk_schedule')

    @app.get(prefix + "/units/{unit}/cloudtalk/agents")
    def cloudtalk_agents(unit: UnitName,date: date,current: Session=Depends(ready)):
        return with_freshness(unit,CloudTalkCache(databases,identity.clock).read(current.principal,unit,date,agents=True),'cloudtalk_schedule')

    @app.get(prefix + "/units/{unit}/cloudtalk/version")
    def cloudtalk_version(unit: UnitName,date: date,current: Session=Depends(ready)):
        return with_freshness(unit,CloudTalkCache(databases,identity.clock).version(current.principal,unit,date),'cloudtalk_schedule')

    @app.get(prefix + "/units/motos/operational/version")
    def motos_version(current: Session=Depends(ready)):
        require(current,"aggregate","motos")
        payload = operational_payload("motos")
        return {key:payload[key] for key in ("version","state","last_success_at","freshness")}

    @app.get(prefix + "/units/motos/operational")
    def motos_operational(request: Request,current: Session=Depends(ready)):
        require(current,"aggregate","motos")
        return operational_response(request,"motos")

    @app.get(prefix + "/tv/units/motos/operational")
    def motos_device_operational(request: Request):
        authorize_tv_request("motos",request)
        return operational_response(request,"motos")

    @app.get(prefix + "/units/{unit}/effectiveness")
    def effectiveness_read(unit: UnitName,start: date,end: date,agent_id: int | None=None,current: Session=Depends(ready)):
        if not date(2026,1,1)<=start<end or (end-start).days>366:
            raise AccessError(422,"Período inválido")
        if current.principal.role=="viewer":
            if agent_id is not None and agent_id!=current.principal.agent_id:
                raise AccessError(403,"Acceso denegado")
            agent_id = current.principal.agent_id
        return effectiveness.read(current.principal,unit,start,end,agent_id)

    @app.get(prefix + "/units/{unit}/effectiveness/summary")
    def effectiveness_summary(unit: UnitName,start: date,end: date,current: Session=Depends(ready)):
        if not date(2026,1,1)<=start<end or (end-start).days>366:
            raise AccessError(422,"Período inválido")
        return effectiveness.summary(current.principal,unit,start,end)

    @app.get(prefix + '/units/{unit}/effectiveness/scorecards')
    def effectiveness_scorecards(unit: UnitName,year: int,month: int,agent_id: int | None=None,group: str='TODOS',services: str | None=None,current: Session=Depends(ready)):
        return effectiveness.scorecards(current.principal,unit,year,month,agent_id,group,None if services is None else services.split(',') if services else [])

    @app.get(prefix + '/units/{unit}/effectiveness/version')
    def effectiveness_version(unit: UnitName,year: int,agent_id: int | None=None,current: Session=Depends(ready)):
        return effectiveness.scorecard_version(current.principal,unit,year,agent_id)

    @app.get(prefix + '/units/{unit}/effectiveness/candidates')
    def effectiveness_candidates(unit: UnitName,appointment_id: str,current: Session=Depends(ready)):
        return effectiveness.candidates(current.principal,unit,appointment_id)

    @app.get(prefix + '/units/{unit}/effectiveness/alerts')
    def historical_alerts(unit: UnitName,current: Session=Depends(ready)):
        return effectiveness.alerts(current.principal,unit)

    @app.post(prefix + '/units/{unit}/effectiveness/alerts/{alert_id}/acknowledge',status_code=204)
    def historical_acknowledge(unit: UnitName,alert_id: int,data: AlertAcknowledgement,current: Session=Depends(ready)):
        effectiveness.acknowledge(current.principal,unit,alert_id,data.reason)
        return Response(status_code=204)

    @app.post(prefix + "/units/{unit}/matching-overrides")
    def matching_override(unit: UnitName,data: MatchingCorrection,current: Session=Depends(ready)):
        return effectiveness.override(current.principal,unit,data.presence_id,data.appointment_id,data.reason)

    @app.get(prefix + "/push/public-key")
    def push_public_key(current: Session=Depends(ready)):
        path = os.environ.get("CGO_V2_PUSH_CONFIG")
        if not path: return {"available":False,"public_key":None}
        from .push_delivery import PushSettings
        return {"available":True,"public_key":PushSettings.from_file(path).public_key()}

    @app.post(prefix + "/units/{unit}/push-subscriptions",status_code=204)
    def push_subscription(unit: UnitName,data: Subscription,current: Session=Depends(ready)):
        notifications.subscribe(current.principal,unit,data.endpoint,data.p256dh,data.auth)
        return Response(status_code=204)

    @app.delete(prefix + "/push-subscriptions",status_code=204)
    def remove_subscription(data: SubscriptionRemoval,current: Session=Depends(ready)):
        notifications.unsubscribe(current.principal,data.endpoint)
        return Response(status_code=204)

    @app.get(prefix + '/units/{unit}/notification-rules')
    def notification_configuration(unit: UnitName,current: Session=Depends(ready)):
        return notifications.configuration(current.principal,unit)

    @app.put(prefix + "/units/{unit}/notification-rules",status_code=204)
    def notification_rule(unit: UnitName,data: NotificationRule,current: Session=Depends(ready)):
        notifications.configure(current.principal,unit,**data.model_dump())
        return Response(status_code=204)

    return app


def from_environment() -> FastAPI:
    root = os.environ.get("CGO_V2_INSTANCE_ROOT")
    if not root:
        raise RuntimeError("CGO_V2_INSTANCE_ROOT is required and must identify an isolated V2 instance")
    app = create_app(Path(root))
    frontend = os.environ.get("CGO_V2_FRONTEND_BUILD")
    if frontend:
        from .web import mount_frontend
        mount_frontend(app,frontend)
    return app
