"""D39-D50 targets, calculated as exact fractions without redistributing lost targets."""
import calendar
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, localcontext
from fractions import Fraction
import time
import json
import re

from .auth import AccessError, audit
from .permissions import allowed

KINDS = {"vacation","medical_leave","authorized_leave","support","unit_closure","holiday","workshop_capacity"}


def exact(value) -> Fraction:
    if isinstance(value,Fraction):
        if max(value.numerator.bit_length(),value.denominator.bit_length())>4096 or abs(value)>10**12:
            raise AccessError(422,"Valor fuera de límites")
        return value
    if not isinstance(value,(str,int,Decimal)) or isinstance(value,bool):
        raise AccessError(422,"Valor decimal inválido")
    try:
        if isinstance(value,str) and re.fullmatch(r'[+-]?\d{1,1300}/[1-9]\d{0,1299}',value):
            numerator,denominator=map(int,value.split('/'))
            if max(numerator.bit_length(),denominator.bit_length())>4096:raise ValueError
            return exact(Fraction(numerator,denominator))
        number = Decimal(value)
        if (not number.is_finite() or len(number.as_tuple().digits)>100 or number.as_tuple().exponent < -100
            or number.as_tuple().exponent > 100 or abs(number) > Decimal("1e12")):
            raise ValueError
        return Fraction(number)
    except (InvalidOperation,ValueError):
        raise AccessError(422,"Valor decimal inválido") from None


def month_start(value: str) -> date:
    try:
        day = date.fromisoformat(value + "-01")
        if day.strftime("%Y-%m") != value or day < date(2026,1,1):
            raise ValueError
        return day
    except (ValueError,TypeError):
        raise AccessError(422,"Mes inválido") from None


def decimal_text(value: Fraction) -> str:
    with localcontext() as context:
        context.prec = 50
        return str(Decimal(value.numerator)/Decimal(value.denominator))


def storage_text(value: Fraction) -> str:
    """Persist exact rational values; decimal formatting is a presentation concern."""
    return str(value.numerator) if value.denominator==1 else f'{value.numerator}/{value.denominator}'


def distribute(month: str, target, reductions: list[dict]) -> list[dict]:
    first = month_start(month)
    target = exact(target)
    if target < 0:
        raise AccessError(422,"Meta negativa")
    days = [first+timedelta(days=i) for i in range(calendar.monthrange(first.year,first.month)[1])]
    weights = [Fraction(1) if day.weekday()<5 else Fraction(1,2) if day.weekday()==5 else Fraction(0) for day in days]
    denominator = sum(weights)
    result = []
    for day,weight in zip(days,weights):
        applicable = [exact(r["fraction"]) for r in reductions if r["from_date"] <= day.isoformat() <= r["to_date"]]
        if any(value < 0 or value > 1 for value in applicable):
            raise AccessError(422,"Reducción inválida")
        reduction = max(applicable,default=Fraction(0))
        baseline = target*weight/denominator
        result.append({"date":day,"baseline":baseline,"adjusted":baseline*(1-reduction),"reduction":reduction})
    return result


def capacity_suggestion(normal: list, restricted: list) -> Fraction | None:
    if not normal or len(normal)!=len(restricted) or any(v is None for v in normal+restricted):
        return None
    normal,restricted = list(map(exact,normal)),list(map(exact,restricted))
    if any(n<0 or r<0 or r>n for n,r in zip(normal,restricted)):
        raise AccessError(422,"Capacidad inválida")
    total = sum(normal)
    return (total-sum(restricted))/total if total>0 else None


class TargetService:
    def __init__(self, databases, clock=time.time):
        self.databases,self.clock = databases,clock

    def _authorize(self, actor, unit, agent_id, action):
        if not allowed(actor,action,unit,subject_agent_id=agent_id):
            raise AccessError(403,"Acceso denegado")
        if agent_id is not None:
            with self.databases.connect("config") as connection:
                agent = connection.execute("SELECT active FROM agents WHERE id=?",(agent_id,)).fetchone()
                authorized = connection.execute("SELECT 1 FROM agent_authorized_units WHERE agent_id=? AND unit=?",(agent_id,unit)).fetchone()
            if not agent or not agent[0] or not authorized:
                raise AccessError(422,"Agente no disponible en la unidad")

    def set_target(self, actor, unit, agent_id, month, amount, reason):
        self._authorize(actor,unit,agent_id,"targets")
        month_start(month)
        amount = exact(amount)
        if amount < 0 or not reason.strip():
            raise AccessError(422,"Meta o motivo inválido")
        with self.databases.connect("config") as connection:
            connection.execute("BEGIN IMMEDIATE")
            before = connection.execute("SELECT amount FROM monthly_targets WHERE unit=? AND agent_id=? AND month=? ORDER BY id DESC LIMIT 1",(unit,agent_id,month)).fetchone()
            cursor = connection.execute("INSERT INTO monthly_targets(unit,agent_id,month,amount,reason,actor_user_id,created_at) VALUES (?,?,?,?,?,?,?)",
                (unit,agent_id,month,storage_text(amount),reason.strip(),actor.user_id,int(self.clock())))
            audit(connection,int(self.clock()),actor.user_id,"monthly_target_version",f"{unit}:{agent_id}:{month}",
                  before={"amount":before[0]} if before else None,after={"amount":decimal_text(amount),"reason":reason.strip()})
            connection.commit()
            return cursor.lastrowid

    def reduce(self, actor, unit, agent_id, from_date, to_date, fraction, kind, reason, supersedes_id=None,use_capacity_suggestion=False,capacity_version=None):
        self._authorize(actor,unit,agent_id,"reductions")
        try:
            start,end = date.fromisoformat(from_date),date.fromisoformat(to_date)
        except ValueError:
            raise AccessError(422,"Fecha inválida") from None
        fraction = exact(fraction)
        if start>end or (end-start).days>366 or not 0 <= fraction <= 1 or kind not in KINDS or not reason.strip():
            raise AccessError(422,"Reducción o motivo inválido")
        if kind in {"vacation","medical_leave","authorized_leave","support"} and agent_id is None:
            raise AccessError(422,"Agente requerido")
        if kind in {"unit_closure","holiday"} and (agent_id is not None or fraction!=1):
            raise AccessError(422,"Cierre total requiere reducción de unidad al 100%")
        if type(use_capacity_suggestion) is not bool or (use_capacity_suggestion and (kind!='workshop_capacity' or start!=end)):
            raise AccessError(422,"Sugerencia de capacidad válida solo para un día de capacidad")
        if kind=="support":
            from .masters import MasterService
            masters = MasterService(self.databases,self.clock)
            for offset in range((end-start).days+1):
                if masters.primary_unit(agent_id,(start+timedelta(days=offset)).isoformat())!=unit:
                    raise AccessError(422,"El apoyo solo reduce la meta de la unidad primaria vigente")
        with self.databases.connect("config") as connection:
            connection.execute("BEGIN IMMEDIATE")
            before = None
            basis=None
            if kind=='workshop_capacity':
                from .capacity import CapacityService
                capacity=CapacityService(self.databases,self.clock)
                evidence=[capacity.suggestion(unit,(start+timedelta(days=offset)).isoformat()) for offset in range((end-start).days+1)]
                if use_capacity_suggestion:
                    if evidence[0]['version']!=capacity_version:raise AccessError(409,"Capacidad cambió; consultar antes de aprobar")
                    pair=evidence[0]['suggested_fraction_exact']
                    if pair is None:raise AccessError(422,"Capacidad insuficiente para sugerencia; aprobación manual requerida")
                    fraction=Fraction(*pair)
                basis=json.dumps(evidence)
            if supersedes_id is not None:
                before = connection.execute("SELECT unit,agent_id,fraction FROM target_reductions WHERE id=?",(supersedes_id,)).fetchone()
                if not before or before[:2]!=(unit,agent_id) or connection.execute("SELECT 1 FROM target_reductions WHERE supersedes_id=?",(supersedes_id,)).fetchone():
                    raise AccessError(409,"Versión de reducción no vigente")
            cursor = connection.execute("INSERT INTO target_reductions(unit,agent_id,from_date,to_date,fraction,kind,reason,actor_user_id,created_at,supersedes_id,capacity_basis_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (unit,agent_id,from_date,to_date,storage_text(fraction),kind,reason.strip(),actor.user_id,int(self.clock()),supersedes_id,basis))
            audit(connection,int(self.clock()),actor.user_id,"target_reduction_version",f"reduction:{cursor.lastrowid}",
                  before={"fraction":before[2]} if before else None,after={"fraction":decimal_text(fraction),"reason":reason.strip()})
            connection.commit()
            return cursor.lastrowid

    def read(self, actor, unit, agent_id, month):
        self._authorize(actor,unit,agent_id,"individual")
        return self.calculate(unit,agent_id,month)

    def team(self,unit,month):
        """D39/D41: sum explicit targets for dated primary members; never seed defaults."""
        first=month_start(month);end=date(first.year+int(first.month==12),first.month%12+1,1)
        with self.databases.connect('config') as connection:
            rows=connection.execute('SELECT s.agent_id,s.effective_from,s.unit FROM agent_assignments s JOIN agent_authorized_units u ON u.agent_id=s.agent_id WHERE u.unit=? ORDER BY s.agent_id,s.effective_from',(unit,)).fetchall()
        history={}
        for identifier,day,primary in rows:history.setdefault(identifier,[]).append((day,primary))
        members=[]
        for identifier,assignments in history.items():
            if any(primary==unit and day<end.isoformat() and (assignments[index+1][0] if index+1<len(assignments) else '9999-12-31')>first.isoformat() for index,(day,primary) in enumerate(assignments)):
                members.append(identifier)
        targets=[self.calculate(unit,identifier,month) for identifier in members]
        if not targets or any(value['target_version'] is None for value in targets):
            return {'state':'pending_configuration','adjusted_target':None,'original_target':None,'days':[]}
        total=sum(Fraction(*value['adjusted_target_exact']) for value in targets)
        original=sum(Fraction(*value['original_target_exact']) for value in targets)
        days=[]
        for index,day in enumerate(targets[0]['days']):
            amount=sum(Fraction(*value['days'][index]['adjusted_exact']) for value in targets)
            days.append({'date':day['date'],'adjusted':decimal_text(amount),'adjusted_exact':[amount.numerator,amount.denominator]})
        return {'state':'configured','adjusted_target':decimal_text(total),'adjusted_target_exact':[total.numerator,total.denominator],
            'original_target':decimal_text(original),'original_target_exact':[original.numerator,original.denominator],'days':days}

    def calculate(self, unit, agent_id, month):
        """Host business calculation; HTTP callers pass through read/authorization."""
        first = month_start(month)
        with self.databases.connect("config") as connection:
            row = connection.execute("SELECT id,amount FROM monthly_targets WHERE unit=? AND agent_id=? AND month=? ORDER BY id DESC LIMIT 1",(unit,agent_id,month)).fetchone()
            reductions = connection.execute("SELECT r.from_date,r.to_date,r.fraction FROM target_reductions r WHERE r.unit=? AND (r.agent_id=? OR r.agent_id IS NULL) AND NOT EXISTS(SELECT 1 FROM target_reductions newer WHERE newer.supersedes_id=r.id)",(unit,agent_id)).fetchall()
        if not row:
            return {"state":"pending_configuration","target_version":None,"days":[],"adjusted_target":None}
        days = distribute(month,row[1],[dict(zip(("from_date","to_date","fraction"),r)) for r in reductions])
        total = sum(d["adjusted"] for d in days)
        return {"state":"configured","target_version":row[0],"adjusted_target":decimal_text(total),
            'original_target':decimal_text(exact(row[1])),'original_target_exact':[exact(row[1]).numerator,exact(row[1]).denominator],
            "adjusted_target_exact":[total.numerator,total.denominator],
            "days":[{"date":d["date"].isoformat(),"baseline":decimal_text(d["baseline"]),"adjusted":decimal_text(d["adjusted"]),
                     "adjusted_exact":[d["adjusted"].numerator,d["adjusted"].denominator],"reduction":decimal_text(d["reduction"])} for d in days]}
