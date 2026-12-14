"""D82 operational projection: one active TiDB ID, no Autos booking deduplication."""
from datetime import datetime
import hashlib
import json
import pandas as pd

from metricas import comparar_snapshots
from .operational import buckets,LIMA


def canonical(records):
    frame = pd.DataFrame([dict(id_cita=row["id"],fecha_programada=row["scheduled_date"],
        hora_programada=row.get("scheduled_time"),estatus_cita=row["status"],
        persona_agenda=str(row.get("created_by_user_id") or ""),asesor_servicio="",origen_cita=row.get("call_direction")) for row in records],
        columns=["id_cita","fecha_programada","hora_programada","estatus_cita","persona_agenda","asesor_servicio","origen_cita"])
    frame["fecha_programada"] = pd.to_datetime(frame.fecha_programada,errors="raise")
    if frame.id_cita.duplicated().any() or not frame.estatus_cita.isin(["scheduled","cancelled","rescheduled"]).all():
        raise ValueError("Invalid persisted TiDB identity/status")
    return frame


def summarize(raw,previous,first,on_date):
    active = raw.loc[raw.estatus_cita.eq("scheduled")]
    summary = {"agenda_actual":len(active),"agenda_buckets":buckets(active,on_date),"ultimo_corte":None,"nuevas_desde_inicio_dia":None}
    if previous is not None:
        delta = comparar_snapshots(previous.loc[previous.estatus_cita.eq("scheduled")],active)
        changes = comparar_snapshots(previous,raw)["cambios"]
        summary["ultimo_corte"] = {"nuevas":len(delta["nuevas"]),"nuevas_buckets":buckets(delta["nuevas"],on_date),
            "desaparecidas":len(delta["desaparecidas"]),"cambios_estado":sum(r["tipo_cambio"]=="CAMBIO_ESTADO" for r in changes),
            "reprogramaciones":len({r["id_cita"] for r in changes if r["tipo_cambio"]=="REPROGRAMACION"})}
    if first is not None:
        delta = comparar_snapshots(first.loc[first.estatus_cita.eq("scheduled")],active)
        summary["nuevas_desde_inicio_dia"] = {"total":len(delta["nuevas"]),"buckets":buckets(delta["nuevas"],on_date)}
    return summary


class MotosCache:
    def __init__(self,databases): self.databases = databases

    def latest(self):
        missing = {"available":False,"version":None,"state":"sin_datos","observed_at":None,"last_success_at":None,"summary":None,"coverage":None}
        with self.databases.connect("motos") as connection:
            row = connection.execute("SELECT id,observed_at,business_date,checksum,raw_json,summary_json FROM operational_snapshots WHERE source='tidb' ORDER BY observed_at DESC LIMIT 1").fetchone()
            state = connection.execute("SELECT state,last_success_at FROM source_status WHERE source='tidb'").fetchone()
            if not row: return missing
            previous = connection.execute("SELECT raw_json,summary_json FROM operational_snapshots WHERE source='tidb' AND observed_at<? ORDER BY observed_at DESC LIMIT 1",(row[1],)).fetchone()
            first = connection.execute("SELECT raw_json,summary_json FROM operational_snapshots WHERE source='tidb' AND business_date=? ORDER BY observed_at LIMIT 1",(row[2],)).fetchone()
        coverage = (json.loads(row[5]) or {}).get("coverage")
        if not coverage or not coverage.get("complete") or not coverage.get("branches"):
            return {**missing,"state":"pending_configuration"}
        with self.databases.connect("config") as config:
            mapping = config.execute("SELECT m.external_id,m.workshop_id FROM source_mappings m JOIN workshops w ON w.id=m.workshop_id WHERE m.source='tidb' AND w.unit='motos' AND w.active=1 AND m.effective_from<=? AND (m.effective_to IS NULL OR m.effective_to>?) ORDER BY m.external_id",(row[2],row[2])).fetchall()
            required={r[0] for r in config.execute("SELECT id FROM workshops WHERE unit='motos' AND active=1")}
        mapped = {external for external,_ in mapping}
        covered={workshop for external,workshop in mapping if external in {str(branch) for branch in coverage['branches']}}
        if not all(str(branch) in mapped for branch in coverage["branches"]) or not required<=covered:
            return {**missing,"state":"pending_configuration"}
        raw = canonical(json.loads(row[4]))
        def comparable(candidate):
            if candidate and (json.loads(candidate[1]) or {}).get("coverage")==coverage:
                return canonical(json.loads(candidate[0]))
            return None
        summary = summarize(raw,comparable(previous),comparable(first),datetime.fromisoformat(row[1]).astimezone(LIMA).date())
        version = hashlib.sha256(json.dumps([row[0],row[3],mapping],sort_keys=True).encode()).hexdigest()
        return {"available":True,"version":version,"observed_at":row[1],"last_success_at":state[1] if state else row[1],
            "state":state[0] if state else "actualizado","summary":summary,"coverage":coverage}
