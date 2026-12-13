"""M4 versioned policies and immutable local commission closing/adjustment ledger."""
from datetime import date, datetime
from fractions import Fraction
import json
import time
from zoneinfo import ZoneInfo

from .auth import AccessError, audit
from .formulas import evaluate, money_cents, parse
from .permissions import allowed
from .targets import month_start, exact, decimal_text


class CommissionService:
    def __init__(self,databases,clock=time.time):
        self.databases,self.clock = databases,clock

    def require(self,actor,action,unit,agent_id=None):
        if not allowed(actor,action,unit,subject_agent_id=agent_id):
            raise AccessError(403,"Acceso denegado")

    def policy(self,actor,unit,month,expression,base_incentive,rounding,eligible_services,reason):
        self.require(actor,"commission_policy",unit)
        if month_start(month)<date(2026,11,1) or exact(base_incentive)<0 or rounding != "half_even" or not reason.strip():
            raise AccessError(422,"Política incompleta o período inválido")
        if not isinstance(eligible_services,list) or not eligible_services or any(not isinstance(s,str) or not s.strip() for s in eligible_services):
            raise AccessError(422,"Servicios elegibles requeridos")
        parse(expression)
        # Required syntax/simulation/boundary checks before any policy becomes active.
        for achievement in ("0","0.49","0.5","0.6","0.7","0.8","0.9","0.95","1","1.01","1.5","2"):
            result = evaluate(expression,dict(result=exact(achievement)*100,target="100",achievement=achievement,base_incentive=base_incentive))
            if result<0:
                raise AccessError(422,"La simulación devuelve una comisión negativa")
            money_cents(result,rounding)
        with self.databases.connect("config") as connection:
            cursor = connection.execute("INSERT INTO commission_policies(unit,month,expression,base_incentive,money_rounding,eligible_services_json,reason,actor_user_id,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (unit,month,expression,decimal_text(exact(base_incentive)),rounding,json.dumps(eligible_services),reason.strip(),actor.user_id,int(self.clock())))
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
        return {"state":"provisional","amount_cents":money_cents(amount,policy[3]),"policy_version":policy[0]}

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
        with self.databases.connect(unit) as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute("INSERT INTO commission_calculations(agent_id,month,amount_cents,policy_version,target_version,reconciled_at,unresolved_conflicts,coverage_verified,input_version,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (agent_id,month,amount,calculation.get("policy_version"),target_version,reconciled_at,unresolved_conflicts,int(coverage_verified),input_version,int(self.clock())))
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
            calculation = connection.execute("SELECT amount_cents FROM commission_calculations WHERE agent_id=? AND month=? ORDER BY id DESC LIMIT 1",(agent_id,month)).fetchone()
            closing = connection.execute("SELECT id,approved_cents FROM commission_closings WHERE agent_id=? AND month=?",(agent_id,month)).fetchone()
            approved,pending = 0,False
            if closing:
                approved = connection.execute("SELECT COALESCE(SUM(difference_cents),0) FROM commission_adjustments WHERE closing_id=? AND status='approved'",(closing[0],)).fetchone()[0]
                pending = connection.execute("SELECT 1 FROM commission_adjustments WHERE closing_id=? AND status='pending'",(closing[0],)).fetchone() is not None
        return {"state":"pending_adjustment" if pending else "closed" if closing else "provisional" if calculation and calculation[0] is not None else "pending_configuration",
            "provisional_cents":calculation[0] if calculation else None,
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
            row = connection.execute("SELECT id,amount_cents,policy_version,target_version,reconciled_at,unresolved_conflicts,coverage_verified FROM commission_calculations WHERE agent_id=? AND month=? ORDER BY id DESC LIMIT 1",(agent_id,month)).fetchone()
            if not row or row[1] is None or row[2] is None or row[3] is None or not row[4] or row[5] or not row[6]:
                raise AccessError(409,"Falta conciliación, cobertura, resolución o configuración válida")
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
            latest = connection.execute("SELECT amount_cents FROM commission_calculations WHERE agent_id=? AND month=? ORDER BY id DESC LIMIT 1",closing[:2]).fetchone()
            approved = connection.execute("SELECT COALESCE(SUM(difference_cents),0) FROM commission_adjustments WHERE closing_id=? AND status='approved'",(row[0],)).fetchone()[0]
            if not latest or latest[0]!=row[2] or closing[2]+approved!=row[3]:
                raise AccessError(409,"Cálculo del ajuste desactualizado")
            connection.execute("UPDATE commission_adjustments SET status=?,reason=?,decision_user_id=?,decided_at=? WHERE id=?",
                ("approved" if approve else "rejected",reason.strip(),actor.user_id,int(self.clock()),adjustment_id))
            connection.execute("INSERT INTO business_events(actor_user_id,action,subject,detail_json,occurred_at) VALUES (?,?,?,?,?)",
                (actor.user_id,"commission_adjustment_decided",str(adjustment_id),json.dumps({"approved":approve,"reason":reason.strip()}),int(self.clock())))
            connection.commit()
