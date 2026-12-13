"""Unit-isolated CloudTalk normalization/cache, without starting a browser or V1 DB."""
from datetime import date,datetime,timezone
import hashlib
import json
from zoneinfo import ZoneInfo

import pandas as pd

from metricas_cloudtalk import construir_resumen_agentes

from .auth import AccessError
from .locking import instance_lock
from .masters import MasterService
from .permissions import allowed

RAW_COLUMNS = ["fecha","hora","duracion","tipo_llamada","agente","telefono_contacto"]
CALL_COLUMNS = ["id_evento","fecha","hora","fecha_hora","tipo_llamada","direccion","estado","duracion","duracion_segundos","agente","canal_agente","agent_id"]
METRIC_COLUMNS = ["entrantes_atendidas","salientes_realizadas","salientes_conectadas","salientes_no_conectadas","duracion_segundos"]


class CloudTalkCache:
    def __init__(self,databases,clock=lambda:datetime.now(timezone.utc).timestamp()):
        self.databases,self.clock = databases,clock

    def persist(self,raw,covered_dates,observed_at,*,covered_units):
        # Browser packages belong to host import/collection, never API startup/reads.
        from actualizador_cloudtalk import normalizar_cloudtalk
        if (observed_at.tzinfo is None or not 1<=len(covered_dates)<=2 or len(set(covered_dates))!=len(covered_dates)
            or any(type(day) is not date for day in covered_dates) or not covered_units or not set(covered_units)<={"autos","motos"}
            or len(raw)>100000 or set(RAW_COLUMNS)-set(raw.columns)):
            raise AccessError(422,"Exportación CloudTalk completa y acotada requerida")
        covered = sorted(day.isoformat() for day in covered_dates)
        timestamp = observed_at.astimezone(timezone.utc).isoformat()
        records = normalizar_cloudtalk(raw.copy()) if not raw.empty else pd.DataFrame(columns=CALL_COLUMNS)
        if not records.empty and not records.fecha.isin(covered).all():
            raise AccessError(422,"Llamadas fuera de la cobertura declarada")
        masters = MasterService(self.databases,self.clock)
        units = {unit:[] for unit in sorted(set(covered_units))}; unknown = set()
        # Freeze dated mappings/assignments through both local unit writes.
        with instance_lock(self.databases.root):
            event_owners = {}
            external_ids = raw["agent_external_id"].tolist() if "agent_external_id" in raw else [None]*len(records)
            for record,external in zip(records.to_dict("records"),external_ids):
                identifier = str(external).strip() if external is not None and pd.notna(external) and str(external).strip() else "name:"+str(record.get("agente") or "")
                agent = masters.resolve("cloudtalk",identifier,record["fecha"],"agent")
                unit = masters.primary_unit(agent,record["fecha"]) if agent is not None else None
                owner = (agent,unit,identifier)
                if record["id_evento"] in event_owners and event_owners[record["id_evento"]]!=owner:
                    raise AccessError(422,"Identidad de llamada ambigua; revisar mapeos")
                event_owners[record["id_evento"]] = owner
                if unit not in {"autos","motos"}:
                    unknown.add(identifier);continue
                if unit not in units:
                    raise AccessError(422,"La exportación contiene llamadas fuera de las unidades declaradas")
                call = {key:record.get(key) for key in CALL_COLUMNS}
                call.update(agente=f"agent:{agent}",agent_id=agent)
                units[unit].append(call)
            metadata = {"covered_dates":covered,"attribution_complete":not unknown}
            prepared = {}
            for unit,calls in units.items():
                # Deterministic source identity permits duration/status updates and rejects
                # contradictory duplicate events rather than silently double counting.
                by_id = {}
                for call in calls:
                    previous = by_id.get(call["id_evento"])
                    if previous is not None and previous!=call:
                        raise AccessError(422,"Identidad CloudTalk duplicada con datos contradictorios")
                    by_id[call["id_evento"]] = call
                payload = json.dumps(sorted(by_id.values(),key=lambda r:r["id_evento"]),sort_keys=True,ensure_ascii=False)
                summary = json.dumps(metadata,sort_keys=True)
                checksum = hashlib.sha256((payload+summary).encode()).hexdigest()
                prepared[unit] = payload,summary,checksum
            # Validate both units before the first local mutation. A host interruption
            # between SQLite commits can safely replay the same deterministic observation.
            for unit,(_,_,checksum) in prepared.items():
                with self.databases.connect(unit) as connection:
                    existing = connection.execute("SELECT checksum FROM operational_snapshots WHERE source='cloudtalk' AND observed_at=?",(timestamp,)).fetchone()
                    last = connection.execute("SELECT max(observed_at) FROM operational_snapshots WHERE source='cloudtalk'").fetchone()[0]
                    if existing and existing[0]!=checksum: raise AccessError(409,"Observación CloudTalk contradictoria")
                    if not existing and last and timestamp<=last: raise AccessError(409,"Observación CloudTalk fuera de orden")
            for unit,(payload,summary,checksum) in prepared.items():
                with self.databases.connect(unit) as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    if unknown and not units[unit]:
                        # Preserve the last valid snapshot/success, including across long outages.
                        connection.execute("INSERT INTO source_status(source,last_attempt_at,state,error_code) VALUES ('cloudtalk',?,'error','mapping_required') ON CONFLICT(source) DO UPDATE SET last_attempt_at=excluded.last_attempt_at,state='error',error_code='mapping_required'",(timestamp,))
                        connection.commit();continue
                    existing = connection.execute("SELECT checksum FROM operational_snapshots WHERE source='cloudtalk' AND observed_at=?",(timestamp,)).fetchone()
                    if existing:
                        if existing[0]!=checksum: raise AccessError(409,"Observación CloudTalk contradictoria")
                        continue
                    last = connection.execute("SELECT max(observed_at) FROM operational_snapshots WHERE source='cloudtalk'").fetchone()[0]
                    if last and timestamp<=last: raise AccessError(409,"Observación CloudTalk fuera de orden")
                    connection.execute("INSERT INTO operational_snapshots(source,observed_at,business_date,checksum,raw_json,summary_json) VALUES ('cloudtalk',?,?,?,?,?)",
                        (timestamp,observed_at.astimezone(ZoneInfo('America/Lima')).date().isoformat(),checksum,payload,summary))
                    connection.execute("INSERT INTO source_status(source,last_success_at,last_attempt_at,state,error_code) VALUES ('cloudtalk',?,?,?,?) ON CONFLICT(source) DO UPDATE SET last_success_at=excluded.last_success_at,last_attempt_at=excluded.last_attempt_at,state=excluded.state,error_code=excluded.error_code",
                        (timestamp,timestamp,"error" if unknown else "actualizado","mapping_required" if unknown else None))
                    connection.commit()
        return {"rows_by_unit":{unit:len(calls) for unit,calls in units.items()},"unmapped_identifiers":sorted(unknown)}

    def read(self,actor,unit,on_date,*,agents=False):
        if not allowed(actor,"export" if agents else "aggregate",unit): raise AccessError(403,"Acceso denegado")
        with self.databases.connect(unit) as connection:
            state = connection.execute("SELECT state FROM source_status WHERE source='cloudtalk'").fetchone()
            missing = {"available":False,"observed_at":None,"summary":None,"columns":[],"rows":[],"attribution_complete":False,"state":state[0] if state else "sin_datos"}
            # Stream matching snapshots; do not materialize a week of raw call payloads per poll.
            snapshots = connection.execute("SELECT observed_at,raw_json,summary_json FROM operational_snapshots WHERE source='cloudtalk' AND EXISTS(SELECT 1 FROM json_each(operational_snapshots.summary_json,'$.covered_dates') WHERE value=?) ORDER BY observed_at DESC",(on_date.isoformat(),))
            for observed,payload,metadata in snapshots:
                metadata = json.loads(metadata)
                calls = pd.DataFrame(json.loads(payload),columns=CALL_COLUMNS)
                calls = calls.loc[calls.fecha.eq(on_date.isoformat()) & calls.hora.ge("07:00:00")]
                if calls.empty and not metadata["attribution_complete"]: continue
                report = construir_resumen_agentes(calls)
                summary = {key:int(report[key].sum()) for key in METRIC_COLUMNS}
                if agents and not report.empty:
                    with self.databases.connect("config") as config:
                        names = {f"agent:{identifier}":name for identifier,name in config.execute("SELECT id,display_name FROM agents")}
                    report["agente"] = report.agente.map(lambda label:names.get(label,label))
                return {"available":True,"observed_at":observed,"state":missing["state"],"summary":summary,
                    "attribution_complete":metadata["attribution_complete"],"columns":list(report.columns) if agents else [],
                    "rows":json.loads(report.to_json(orient="split"))["data"] if agents else []}
        return missing

    def cleanup(self,unit,today,retention_days=7):
        from datetime import timedelta
        if unit not in {"autos","motos"} or not 1<=retention_days<=365: raise ValueError("Invalid retention")
        with self.databases.connect(unit) as connection:
            connection.execute("BEGIN IMMEDIATE")
            days = [r[0] for r in connection.execute("SELECT DISTINCT business_date FROM operational_snapshots WHERE source='cloudtalk' ORDER BY business_date DESC LIMIT 2")]
            if not days: return 0
            placeholders = ",".join("?" for _ in days)
            cursor = connection.execute(f"DELETE FROM operational_snapshots WHERE source='cloudtalk' AND business_date<? AND business_date NOT IN ({placeholders})",((today-timedelta(days=retention_days-1)).isoformat(),*days))
            connection.commit()
            return cursor.rowcount

    def version(self,actor,unit,on_date):
        if not allowed(actor,"aggregate",unit): raise AccessError(403,"Acceso denegado")
        with self.databases.connect(unit) as connection:
            state = connection.execute("SELECT state FROM source_status WHERE source='cloudtalk'").fetchone()
            row = connection.execute("SELECT id,observed_at FROM operational_snapshots s WHERE source='cloudtalk' AND EXISTS(SELECT 1 FROM json_each(s.summary_json,'$.covered_dates') WHERE value=?) AND (json_extract(s.summary_json,'$.attribution_complete')=1 OR EXISTS(SELECT 1 FROM json_each(s.raw_json) WHERE json_extract(value,'$.fecha')=? AND json_extract(value,'$.hora')>='07:00:00')) ORDER BY observed_at DESC LIMIT 1",(on_date.isoformat(),on_date.isoformat())).fetchone()
        return {"version":str(row[0]) if row else None,"observed_at":row[1] if row else None,"state":state[0] if state else "sin_datos"}
