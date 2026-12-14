"""Host-only bridge from verified cached effectiveness to the commission ledger."""
from datetime import date, timedelta
from fractions import Fraction
import hashlib
import json
import pandas as pd

from efectividad_reportes import filtrar_detalle_scorecard
from .auth import AccessError
from .commissions import CommissionService
from .effectiveness import coverage_state,mapping_version
from .locking import instance_lock
from .masters import MasterService
from .targets import TargetService, month_start


def reconcile_month(databases,unit,agent_id,month,*,clock=None):
    if unit not in {"autos","motos"} or month_start(month)<date(2026,11,1):
        raise AccessError(422,"Período de comisión inválido")
    first = month_start(month)
    end = date(first.year+int(first.month==12),first.month%12+1,1)
    service = CommissionService(databases,**({"clock":clock} if clock else {}))
    # Freeze all cooperating local configuration/source changes through calculation+record.
    with instance_lock(databases.root):
        guard=service._input_guard(unit,agent_id,month)
        with databases.connect(unit) as connection:
            cached=connection.execute('SELECT id,input_guard,amount_cents,calculation_state,calculation_json,policy_version FROM commission_calculations WHERE agent_id=? AND month=? ORDER BY id DESC LIMIT 1',(agent_id,month)).fetchone()
        if cached and cached[1]==guard:
            return {**json.loads(cached[4]),'state':cached[3],'amount_cents':cached[2],
                'policy_version':cached[5],'calculation_id':cached[0],'unchanged':True}
        with databases.connect("config") as config:
            if not config.execute("SELECT 1 FROM agents a JOIN agent_authorized_units u ON u.agent_id=a.id WHERE a.id=? AND u.unit=?",(agent_id,unit)).fetchone():
                raise AccessError(422,"Agente no disponible en la unidad")
            policy = config.execute("SELECT id,eligible_services_json FROM commission_policies WHERE unit=? AND month=? ORDER BY id DESC LIMIT 1",(unit,month)).fetchone()
        target = TargetService(databases).calculate(unit,agent_id,month)
        with databases.connect(unit) as connection:
            coverage = coverage_state(connection,first,end,mapping_guard=mapping_version(databases,unit))
            rows = connection.execute("SELECT payload_json FROM effectiveness_current WHERE scheduled_date>=? AND scheduled_date<? ORDER BY appointment_id",(first.isoformat(),end.isoformat())).fetchall()
        detail = pd.DataFrame([json.loads(row[0]) for row in rows],columns=["id_cita","fecha_cita","motivos","persona_creditada","es_efectiva","requiere_revision_manual"])
        conflicts = int(detail.requiere_revision_manual.fillna(True).astype(bool).sum())
        masters = MasterService(databases,service.clock)
        assignments = { (first+timedelta(days=offset)).isoformat(): masters.primary_unit(agent_id,(first+timedelta(days=offset)).isoformat()) for offset in range((end-first).days) }
        result = None
        if not coverage["available"]:
            calculation = {"state":"pending_reconciliation","amount_cents":None}
        elif None in assignments.values():
            calculation = {"state":"pending_assignment","amount_cents":None}
        elif unit not in assignments.values():
            calculation = {"state":"outside_primary_unit","amount_cents":None}
        elif not policy or target["target_version"] is None:
            calculation = {"state":"pending_configuration","amount_cents":None}
        else:
            selected = filtrar_detalle_scorecard(detail,filtro_servicio="TODOS",persona=f"agent:{agent_id}",tipos_servicio=json.loads(policy[1]))
            eligible = selected.loc[selected.fecha_cita.map(lambda value:assignments.get(str(value)[:10])==unit)]
            result = int(eligible.loc[eligible.es_efectiva.astype(bool),"id_cita"].nunique())
            calculation = service.calculate(unit,month,result,Fraction(*target["adjusted_target_exact"]))
        calculation.update(result=result,adjusted_target=target.get("adjusted_target"),adjusted_target_exact=target.get("adjusted_target_exact"))
        version = hashlib.sha256(json.dumps([guard,coverage,calculation,result],sort_keys=True).encode()).hexdigest()
        with databases.connect(unit) as connection:
            previous = connection.execute("SELECT id,input_version FROM commission_calculations WHERE agent_id=? AND month=? ORDER BY id DESC LIMIT 1",(agent_id,month)).fetchone()
        if previous and previous[1]==version:
            return {**calculation,"calculation_id":previous[0],"result":result,"unchanged":True}
        identifier = service.record(unit,agent_id,month,calculation,target_version=target["target_version"],
            reconciled_at=coverage["observed_at"],unresolved_conflicts=conflicts,coverage_verified=coverage["available"],input_version=version)
        return {**calculation,"calculation_id":identifier,"result":result,"unchanged":False}
