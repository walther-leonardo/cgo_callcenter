"""Autos cache adapter reusing V1 pure rules, with isolated atomic V2 persistence."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
from io import StringIO
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from metricas import agregar_bucket, comparar_snapshots
from procesamiento import MAPEO_COLUMNAS, _convertir_fecha_excel, construir_vista_operativa_citas
from reportes import construir_reporte_canal_agenda, construir_reporte_servicios

from .auth import AccessError
from .storage import DatabaseSet

LIMA = ZoneInfo("America/Lima")
COLUMNS = list(MAPEO_COLUMNAS.values())


def read_autos_export(path: Path) -> pd.DataFrame:
    """Preserve V1 normalization, accepting the independently observed advisor header.

    V1 remains unchanged. Two advisor headers are ambiguous and rejected rather than guessed.
    """
    frame = pd.read_excel(path)
    alternate = "CITA - ASESOR DE SERVICIO"
    canonical = "ASESOR DE SERVICIO"
    if alternate in frame and canonical in frame:
        raise ValueError("Ambiguous advisor columns")
    if alternate in frame:
        frame = frame.rename(columns={alternate:canonical})
    missing = set(MAPEO_COLUMNAS) - set(frame.columns)
    if missing:
        raise ValueError("Missing ClearMechanic headers")
    frame = frame[list(MAPEO_COLUMNAS)].rename(columns=MAPEO_COLUMNAS).copy()
    frame["id_cita"] = pd.to_numeric(frame.id_cita,errors="coerce")
    frame = frame.loc[frame.id_cita.notna()].copy()
    frame["id_cita"] = frame.id_cita.astype(int)
    scheduled = parse_export_dates(frame.fecha_programada)
    frame["fecha_programada"] = scheduled.dt.normalize()
    frame["hora_programada"] = scheduled.dt.strftime("%H:%M")
    frame["fecha_creacion"] = parse_export_dates(frame.fecha_creacion)
    for column in ("estatus_cita","motivo_visita","origen_cita","persona_agenda","nombre","celular","asesor_servicio","modelo","placa"):
        frame[column] = frame[column].astype("string").str.strip()
    frame["kilometraje"] = pd.to_numeric(frame.kilometraje,errors="coerce")
    frame = normalize(frame)
    if not frame.empty and frame.fecha_programada.isna().all():
        raise ValueError("Export contains no valid scheduled dates")
    return frame.sort_values(["fecha_programada","hora_programada"]).reset_index(drop=True)


def parse_export_dates(series: pd.Series) -> pd.Series:
    # pd.to_numeric(datetime64) returns epoch units; those are not Excel day serials.
    # Keep actual datetimes, and apply the legacy serial/text parser only to other values.
    if pd.api.types.is_datetime64_any_dtype(series.dtype):
        return pd.to_datetime(series,errors="coerce")
    result = pd.Series(pd.NaT,index=series.index,dtype="datetime64[ns]")
    actual = series.map(lambda value:isinstance(value,(datetime,date,pd.Timestamp)))
    if actual.any():
        result.loc[actual] = pd.to_datetime(series.loc[actual],errors="coerce")
    if (~actual).any():
        result.loc[~actual] = _convertir_fecha_excel(series.loc[~actual])
    return result


def normalize(raw: pd.DataFrame) -> pd.DataFrame:
    if set(COLUMNS) - set(raw.columns):
        raise ValueError("Missing normalized ClearMechanic columns")
    raw = raw[COLUMNS].copy()
    ids = pd.to_numeric(raw.id_cita,errors="raise")
    if ids.isna().any() or (ids % 1 != 0).any() or ids.duplicated().any() or (ids < 1).any():
        raise ValueError("Appointment IDs must be unique positive integers")
    raw["id_cita"] = ids.astype("int64")
    for column in ("fecha_programada","fecha_creacion"):
        raw[column] = pd.to_datetime(raw[column],errors="coerce")
    raw["fecha_programada"] = raw["fecha_programada"].dt.normalize()
    return raw


def serialize(raw: pd.DataFrame) -> str:
    return raw.sort_values("id_cita").to_json(orient="records",date_format="iso",force_ascii=False)


def deserialize(value: str) -> pd.DataFrame:
    return normalize(pd.read_json(StringIO(value),orient="records") if value != "[]" else pd.DataFrame(columns=COLUMNS))


def buckets(raw: pd.DataFrame, on_date: date) -> dict:
    counted = agregar_bucket(raw,pd.Timestamp(on_date))
    return {name:int(counted.bucket.eq(name).sum()) for name in ("PASADO","HOY","MANANA","PASADO_MANANA_O_MAS","SIN_FECHA")}


def summarize(raw: pd.DataFrame, previous: pd.DataFrame | None, first: pd.DataFrame | None, on_date: date) -> dict:
    current = construir_vista_operativa_citas(raw)
    summary = {"agenda_actual":len(current),"agenda_buckets":buckets(current,on_date),
        "ultimo_corte":None,"nuevas_desde_inicio_dia":None}
    if previous is not None:
        delta = comparar_snapshots(construir_vista_operativa_citas(previous),current)
        raw_changes = comparar_snapshots(previous,raw)["cambios"]
        summary["ultimo_corte"] = {"nuevas":len(delta["nuevas"]),"nuevas_buckets":buckets(delta["nuevas"],on_date),
            "desaparecidas":len(delta["desaparecidas"]),
            "cambios_estado":sum(row["tipo_cambio"] == "CAMBIO_ESTADO" for row in raw_changes),
            "reprogramaciones":len({row["id_cita"] for row in raw_changes if row["tipo_cambio"] == "REPROGRAMACION"})}
    # A first successful snapshot establishes its own explicit zero delta reference.
    day_delta = comparar_snapshots(construir_vista_operativa_citas(first) if first is not None else current,current)
    summary["nuevas_desde_inicio_dia"] = {"total":len(day_delta["nuevas"]),"buckets":buckets(day_delta["nuevas"],on_date)}
    return summary


class AutosCache:
    def __init__(self, databases: DatabaseSet):
        self.databases = databases

    def import_excel(self, path: Path, observed_at: datetime) -> int:
        return self.persist(read_autos_export(path),observed_at)

    def persist(self, raw: pd.DataFrame, observed_at: datetime) -> int:
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Observation timestamp must include timezone")
        raw = normalize(raw)
        timestamp = observed_at.astimezone(timezone.utc).isoformat()
        business_date = observed_at.astimezone(LIMA).date()
        payload = serialize(raw)
        checksum = hashlib.sha256(payload.encode()).hexdigest()
        with self.databases.connect("autos") as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute("SELECT id,checksum FROM operational_snapshots WHERE source='clearmechanic' AND observed_at=?",(timestamp,)).fetchone()
            if existing:
                if existing[1] != checksum:
                    raise ValueError("Conflicting snapshot at the same observation timestamp")
                return existing[0]
            previous = connection.execute("SELECT observed_at,raw_json FROM operational_snapshots WHERE source='clearmechanic' ORDER BY observed_at DESC LIMIT 1").fetchone()
            if previous and timestamp <= previous[0]:
                raise ValueError("Operational snapshots must advance observation time")
            first = connection.execute("SELECT raw_json FROM operational_snapshots WHERE source='clearmechanic' AND business_date=? ORDER BY observed_at LIMIT 1",(business_date.isoformat(),)).fetchone()
            summary = summarize(raw,deserialize(previous[1]) if previous else None,deserialize(first[0]) if first else None,business_date)
            cursor = connection.execute(
                "INSERT INTO operational_snapshots(source,observed_at,business_date,checksum,raw_json,summary_json) VALUES ('clearmechanic',?,?,?,?,?)",
                (timestamp,business_date.isoformat(),checksum,payload,json.dumps(summary,ensure_ascii=False)),
            )
            snapshot_id = cursor.lastrowid
            connection.execute(
                "INSERT INTO source_status(source,last_success_at,last_attempt_at,state,checkpoint) VALUES ('clearmechanic',?,?,'actualizado',?) "
                "ON CONFLICT(source) DO UPDATE SET last_success_at=excluded.last_success_at,last_attempt_at=excluded.last_attempt_at,"
                "state='actualizado',error_code=NULL,checkpoint=excluded.checkpoint",
                (timestamp,timestamp,str(snapshot_id)),
            )
            connection.commit()
            return snapshot_id

    def record_failure(self, attempted_at: datetime, code: str):
        if attempted_at.tzinfo is None or code not in {"authentication","timeout","schema","connection","invalid_export"}:
            raise ValueError("Structured source failure required")
        timestamp = attempted_at.astimezone(timezone.utc).isoformat()
        with self.databases.connect("autos") as connection:
            connection.execute(
                "INSERT INTO source_status(source,last_attempt_at,state,error_code) VALUES ('clearmechanic',?,'error',?) "
                "ON CONFLICT(source) DO UPDATE SET last_attempt_at=excluded.last_attempt_at,state='error',error_code=excluded.error_code",
                (timestamp,code),
            )
            connection.commit()

    def latest(self) -> dict:
        with self.databases.connect("autos") as connection:
            row = connection.execute("SELECT id,observed_at,summary_json FROM operational_snapshots WHERE source='clearmechanic' ORDER BY observed_at DESC LIMIT 1").fetchone()
            state = connection.execute("SELECT state,last_success_at FROM source_status WHERE source='clearmechanic'").fetchone()
        return {"available":row is not None,"version":str(row[0]) if row else None,
                "observed_at":row[1] if row else None,"state":state[0] if state else "sin_datos",
                "last_success_at":state[1] if state else None,"summary":json.loads(row[2]) if row else None}

    def trend(self) -> dict:
        with self.databases.connect("autos") as connection:
            latest = connection.execute("SELECT observed_at,business_date FROM operational_snapshots WHERE source='clearmechanic' ORDER BY observed_at DESC LIMIT 1").fetchone()
            if not latest:
                return {"available":False,"points":[],"previous_day":None,"comparison":None}
            prior = connection.execute("SELECT max(business_date) FROM operational_snapshots WHERE source='clearmechanic' AND business_date<?",(latest[1],)).fetchone()[0]
            today = connection.execute("SELECT observed_at,summary_json FROM operational_snapshots WHERE source='clearmechanic' AND business_date=? ORDER BY observed_at",(latest[1],)).fetchall()
            prior_rows = connection.execute("SELECT observed_at,summary_json FROM operational_snapshots WHERE source='clearmechanic' AND business_date=? ORDER BY observed_at",(prior,)).fetchall() if prior else []
        cutoff = datetime.fromisoformat(latest[0]).astimezone(LIMA).time()
        reference = None
        for timestamp,payload in prior_rows:
            if datetime.fromisoformat(timestamp).astimezone(LIMA).time() <= cutoff:
                reference = (timestamp,json.loads(payload))
        last = json.loads(today[-1][1])
        comparison = None
        if reference:
            current_count = last["nuevas_desde_inicio_dia"]["total"]
            prior_count = reference[1]["nuevas_desde_inicio_dia"]["total"]
            comparison = {"today":current_count,"previous":prior_count,"difference":current_count-prior_count,
                          "variation":(current_count-prior_count)/prior_count if prior_count else None,
                          "reference_observed_at":reference[0]}
        return {"available":True,"business_date":latest[1],"previous_day":prior,"comparison":comparison,
                "points":[{"observed_at":timestamp,"agenda_buckets":json.loads(payload)["agenda_buckets"],
                    "nuevas_desde_inicio_dia":json.loads(payload)["nuevas_desde_inicio_dia"]} for timestamp,payload in today]}

    def table(self, on_date: date, kind: str) -> dict:
        with self.databases.connect("autos") as connection:
            row = connection.execute("SELECT raw_json FROM operational_snapshots WHERE source='clearmechanic' ORDER BY observed_at DESC LIMIT 1").fetchone()
        if not row:
            return {"available":False,"columns":[],"rows":[]}
        raw = construir_vista_operativa_citas(deserialize(row[0]))
        builder = {"services":construir_reporte_servicios,"channels":construir_reporte_canal_agenda}.get(kind)
        if builder is None:
            raise ValueError("Unknown table")
        report = builder(raw,on_date)
        # Pandas round-trip removes numpy scalars/NaN without changing table column structure.
        data = json.loads(report.to_json(orient="split",date_format="iso",force_ascii=False))
        return {"available":True,"columns":data["columns"],"rows":data["data"]}

    def cleanup(self, now: date, retention_days: int = 7) -> int:
        if not 1 <= retention_days <= 365:
            raise ValueError("Invalid retention")
        with self.databases.connect("autos") as connection:
            connection.execute("BEGIN IMMEDIATE")
            latest = connection.execute("SELECT id,business_date FROM operational_snapshots WHERE source='clearmechanic' ORDER BY observed_at DESC LIMIT 1").fetchone()
            if not latest:
                return 0
            prior = connection.execute("SELECT max(business_date) FROM operational_snapshots WHERE source='clearmechanic' AND business_date<?",(latest[1],)).fetchone()[0]
            cursor = connection.execute(
                "DELETE FROM operational_snapshots WHERE source='clearmechanic' AND business_date<? AND business_date<>? AND business_date<>? AND id<>?",
                ((now-timedelta(days=retention_days-1)).isoformat(),latest[1],prior or latest[1],latest[0]),
            )
            connection.commit()
            return cursor.rowcount
