"""Unit-isolated historical effectiveness using the unchanged global V1 matching engine."""
from datetime import datetime,date,timezone,timedelta
import hashlib
import json
import sqlite3

import pandas as pd

from matching_efectividad import calcular_matching_efectividad,construir_candidatos
from efectividad_reportes import construir_detalle_efectividad,calcular_indicadores_periodo

from .auth import AccessError
from .permissions import allowed
from .matching_precision import ordering_inputs,precision_review


def encode(frame):
    return frame.to_json(orient="records",date_format="iso",force_ascii=False)


def decode(value):
    return pd.DataFrame.from_records(json.loads(value))


def mapping_version(databases,unit):
    with databases.connect("config") as config:
        rows = config.execute("SELECT m.id,m.source,m.external_id,m.agent_id,m.workshop_id,m.effective_from,m.effective_to FROM source_mappings m LEFT JOIN workshops w ON w.id=m.workshop_id WHERE m.source IN ('clearmechanic','databricks','tidb') AND (w.unit=? OR m.agent_id IN (SELECT agent_id FROM agent_authorized_units WHERE unit=?)) ORDER BY m.id",(unit,unit)).fetchall()
        agents = config.execute("SELECT a.id,a.active FROM agents a JOIN agent_authorized_units u ON u.agent_id=a.id WHERE u.unit=? ORDER BY a.id",(unit,)).fetchall()
    return hashlib.sha256(json.dumps([rows,agents],sort_keys=True).encode()).hexdigest()


def verified_mapping(version):
    try:
        value = json.loads(version)
        return value.get("mapping_version") if isinstance(value,dict) else None
    except (ValueError,TypeError): return None


def coverage_state(connection,start,end,*,mapping_guard=None):
    """A successful refresh in another month cannot turn missing history into zero."""
    intervals = connection.execute("SELECT report_start,report_end,observed_at,input_version FROM effectiveness_reconciliations WHERE report_start<? AND report_end>?",(end.isoformat(),start.isoformat())).fetchall()
    successes = []
    for offset in range((end-start).days):
        day = (start+timedelta(days=offset)).isoformat()
        observed = [stamp for first,last,stamp,version in intervals if first<=day<last and (mapping_guard is None or verified_mapping(version)==mapping_guard)]
        if not observed:
            return {"available":False,"observed_at":None}
        successes.append(max(observed))
    return {"available":bool(successes),"observed_at":min(successes) if successes else None}


class EffectivenessService:
    def __init__(self,databases): self.databases = databases

    def refresh(self,unit,citas,presencias,start,end,*,context_complete,input_version,observed_at=None,change_observed_at=None):
        if unit not in {"autos","motos"} or not context_complete or not date(2026,1,1)<=start<end:
            raise AccessError(422,"Contexto completo y período verificable requeridos")
        observed_at = observed_at or datetime.now(timezone.utc).isoformat()
        changed_at=change_observed_at or observed_at
        guard = mapping_version(self.databases,unit)
        if verified_mapping(input_version) is None:
            input_version = json.dumps({"source_version":input_version,"mapping_version":guard},sort_keys=True)
        elif verified_mapping(input_version)!=guard:
            raise AccessError(409,"Mapeos cambiaron; reconstruir entradas desde las fuentes")
        cita_fields = ["id_cita","appointment_number","placa_normalizada","fecha_cita","fecha_hora_cita_lima","fecha_creacion_lima","agente","agent_id","motivos","canal_agenda","status"]
        presence_fields = ["presencia_id","placa_normalizada","fecha_visita","fuente","tiene_cotizacion","tiene_orden","numeros_cotizacion","numeros_orden"]
        if set(cita_fields)-set(citas.columns) or set(presence_fields)-set(presencias.columns):
            raise AccessError(422,"Contrato de efectividad incompleto")
        citas,presencias = citas[cita_fields+[key for key in ('creation_date','creation_time_known') if key in citas]].copy(),presencias[presence_fields].copy()
        with self.databases.connect("config") as config:
            authorized = {r[0] for r in config.execute("SELECT a.id FROM agents a JOIN agent_authorized_units u ON u.agent_id=a.id WHERE a.active=1 AND u.unit=?",(unit,))}
        citas["agent_id"] = [int(value) if pd.notna(value) and int(value) in authorized else None for value in citas.agent_id]
        if citas.id_cita.duplicated().any() or presencias.presencia_id.duplicated().any():
            raise AccessError(422,"Identificadores de fuente duplicados")
        citas["agente"] = [f"agent:{int(value)}" if pd.notna(value) else str(original) if str(original).startswith("unmapped:") else f"unmapped:{original}" for value,original in zip(citas.agent_id,citas.agente)]
        for column in ("fecha_cita","fecha_hora_cita_lima","fecha_creacion_lima"):
            citas[column] = pd.to_datetime(citas[column],errors="coerce")
        presencias["fecha_visita"] = pd.to_datetime(presencias.fecha_visita,errors="coerce")
        if citas.fecha_cita.isna().any() or presencias.fecha_visita.isna().any():
            raise AccessError(422,"Fechas de medición inválidas")
        with self.databases.connect(unit) as connection:
            connection.execute("BEGIN IMMEDIATE")
            overrides = connection.execute("SELECT presence_id,appointment_id FROM matching_overrides").fetchall()
            matching_citas=ordering_inputs(citas)
            candidates = construir_candidatos(matching_citas,presencias)
            forced = []
            context_appointments = set(citas.id_cita.astype(str))
            context_presences = set(presencias.presencia_id.astype(str))
            for presence,appointment in overrides:
                if presence not in context_presences and appointment not in context_appointments:
                    continue
                selected = candidates.loc[candidates.presencia_id.astype(str).eq(presence) & candidates.id_cita.astype(str).eq(appointment)]
                if len(selected)!=1:
                    # Preserve the correction; incompatible new source context requires review.
                    raise AccessError(409,"Corrección manual no compatible con el contexto actualizado")
                forced.append(selected.iloc[0].to_dict())
            locked_appointments = {str(r["id_cita"]) for r in forced}
            locked_presences = {str(r["presencia_id"]) for r in forced}
            matches = calcular_matching_efectividad(matching_citas.loc[~matching_citas.id_cita.astype(str).isin(locked_appointments)],presencias.loc[~presencias.presencia_id.astype(str).isin(locked_presences)])
            if forced:
                manual = pd.DataFrame([dict(id_cita=r["id_cita"],appointment_number=r["appointment_number"],placa_normalizada=r["placa_normalizada"],
                    agente_original=r["agente"],persona_creditada=r["agente"],fecha_cita=r["fecha_cita"],presencia_id=r["presencia_id"],fecha_visita=r["fecha_visita"],
                    diferencia_dias=r["diferencia_dias"],nivel_efectividad=r["nivel"],estado_efectividad=f"EFECTIVA_NIVEL_{r['nivel']}",fuente=r["fuente"],criterio_matching="MANUAL",requiere_revision_manual=False) for r in forced])
                matches = pd.concat([matches,manual],ignore_index=True)
            if not matches.empty and (matches.id_cita.duplicated().any() or matches.presencia_id.duplicated().any()):
                raise AccessError(409,"Matching no es uno a uno")
            precision_flags=precision_review(matches,candidates,citas)
            detail = construir_detalle_efectividad(citas,matches,presencias) if not citas.empty else pd.DataFrame(columns=["id_cita","fecha_cita"])
            scheduled = pd.to_datetime(detail.fecha_cita,errors="coerce").dt.date
            detail = detail.loc[scheduled.ge(start)&scheduled.lt(end)].copy()
            scope_ids = set(); review_count = 0
            creation_metadata={str(row['id_cita']):(row.get('creation_date'),bool(row.get('creation_time_known'))) for row in citas.to_dict('records')} if 'creation_date' in citas else {}
            for row in json.loads(encode(detail)):
                identifier = str(row["id_cita"]); scope_ids.add(identifier)
                label = str(row.get("persona_creditada") or "")
                credited_id = int(label.split(":",1)[1]) if label.startswith("agent:") else None
                review = bool(row.get("requiere_revision_manual")) or credited_id is None or identifier in precision_flags
                review_count += int(review)
                row["credited_agent_id"] = credited_id
                row["requiere_revision_manual"] = review
                if 'creation_date' in citas:
                    row['creation_date'],row['creation_time_known']=creation_metadata[identifier]
                    row['creation_precision_review']=identifier in precision_flags
                payload = json.dumps(row,ensure_ascii=False,sort_keys=True)
                checksum = hashlib.sha256(payload.encode()).hexdigest()
                previous = connection.execute("SELECT row_hash,payload_json FROM effectiveness_current WHERE appointment_id=?",(identifier,)).fetchone()
                if previous and previous[0]!=checksum:
                    connection.execute("INSERT INTO effectiveness_changes(appointment_id,before_json,after_json,observed_at) VALUES (?,?,?,?)",(identifier,previous[1],payload,changed_at))
                connection.execute("INSERT INTO effectiveness_current VALUES (?,?,?,?,?,?) ON CONFLICT(appointment_id) DO UPDATE SET scheduled_date=excluded.scheduled_date,credited_agent_id=excluded.credited_agent_id,review_required=excluded.review_required,row_hash=excluded.row_hash,payload_json=excluded.payload_json",
                    (identifier,str(row["fecha_cita"])[:10],credited_id,int(review),checksum,payload))
            existing = connection.execute("SELECT appointment_id,payload_json FROM effectiveness_current WHERE scheduled_date>=? AND scheduled_date<?",(start.isoformat(),end.isoformat())).fetchall()
            for identifier,payload in existing:
                if identifier not in scope_ids:
                    connection.execute("INSERT INTO effectiveness_changes(appointment_id,before_json,after_json,observed_at) VALUES (?,?,NULL,?)",(identifier,payload,changed_at))
                    connection.execute("DELETE FROM effectiveness_current WHERE appointment_id=?",(identifier,))
            connection.execute("INSERT INTO effectiveness_state VALUES (1,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET report_start=excluded.report_start,report_end=excluded.report_end,observed_at=excluded.observed_at,input_version=excluded.input_version,appointments_json=excluded.appointments_json,presences_json=excluded.presences_json",
                (start.isoformat(),end.isoformat(),observed_at,input_version,encode(citas),encode(presencias)))
            connection.execute("INSERT INTO effectiveness_reconciliations VALUES (?,?,?,?) ON CONFLICT(report_start,report_end) DO UPDATE SET observed_at=excluded.observed_at,input_version=excluded.input_version",(start.isoformat(),end.isoformat(),observed_at,input_version))
            connection.commit()
            return {"rows":len(detail),"manual_review":review_count}

    def read(self,actor,unit,start,end,agent_id=None):
        action = "individual" if agent_id is not None else "export"
        if not allowed(actor,action,unit,subject_agent_id=agent_id):
            raise AccessError(403,"Acceso denegado")
        with self.databases.connect(unit) as connection:
            query = "SELECT payload_json FROM effectiveness_current WHERE scheduled_date>=? AND scheduled_date<?"
            parameters = [start.isoformat(),end.isoformat()]
            if agent_id is not None:
                query += " AND credited_agent_id=?"; parameters.append(agent_id)
            rows = connection.execute(query+" ORDER BY scheduled_date,appointment_id",parameters).fetchall()
            coverage = coverage_state(connection,start,end,mapping_guard=mapping_version(self.databases,unit))
        return {**coverage,"rows":[json.loads(row[0]) for row in rows]}

    def summary(self,actor,unit,start,end):
        if not allowed(actor,"aggregate",unit):
            raise AccessError(403,"Acceso denegado")
        with self.databases.connect(unit) as connection:
            state = connection.execute("SELECT observed_at,report_start,report_end FROM effectiveness_state").fetchone()
            rows = connection.execute("SELECT payload_json FROM effectiveness_current WHERE scheduled_date>=? AND scheduled_date<?",(start.isoformat(),end.isoformat())).fetchall()
            coverage = coverage_state(connection,start,end,mapping_guard=mapping_version(self.databases,unit))
        if not state or not coverage["available"]:
            return {"available":False,"summary":None,"observed_at":None}
        frame = pd.DataFrame([json.loads(r[0]) for r in rows],columns=["id_cita","es_efectiva","nivel"])
        return {**coverage,"summary":calcular_indicadores_periodo(frame),
            "within_latest_reconciliation":state[1]<=start.isoformat() and end.isoformat()<=state[2]}

    def override(self,actor,unit,presence_id,appointment_id,reason):
        if not allowed(actor,"manual_correction",unit) or not reason.strip():
            raise AccessError(403,"Acceso denegado o motivo requerido")
        with self.databases.connect(unit) as connection:
            connection.execute("BEGIN IMMEDIATE")
            state = connection.execute("SELECT report_start,report_end,input_version,appointments_json,presences_json,observed_at FROM effectiveness_state").fetchone()
            if not state:
                raise AccessError(409,"Falta contexto verificado para revisión")
            if verified_mapping(state[2])!=mapping_version(self.databases,unit):
                raise AccessError(409,"Mapeos cambiaron; conciliar fuentes antes de corregir")
            now = datetime.now(timezone.utc).isoformat()
            try:
                connection.execute("INSERT INTO matching_overrides VALUES (?,?,?,?,?) ON CONFLICT(presence_id) DO UPDATE SET appointment_id=excluded.appointment_id,reason=excluded.reason,actor_user_id=excluded.actor_user_id,updated_at=excluded.updated_at",
                    (str(presence_id),str(appointment_id),reason.strip(),actor.user_id,now))
                # Validate before committing; failed later refresh preserves last valid results
                # and retains the correction for subsequent reconciliation/review.
                candidates_citas, candidates_presences = decode(state[3]),decode(state[4])
                for column in ("fecha_cita","fecha_hora_cita_lima","fecha_creacion_lima"):
                    candidates_citas[column] = pd.to_datetime(candidates_citas[column],errors="coerce")
                candidates_presences["fecha_visita"] = pd.to_datetime(candidates_presences.fecha_visita,errors="coerce")
                candidates = construir_candidatos(candidates_citas,candidates_presences)
                if len(candidates.loc[candidates.presencia_id.astype(str).eq(str(presence_id)) & candidates.id_cita.astype(str).eq(str(appointment_id))])!=1:
                    raise AccessError(422,"Candidata manual no elegible")
            except sqlite3.IntegrityError:
                connection.rollback()
                raise AccessError(409,"La cita ya tiene una corrección manual vinculada") from None
            except Exception:
                connection.rollback(); raise
            connection.execute("INSERT INTO business_events(actor_user_id,action,subject,detail_json,occurred_at,confidential) VALUES (?,?,?,?,?,0)",
                (actor.user_id,"matching_override",str(presence_id),json.dumps({"appointment_id":str(appointment_id),"reason":reason.strip()}),int(datetime.now(timezone.utc).timestamp())))
            connection.commit()
        return self.refresh(unit,candidates_citas,candidates_presences,date.fromisoformat(state[0]),date.fromisoformat(state[1]),context_complete=True,input_version=state[2],observed_at=state[5],change_observed_at=now)
