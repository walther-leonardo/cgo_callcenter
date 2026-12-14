"""M4 versioned policies and immutable local commission closing/adjustment ledger."""
from datetime import date, datetime
from fractions import Fraction
import json
import hashlib
import math
import time
from zoneinfo import ZoneInfo

from .auth import AccessError, audit
from .formulas import evaluate, money_cents, parse,LEGACY_EXPRESSION
from .permissions import allowed
from .targets import month_start, exact, decimal_text,storage_text


class CommissionService:
    def __init__(self,databases,clock=time.time):
        self.databases,self.clock = databases,clock

    def require(self,actor,action,unit,agent_id=None):
        if not allowed(actor,action,unit,subject_agent_id=agent_id):
            raise AccessError(403,"Acceso denegado")

    def _input_guard(self,unit,agent_id,month):
        """Bind a calculation to current source results and local configuration.

        Changing approved reductions or attribution after reconciliation must block a
        stale closing, even when monthly target/policy IDs themselves did not change.
        """
        first = month_start(month)
        end = date(first.year+int(first.month==12),first.month%12+1,1).isoformat()
        with self.databases.connect("config") as config:
            inputs = [config.execute("SELECT id,amount FROM monthly_targets WHERE unit=? AND agent_id=? AND month=? ORDER BY id",(unit,agent_id,month)).fetchall(),
                config.execute("SELECT id,expression,base_incentive,money_rounding,eligible_services_json FROM commission_policies WHERE unit=? AND month=? ORDER BY id",(unit,month)).fetchall(),
                config.execute("SELECT id,from_date,to_date,fraction,supersedes_id FROM target_reductions WHERE unit=? AND (agent_id=? OR agent_id IS NULL) AND from_date<? AND to_date>=? ORDER BY id",(unit,agent_id,end,first.isoformat())).fetchall(),
                config.execute("SELECT effective_from,unit FROM agent_assignments WHERE agent_id=? ORDER BY effective_from",(agent_id,)).fetchall()]
        with self.databases.connect(unit) as connection:
            inputs.append(connection.execute("SELECT appointment_id,row_hash FROM effectiveness_current WHERE scheduled_date>=? AND scheduled_date<? ORDER BY appointment_id",(first.isoformat(),end)).fetchall())
            inputs.append(connection.execute("SELECT presence_id,appointment_id,updated_at FROM matching_overrides ORDER BY presence_id").fetchall())
            inputs.append(connection.execute('SELECT report_start,report_end,observed_at,input_version,invalidated_at FROM effectiveness_reconciliations WHERE report_start<? AND report_end>? ORDER BY report_start,report_end',(end,first.isoformat())).fetchall())
        from .effectiveness import mapping_version
        inputs.append(mapping_version(self.databases,unit))
        return hashlib.sha256(json.dumps(inputs,sort_keys=True).encode()).hexdigest()

    def policy(self,actor,unit,month,expression,base_incentive,rounding,eligible_services,reason):
        self.require(actor,"commission_policy",unit)
        if month_start(month)<date(2026,11,1) or exact(base_incentive)<0 or rounding != "half_even" or not reason.strip():
            raise AccessError(422,"Política incompleta o período inválido")
        if not isinstance(eligible_services,list) or not eligible_services or any(not isinstance(s,str) or not s.strip() for s in eligible_services):
            raise AccessError(422,"Servicios elegibles requeridos")
        from efectividad_reportes import TODOS_TIPOS_SERVICIO
        if len(eligible_services)>20 or not set(eligible_services)<=set(TODOS_TIPOS_SERVICIO):
            raise AccessError(422,"Tipo de servicio no reconocido por las reglas vigentes")
        parse(expression)
        # Required syntax/simulation/boundary checks before any policy becomes active.
        for achievement in ("0","0.49","0.5","0.6","0.7","0.8","0.9","0.95","1","1.01","1.5","2"):
            result = evaluate(expression,dict(result=exact(achievement)*100,target="100",achievement=achievement,base_incentive=base_incentive))
            if result<0:
                raise AccessError(422,"La simulación devuelve una comisión negativa")
            money_cents(result,rounding)
        with self.databases.connect("config") as connection:
            cursor = connection.execute("INSERT INTO commission_policies(unit,month,expression,base_incentive,money_rounding,eligible_services_json,reason,actor_user_id,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (unit,month,expression,storage_text(exact(base_incentive)),rounding,json.dumps(eligible_services),reason.strip(),actor.user_id,int(self.clock())))
            version = cursor.lastrowid
            audit(connection,int(self.clock()),actor.user_id,"commission_policy_version",f"{unit}:{month}",after={"version":version,"reason":reason.strip()})
            connection.commit()
        return version

    def calculate(self,unit,month,result,target):
        if month_start(month)<date(2026,11,1):
            return {"state":"outside_commission_history","amount_cents":None}
        if target is None:
            return {"state":"pending_configuration","amount_cents":None}
        target = exact(target)
        if target<=0:
            return {"state":"pending_superadmin_review","amount_cents":None,"achievement":None}
        with self.databases.connect("config") as connection:
            policy = connection.execute("SELECT id,expression,base_incentive,money_rounding FROM commission_policies WHERE unit=? AND month=? ORDER BY id DESC LIMIT 1",(unit,month)).fetchone()
        if not policy:
            return {"state":"pending_configuration","amount_cents":None}
        result = exact(result)
        if result<0:
            raise AccessError(422,"Resultado inválido")
        amount = evaluate(policy[1],dict(result=result,target=target,achievement=result/target,base_incentive=policy[2]))
        if amount<0:
            raise AccessError(422,"Comisión negativa")
        details = {"result":decimal_text(result),"adjusted_target":decimal_text(target),"adjusted_target_exact":[target.numerator,target.denominator],
            "achievement_pct":decimal_text(result/target*100),"base_incentive":decimal_text(exact(policy[2])),"expression":policy[1],"factor_incentive_pct":None,"next_threshold_pct":None,"missing_next_threshold":None}
        if policy[1]==LEGACY_EXPRESSION:
            base = exact(policy[2])
            details["factor_incentive_pct"] = decimal_text(amount/base*100) if base else None
            following = next((threshold for threshold in (Fraction(1,2),Fraction(3,5),Fraction(7,10),Fraction(4,5),Fraction(9,10),Fraction(19,20),Fraction(1),Fraction(3,2)) if result/target<threshold),None)
            details["next_threshold_pct"] = decimal_text(following*100) if following is not None else None
            details["missing_next_threshold"] = max(0,math.ceil(target*following-result)) if following is not None else 0
        return {"state":"provisional","amount_cents":money_cents(amount,policy[3]),"policy_version":policy[0],**details}

    def record(self,unit,agent_id,month,calculation,*,target_version,reconciled_at,unresolved_conflicts,coverage_verified,input_version):
        """Worker-only verified inputs; never expose arbitrary calculation writes on HTTP."""
        if unit not in {"autos","motos"} or month_start(month)<date(2026,11,1):
            raise AccessError(422,"Período inválido")
        with self.databases.connect("config") as config:
            if not config.execute("SELECT 1 FROM agents WHERE id=?",(agent_id,)).fetchone():
                raise AccessError(422,"Agente inválido")
            if calculation.get("amount_cents") is not None:
                policy = config.execute("SELECT 1 FROM commission_policies WHERE id=? AND unit=? AND month=?",(calculation.get("policy_version"),unit,month)).fetchone()
                target = config.execute("SELECT 1 FROM monthly_targets WHERE id=? AND unit=? AND agent_id=? AND month=?",(target_version,unit,agent_id,month)).fetchone()
                if not policy or not target:
                    raise AccessError(422,"Referencias de configuración inválidas")
        amount = calculation.get("amount_cents")
        if amount is not None and (type(amount) is not int or amount<0):
            raise AccessError(422,"Importe inválido")
        state = calculation.get("state","provisional" if amount is not None else "pending_configuration")
        if state not in {"provisional","pending_configuration","pending_superadmin_review","pending_reconciliation","outside_primary_unit","pending_assignment"}:
            raise AccessError(422,"Estado de cálculo inválido")
        guard = self._input_guard(unit,agent_id,month)
        with self.databases.connect(unit) as connection:
            connection.execute("BEGIN IMMEDIATE")
            fields = {key:calculation.get(key) for key in ("result","adjusted_target","adjusted_target_exact","achievement_pct","base_incentive","expression","factor_incentive_pct","next_threshold_pct","missing_next_threshold")}
            cursor = connection.execute("INSERT INTO commission_calculations(agent_id,month,amount_cents,policy_version,target_version,reconciled_at,unresolved_conflicts,coverage_verified,input_version,created_at,calculation_state,input_guard,calculation_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (agent_id,month,amount,calculation.get("policy_version"),target_version,reconciled_at,unresolved_conflicts,int(coverage_verified),input_version,int(self.clock()),state,guard,json.dumps(fields)))
            calculation_id = cursor.lastrowid
            closing = connection.execute("SELECT id,approved_cents FROM commission_closings WHERE agent_id=? AND month=?",(agent_id,month)).fetchone()
            if closing and amount is not None:
                self._adjust(connection,closing,calculation_id,amount)
            connection.commit()
            return calculation_id

    def read(self,actor,unit,agent_id,month):
        self.require(actor,"individual",unit,agent_id)
        month_start(month)
        with self.databases.connect(unit) as connection:
            calculation = connection.execute("SELECT amount_cents,calculation_state,calculation_json,unresolved_conflicts,input_guard FROM commission_calculations WHERE agent_id=? AND month=? ORDER BY id DESC LIMIT 1",(agent_id,month)).fetchone()
            closing = connection.execute("SELECT id,approved_cents FROM commission_closings WHERE agent_id=? AND month=?",(agent_id,month)).fetchone()
            approved,pending = 0,False
            if closing:
                approved = connection.execute("SELECT COALESCE(SUM(difference_cents),0) FROM commission_adjustments WHERE closing_id=? AND status='approved'",(closing[0],)).fetchone()[0]
                pending = connection.execute("SELECT 1 FROM commission_adjustments WHERE closing_id=? AND status='pending'",(closing[0],)).fetchone() is not None
        fresh=bool(calculation and calculation[4]==self._input_guard(unit,agent_id,month))
        if calculation and not fresh:
            calculation=(None,'pending_reconciliation',json.dumps({'state':'pending_reconciliation','amount_cents':None}),calculation[3],calculation[4])
        return {"state":"pending_adjustment" if pending else "closed" if closing else calculation[1] if calculation else "pending_configuration",
            "calculation_fresh":fresh,
            "provisional_cents":calculation[0] if calculation else None,
            "calculation_state":calculation[1] if calculation else "pending_configuration",
            "calculation":json.loads(calculation[2]) if calculation else {},
            "unresolved_conflicts":calculation[3] if calculation else None,
            "original_approved_cents":closing[1] if closing else None,
            "approved_total_cents":closing[1]+approved if closing else None}

    def adjustments(self,actor,unit):
        self.require(actor,"commission_adjustments",unit)
        with self.databases.connect(unit) as connection:
            cursor = connection.execute("SELECT id,closing_id,difference_cents,recalculated_cents,status,reason,decision_user_id,decided_at FROM commission_adjustments ORDER BY id DESC LIMIT 1000")
            columns = [d[0] for d in cursor.description]
            return [dict(zip(columns,row)) for row in cursor.fetchall()]

    def _adjust(self,connection,closing,calculation_id,amount):
        closing_id,original = closing
        approved = connection.execute("SELECT COALESCE(SUM(difference_cents),0) FROM commission_adjustments WHERE closing_id=? AND status='approved'",(closing_id,)).fetchone()[0]
        balance = original+approved
        difference = amount-balance
        latest = connection.execute("SELECT recalculated_cents,balance_cents,status FROM commission_adjustments WHERE closing_id=? ORDER BY id DESC LIMIT 1",(closing_id,)).fetchone()
        previous = connection.execute("SELECT amount_cents FROM commission_calculations WHERE id<? AND agent_id=(SELECT agent_id FROM commission_closings WHERE id=?) AND month=(SELECT month FROM commission_closings WHERE id=?) ORDER BY id DESC LIMIT 1",(calculation_id,closing_id,closing_id)).fetchone()
        if latest and latest[:2]==(amount,balance) and latest[2] in {"pending","rejected"} and previous and previous[0]==amount:
            return
        connection.execute("UPDATE commission_adjustments SET status='superseded' WHERE closing_id=? AND status='pending'",(closing_id,))
        if difference:
            connection.execute("INSERT INTO commission_adjustments(closing_id,calculation_id,difference_cents,recalculated_cents,balance_cents,status,reason,created_at) VALUES (?,?,?,?,?,'pending',?,?)",
                (closing_id,calculation_id,difference,amount,balance,"Cambio posterior al cierre",int(self.clock())))

    def close(self,actor,unit,agent_id,month):
        self.require(actor,"commission_close",unit)
        first = month_start(month)
        next_month = date(first.year+int(first.month==12),first.month%12+1,8)
        now = datetime.fromtimestamp(self.clock(),ZoneInfo("America/Lima"))
        if now.date()<next_month:
            raise AccessError(409,"Cierre permitido desde el día 8 del mes siguiente")
        with self.databases.connect(unit) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT id,amount_cents,policy_version,target_version,reconciled_at,unresolved_conflicts,coverage_verified,input_guard FROM commission_calculations WHERE agent_id=? AND month=? ORDER BY id DESC LIMIT 1",(agent_id,month)).fetchone()
            if not row or row[1] is None or row[2] is None or row[3] is None or not row[4] or row[5] or not row[6]:
                raise AccessError(409,"Falta conciliación, cobertura, resolución o configuración válida")
            try:
                reconciled=datetime.fromisoformat(row[4])
                if reconciled.tzinfo is None or reconciled.astimezone(ZoneInfo('America/Lima'))<datetime.combine(next_month,datetime.min.time(),ZoneInfo('America/Lima')):
                    raise ValueError
            except (ValueError,TypeError):
                raise AccessError(409,"Conciliar tras finalizar la ventana de maduración antes del cierre") from None
            if row[7]!=self._input_guard(unit,agent_id,month):
                raise AccessError(409,"Las fuentes o reducciones cambiaron; conciliar antes del cierre")
            with self.databases.connect("config") as config:
                policy = config.execute("SELECT id FROM commission_policies WHERE unit=? AND month=? ORDER BY id DESC LIMIT 1",(unit,month)).fetchone()
                target = config.execute("SELECT id FROM monthly_targets WHERE unit=? AND agent_id=? AND month=? ORDER BY id DESC LIMIT 1",(unit,agent_id,month)).fetchone()
            if not policy or not target or (policy[0],target[0])!=(row[2],row[3]):
                raise AccessError(409,"Recalcular con las versiones vigentes antes del cierre")
            if connection.execute("SELECT 1 FROM commission_closings WHERE agent_id=? AND month=?",(agent_id,month)).fetchone():
                raise AccessError(409,"Período ya cerrado")
            cursor = connection.execute("INSERT INTO commission_closings(agent_id,month,approved_cents,calculation_id,actor_user_id,closed_at) VALUES (?,?,?,?,?,?)",
                (agent_id,month,row[1],row[0],actor.user_id,now.isoformat()))
            connection.execute("INSERT INTO business_events(actor_user_id,action,subject,detail_json,occurred_at) VALUES (?,?,?,?,?)",
                (actor.user_id,"commission_closed",f"{agent_id}:{month}",json.dumps({"amount_cents":row[1]}),int(self.clock())))
            connection.commit()
            return cursor.lastrowid

    def decide(self,actor,unit,adjustment_id,approve,reason):
        self.require(actor,"commission_adjustments",unit)
        if type(approve) is not bool or not reason.strip():
            raise AccessError(422,"Decisión y motivo requeridos")
        with self.databases.connect(unit) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT closing_id,status,recalculated_cents,balance_cents FROM commission_adjustments WHERE id=?",(adjustment_id,)).fetchone()
            if not row or row[1]!="pending":
                raise AccessError(409,"Ajuste no vigente")
            closing = connection.execute("SELECT agent_id,month,approved_cents FROM commission_closings WHERE id=?",(row[0],)).fetchone()
            latest = connection.execute("SELECT amount_cents,input_guard,coverage_verified,unresolved_conflicts FROM commission_calculations WHERE agent_id=? AND month=? ORDER BY id DESC LIMIT 1",closing[:2]).fetchone()
            approved = connection.execute("SELECT COALESCE(SUM(difference_cents),0) FROM commission_adjustments WHERE closing_id=? AND status='approved'",(row[0],)).fetchone()[0]
            if not latest or latest[0]!=row[2] or closing[2]+approved!=row[3]:
                raise AccessError(409,"Cálculo del ajuste desactualizado")
            if approve and (not latest[2] or latest[3] or latest[1]!=self._input_guard(unit,*closing[:2])):
                raise AccessError(409,"Conciliar fuentes y resolver conflictos antes de aprobar")
            connection.execute("UPDATE commission_adjustments SET status=?,reason=?,decision_user_id=?,decided_at=? WHERE id=?",
                ("approved" if approve else "rejected",reason.strip(),actor.user_id,int(self.clock()),adjustment_id))
            connection.execute("INSERT INTO business_events(actor_user_id,action,subject,detail_json,occurred_at) VALUES (?,?,?,?,?)",
                (actor.user_id,"commission_adjustment_decided",str(adjustment_id),json.dumps({"approved":approve,"reason":reason.strip()}),int(self.clock())))
            connection.commit()
