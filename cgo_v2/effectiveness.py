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
from .reconciliation_cache import record_change,invalidate_date,sync_contexts
from .locking import instance_lock
from zoneinfo import ZoneInfo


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
    intervals = connection.execute("SELECT report_start,report_end,observed_at,input_version FROM effectiveness_reconciliations WHERE report_start<? AND report_end>? AND invalidated_at IS NULL",(end.isoformat(),start.isoformat())).fetchall()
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

    def refresh(self,*args,**kwargs):
        # Source reads happen before this call; freeze cooperating local mapping/config edits
        # from the final guard check through the atomic cache publication.
        with instance_lock(self.databases.root):return self._prepare_refresh(*args,**kwargs)

    def _prepare_refresh(self,unit,citas,presencias,start,end,*,context_complete,input_version,observed_at=None,change_observed_at=None,source_appointments=None,source_presences=None,source_ranges=None,source_refresh=True):
        if unit not in {"autos","motos"} or not context_complete or not date(2026,1,1)<=start<end:
            raise AccessError(422,"Contexto completo y período verificable requeridos")
        observed_at = observed_at or datetime.now(timezone.utc).isoformat()
        changed_at=change_observed_at or observed_at
        if any(datetime.fromisoformat(stamp).tzinfo is None for stamp in (observed_at,changed_at)):
            raise AccessError(422,'Las observaciones requieren zona horaria')
        guard = mapping_version(self.databases,unit)
        if verified_mapping(input_version) is None:
            input_version = json.dumps({"source_version":input_version,"mapping_version":guard},sort_keys=True)
        elif verified_mapping(input_version)!=guard:
            raise AccessError(409,"Mapeos cambiaron; reconstruir entradas desde las fuentes")
        citas,presencias=self._canonical(unit,citas,presencias)
        full_a,full_p=self._canonical(unit,source_appointments if source_appointments is not None else citas,source_presences if source_presences is not None else presencias)
        return self._refresh(unit,citas,presencias,start,end,input_version,observed_at,changed_at,full_a,full_p,source_ranges,source_refresh)

    def _canonical(self,unit,citas,presencias):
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
        return citas,presencias

    def _refresh(self,unit,citas,presencias,start,end,input_version,observed_at,changed_at,full_a,full_p,source_ranges,source_refresh):
        with self.databases.connect(unit) as connection:
            connection.execute("BEGIN IMMEDIATE")
            period=(start.isoformat(),end.isoformat())
            if source_refresh:sync_contexts(connection,encode(full_a),encode(full_p),period,changed_at,source_ranges or (period,(None,None)))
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
            report_count=int((scheduled.ge(start)&scheduled.lt(end)).sum())
            detail = detail.loc[scheduled.ge(date(2026,1,1))].copy()
            scope_ids = set(); review_count = 0
            creation_metadata={str(row['id_cita']):(row.get('creation_date'),bool(row.get('creation_time_known'))) for row in citas.to_dict('records')} if 'creation_date' in citas else {}
            for row in json.loads(encode(detail)):
                identifier = str(row["id_cita"]); scope_ids.add(identifier)
                label = str(row.get("persona_creditada") or "")
                credited_id = int(label.split(":",1)[1]) if label.startswith("agent:") else None
                review = bool(row.get("requiere_revision_manual")) or credited_id is None or identifier in precision_flags
                review_count += int(review and start.isoformat()<=str(row['fecha_cita'])[:10]<end.isoformat())
                row["credited_agent_id"] = credited_id
                row["requiere_revision_manual"] = review
                if 'creation_date' in citas:
                    row['creation_date'],row['creation_time_known']=creation_metadata[identifier]
                    row['creation_precision_review']=identifier in precision_flags
                payload = json.dumps(row,ensure_ascii=False,sort_keys=True)
                checksum = hashlib.sha256(payload.encode()).hexdigest()
                previous = connection.execute("SELECT row_hash,payload_json FROM effectiveness_current WHERE appointment_id=?",(identifier,)).fetchone()
                if previous and previous[0]!=checksum:
                    record_change(connection,identifier,previous[1],payload,changed_at)
                    invalidate_date(connection,json.loads(previous[1])['fecha_cita'][:10],period,changed_at)
                    invalidate_date(connection,str(row['fecha_cita'])[:10],period,changed_at)
                elif not previous and connection.execute('SELECT 1 FROM effectiveness_reconciliations WHERE report_start<=? AND report_end>?',(str(row['fecha_cita'])[:10],str(row['fecha_cita'])[:10])).fetchone():
                    record_change(connection,identifier,None,payload,changed_at)
                    invalidate_date(connection,str(row['fecha_cita'])[:10],period,changed_at)
                connection.execute("INSERT INTO effectiveness_current VALUES (?,?,?,?,?,?) ON CONFLICT(appointment_id) DO UPDATE SET scheduled_date=excluded.scheduled_date,credited_agent_id=excluded.credited_agent_id,review_required=excluded.review_required,row_hash=excluded.row_hash,payload_json=excluded.payload_json",
                    (identifier,str(row["fecha_cita"])[:10],credited_id,int(review),checksum,payload))
            deletion_start,deletion_end=source_ranges[0] if source_ranges else period
            authoritative_ids=set(full_a.id_cita.astype(str))
            existing = connection.execute("SELECT appointment_id,payload_json FROM effectiveness_current WHERE scheduled_date>=? AND scheduled_date<?",(deletion_start,deletion_end)).fetchall()
            for identifier,payload in existing:
                if identifier not in authoritative_ids:
                    record_change(connection,identifier,payload,None,changed_at)
                    invalidate_date(connection,json.loads(payload)['fecha_cita'][:10],period,changed_at)
                    connection.execute("DELETE FROM effectiveness_current WHERE appointment_id=?",(identifier,))
            # A moved/deleted source node can leave a claim outside this closed graph.
            # Preserve its evidence, but never retain a second current claim or report zero.
            claimed={str(row['presencia_id']) for row in json.loads(encode(detail)) if row.get('presencia_id') is not None}
            for identifier,payload in connection.execute('SELECT appointment_id,payload_json FROM effectiveness_current').fetchall():
                row=json.loads(payload)
                if identifier not in scope_ids and str(row.get('presencia_id')) in claimed:
                    row.update(es_efectiva=None,presencia_id=None,fecha_visita=None,nivel=None,diferencia_dias=None,requiere_revision_manual=True,pending_reconciliation=True)
                    updated=json.dumps(row,ensure_ascii=False,sort_keys=True)
                    record_change(connection,identifier,payload,updated,changed_at)
                    invalidate_date(connection,row['fecha_cita'][:10],period,changed_at)
                    connection.execute('UPDATE effectiveness_current SET review_required=1,row_hash=?,payload_json=? WHERE appointment_id=?',(hashlib.sha256(updated.encode()).hexdigest(),updated,identifier))
            connection.execute("INSERT INTO effectiveness_state VALUES (1,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET report_start=excluded.report_start,report_end=excluded.report_end,observed_at=excluded.observed_at,input_version=excluded.input_version,appointments_json=excluded.appointments_json,presences_json=excluded.presences_json",
                (start.isoformat(),end.isoformat(),observed_at,input_version,encode(citas),encode(presencias)))
            connection.execute('INSERT INTO effectiveness_contexts VALUES (?,?,?,?,?,?,1) ON CONFLICT(report_start,report_end) DO UPDATE SET observed_at=excluded.observed_at,input_version=excluded.input_version,appointments_json=excluded.appointments_json,presences_json=excluded.presences_json,valid=1',(*period,observed_at,input_version,encode(citas),encode(presencias)))
            connection.execute("INSERT INTO effectiveness_reconciliations(report_start,report_end,observed_at,input_version,invalidated_at) VALUES (?,?,?,?,NULL) ON CONFLICT(report_start,report_end) DO UPDATE SET observed_at=excluded.observed_at,input_version=excluded.input_version,invalidated_at=NULL",(*period,observed_at,input_version))
            connection.commit()
            return {"rows":report_count,"manual_review":review_count}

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

    def scorecard_version(self,actor,unit,year,agent_id=None):
        if actor.role=='viewer':
            if agent_id is not None and agent_id!=actor.agent_id:raise AccessError(403,'Acceso denegado')
            agent_id=actor.agent_id
        if not allowed(actor,'individual' if agent_id is not None else 'export',unit,subject_agent_id=agent_id):raise AccessError(403,'Acceso denegado')
        if not 2026<=year<=2100:raise AccessError(422,'Año inválido')
        first,last=f'{year}-01-01',f'{year+1}-01-01'
        with self.databases.connect(unit) as c:
            rows=c.execute('SELECT appointment_id,row_hash FROM effectiveness_current WHERE scheduled_date>=? AND scheduled_date<?'+(' AND credited_agent_id=?' if agent_id is not None else '')+' ORDER BY appointment_id',(first,last,*([agent_id] if agent_id is not None else []))).fetchall()
            periods=c.execute('SELECT report_start,report_end,observed_at,input_version,invalidated_at FROM effectiveness_reconciliations WHERE report_start<? AND report_end>? ORDER BY report_start,report_end',(last,first)).fetchall()
            alerts=c.execute('SELECT max(id),max(acknowledged_at) FROM effectiveness_changes').fetchone() if actor.role!='viewer' else None
        with self.databases.connect('config') as c:
            targets=c.execute('SELECT id,agent_id,month,amount FROM monthly_targets WHERE unit=? AND month>=? AND month<?'+(' AND agent_id=?' if agent_id is not None else '')+' ORDER BY id',(unit,first[:7],last[:7],*([agent_id] if agent_id is not None else []))).fetchall()
            reductions=c.execute('SELECT id,from_date,to_date,fraction,supersedes_id FROM target_reductions WHERE unit=? AND from_date<? AND to_date>=? ORDER BY id',(unit,last,first)).fetchall()
            assignments=c.execute('SELECT s.agent_id,s.effective_from,s.unit FROM agent_assignments s JOIN agent_authorized_units u ON u.agent_id=s.agent_id WHERE u.unit=? AND s.effective_from<?'+(' AND s.agent_id=?' if agent_id is not None else '')+' ORDER BY s.agent_id,s.effective_from',(unit,last,*([agent_id] if agent_id is not None else []))).fetchall()
        return {'version':hashlib.sha256(json.dumps([rows,periods,targets,reductions,assignments,alerts,mapping_version(self.databases,unit)],sort_keys=True).encode()).hexdigest()}

    def scorecards(self,actor,unit,year,month,agent_id=None,group='TODOS',services=None):
        from fractions import Fraction
        from efectividad_reportes import filtrar_detalle_scorecard,construir_scorecard_mensual,MESES,DIAS_SEMANA_CORTO,TODOS_TIPOS_SERVICIO
        from .targets import TargetService,exact
        self.scorecard_version(actor,unit,year,agent_id)
        if not 1<=month<=12 or group not in {'TODOS','PREVENTIVO','NO_PREVENTIVO'} or (services is not None and not set(services)<=set(TODOS_TIPOS_SERVICIO)):
            raise AccessError(422,'Filtros inválidos')
        if actor.role=='viewer':agent_id=actor.agent_id
        data=self.read(actor,unit,date(year,1,1),date(year+1,1,1),agent_id)
        required=['id_cita','fecha_cita','motivos','persona_creditada','es_efectiva','nivel']
        frame=pd.DataFrame(data['rows']) if data['rows'] else pd.DataFrame(columns=required)
        # Stale detail remains inspectable but never enters counts as false or zero.
        valid=frame.loc[frame.es_efectiva.notna()].copy()
        valid['es_efectiva']=valid.es_efectiva.astype(bool)
        selected=filtrar_detalle_scorecard(valid,filtro_servicio=group,tipos_servicio=services)
        monthly=construir_scorecard_mensual(valid,year,'V2',{},filtro_servicio=group,tipos_servicio=services)
        targets={};coverage={};guard=mapping_version(self.databases,unit)
        for number,label in MESES.items():
            first=date(year,number,1);last=date(year+int(number==12),number%12+1,1)
            with self.databases.connect(unit) as c:coverage[number]=coverage_state(c,first,last,mapping_guard=guard)
            if not coverage[number]['available']:monthly.loc[:,label]=None
            target=TargetService(self.databases).calculate(unit,agent_id,f'{year}-{number:02d}') if agent_id is not None else TargetService(self.databases).team(unit,f'{year}-{number:02d}')
            targets[number]=target;amount=target['adjusted_target']
            monthly.loc['Meta',label]=amount
            if coverage[number]['available'] and amount is not None and Fraction(*target['adjusted_target_exact'])>0:
                monthly.loc['% cumplimiento de meta',label]=round(float(exact(int(monthly.loc['cita efectiva',label]))/Fraction(*target['adjusted_target_exact'])*100),1)
        first=date(year,month,1);last=date(year+int(month==12),month%12+1,1)
        today=datetime.now(ZoneInfo('America/Lima')).date()
        daily=pd.DataFrame(index=['Meta','cita agendada','cita efectiva','% efectividad','% cumplimiento de meta'],dtype=object)
        day_targets={row['date']:row for row in targets.get(month,{}).get('days',[])}
        cumulative=[];running=0
        for offset in range((last-first).days):
            day=first+timedelta(days=offset);label=f'{day.day:02d}-{DIAS_SEMANA_CORTO[day.weekday()]}'
            daily[label]=None
            if day.weekday()==6:continue
            target=day_targets.get(day.isoformat(),{}).get('adjusted')
            daily.loc['Meta',label]=f'{float(Fraction(*day_targets[day.isoformat()]["adjusted_exact"])):.1f}' if target is not None else None
            if day>today or not coverage[month]['available']:continue
            subset=selected.loc[pd.to_datetime(selected.fecha_cita).dt.date.eq(day)]
            indicators=calcular_indicadores_periodo(subset)
            daily.loc['cita agendada',label]=indicators['cita_agendada'];daily.loc['cita efectiva',label]=indicators['cita_efectiva']
            daily.loc['% efectividad',label]=indicators['efectividad_pct']
            if target is not None and Fraction(*day_targets[day.isoformat()]['adjusted_exact'])>0:daily.loc['% cumplimiento de meta',label]=round(float(exact(indicators['cita_efectiva'])/Fraction(*day_targets[day.isoformat()]['adjusted_exact'])*100),1)
            running+=indicators['cita_efectiva'];cumulative.append({'date':day.isoformat(),'effective':running})
        detail=filtrar_detalle_scorecard(frame,filtro_servicio=group,tipos_servicio=services)
        with self.databases.connect('config') as c:names=dict(c.execute('SELECT id,display_name FROM agents'))
        records=json.loads(encode(detail))
        for row in records:
            for key in ('agente','persona_creditada'):
                value=str(row.get(key,''))
                if value.startswith('agent:'):row[key]=names.get(int(value.split(':')[1]),'Agente no disponible')
        def table(value):return {'columns':list(value.columns),'rows':[[str(index),*json.loads(pd.Series(row.tolist()).to_json(orient='values'))] for index,row in value.iterrows()]}
        return {'monthly':table(monthly),'daily':table(daily),'coverage':coverage,'detail':records,
            'observed_at':coverage[month]['observed_at'],
            'cumulative':cumulative,'services':list(TODOS_TIPOS_SERVICIO),'filtered_target_pending':False,
            'original_target':targets.get(month,{}).get('original_target'),'adjusted_target':targets.get(month,{}).get('adjusted_target'),
            'target_pending':targets.get(month,{}).get('adjusted_target') is None}

    def candidates(self,actor,unit,appointment_id):
        if not allowed(actor,'manual_correction',unit):raise AccessError(403,'Acceso denegado')
        with self.databases.connect(unit) as c:
            contexts=c.execute('SELECT appointments_json,presences_json,input_version FROM effectiveness_contexts WHERE valid=1 ORDER BY observed_at DESC').fetchall()
        guard=mapping_version(self.databases,unit)
        state=next((r for r in contexts if verified_mapping(r[2])==guard and any(str(a['id_cita'])==str(appointment_id) for a in json.loads(r[0]))),None)
        if not state:raise AccessError(409,'Falta contexto válido; conciliar las fuentes')
        citas,presences=decode(state[0]),decode(state[1])
        for column in ('fecha_cita','fecha_hora_cita_lima','fecha_creacion_lima'):citas[column]=pd.to_datetime(citas[column])
        presences['fecha_visita']=pd.to_datetime(presences.fecha_visita)
        candidates=construir_candidatos(citas,presences)
        selected=candidates.loc[candidates.id_cita.astype(str).eq(str(appointment_id))]
        with self.databases.connect('config') as c:names=dict(c.execute('SELECT id,display_name FROM agents'))
        records=json.loads(encode(selected))
        for row in records:
            value=str(row.get('agente',''))
            if value.startswith('agent:'):row['agente']=names.get(int(value.split(':')[1]),'Agente no disponible')
        return {'candidates':records,'appointment':json.loads(encode(citas.loc[citas.id_cita.astype(str).eq(str(appointment_id))]))[0]}

    def alerts(self,actor,unit):
        if not allowed(actor,'manual_correction',unit):raise AccessError(403,'Acceso denegado')
        with self.databases.connect(unit) as connection:
            changes=connection.execute('SELECT id,appointment_id,before_json,after_json,observed_at FROM effectiveness_changes WHERE post_maturation=1 AND acknowledged_at IS NULL ORDER BY id DESC LIMIT 500').fetchall()
            stale=connection.execute('SELECT report_start,report_end,invalidated_at FROM effectiveness_reconciliations WHERE invalidated_at IS NOT NULL ORDER BY report_start').fetchall()
        return {'changes':[dict(id=r[0],appointment_id=r[1],before=json.loads(r[2]) if r[2] else None,after=json.loads(r[3]) if r[3] else None,observed_at=r[4]) for r in changes],
            'stale_periods':[dict(start=r[0],end=r[1],invalidated_at=r[2]) for r in stale]}

    def acknowledge(self,actor,unit,identifier,reason):
        if not allowed(actor,'manual_correction',unit):raise AccessError(403,'Acceso denegado')
        if not reason.strip():raise AccessError(422,'Motivo requerido')
        now=datetime.now(timezone.utc)
        with self.databases.connect(unit) as connection:
            cursor=connection.execute('UPDATE effectiveness_changes SET acknowledged_by=?,acknowledged_at=? WHERE id=? AND post_maturation=1 AND acknowledged_at IS NULL',(actor.user_id,now.isoformat(),identifier))
            if cursor.rowcount!=1:raise AccessError(409,'Alerta inexistente o ya revisada')
            connection.execute('INSERT INTO business_events(actor_user_id,action,subject,detail_json,occurred_at,confidential) VALUES (?,?,?,?,?,0)',(actor.user_id,'historical_alert_ack',str(identifier),json.dumps({'reason':reason.strip()}),int(now.timestamp())))
            connection.commit()

    def override(self,actor,unit,presence_id,appointment_id,reason):
        if not allowed(actor,"manual_correction",unit) or not reason.strip():
            raise AccessError(403,"Acceso denegado o motivo requerido")
        with self.databases.connect(unit) as connection:
            connection.execute("BEGIN IMMEDIATE")
            states = connection.execute("SELECT report_start,report_end,input_version,appointments_json,presences_json,observed_at FROM effectiveness_contexts WHERE valid=1 ORDER BY observed_at DESC").fetchall()
            state=next((row for row in states if any(str(a['id_cita'])==str(appointment_id) for a in json.loads(row[3])) and any(str(p['presencia_id'])==str(presence_id) for p in json.loads(row[4]))),None)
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
        return self.refresh(unit,candidates_citas,candidates_presences,date.fromisoformat(state[0]),date.fromisoformat(state[1]),context_complete=True,input_version=state[2],observed_at=state[5],change_observed_at=now,source_refresh=False)
