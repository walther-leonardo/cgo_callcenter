from datetime import date,datetime,timezone
from fractions import Fraction
import sqlite3

import pytest

from cgo_v2.targets import distribute,capacity_suggestion,TargetService
from cgo_v2.formulas import evaluate,LEGACY_EXPRESSION,money_cents
from cgo_v2.commissions import CommissionService
from cgo_v2.auth import AccessError
from cgo_v2.permissions import Principal
from test_api import environment,ready,BASE


def setup(environment):
    db,identity,client,now = environment
    headers = ready(client)
    agent = client.post(BASE+"/agents",headers=headers,json={"display_name":"Fixture","primary_unit":"autos",
        "authorized_units":["autos","motos"],"effective_from":"2026-01-01"}).json()["id"]
    actor = identity.authenticate(headers["Authorization"].split()[1]).principal
    return db,identity,agent,actor,now


def test_exact_weights_largest_overlap_and_no_redistribution():
    days = distribute("2026-11","600",[])
    assert sum(d["baseline"] for d in days)==600
    assert all(d["baseline"]==0 for d in days if d["date"].weekday()==6)
    monday = next(d["baseline"] for d in days if d["date"].weekday()==0)
    assert next(d["baseline"] for d in days if d["date"].weekday()==5)==monday/2
    reduced = distribute("2026-11","600",[
        dict(from_date="2026-11-02",to_date="2026-11-02",fraction="0.5"),
        dict(from_date="2026-11-02",to_date="2026-11-02",fraction="0.25"),
        dict(from_date="2026-11-03",to_date="2026-11-03",fraction="1")])
    assert sum(d["adjusted"] for d in reduced)==Fraction(600)-monday*Fraction(3,2)
    assert reduced[1]["adjusted"]==monday/2


def test_capacity_suggestion_never_infers_missing_capacity():
    assert capacity_suggestion([60,60],[30,60])==Fraction(1,4)
    assert capacity_suggestion([60,None],[30,20]) is None
    assert capacity_suggestion([0],[0]) is None


def test_versioned_targets_reductions_scopes_and_primary_support(environment):
    db,identity,agent,actor,now = setup(environment)
    service = TargetService(db,identity.clock)
    assert service.read(actor,"autos",agent,"2026-11")["state"]=="pending_configuration"
    v1 = service.set_target(actor,"autos",agent,"2026-11","600","Fixture baseline")
    v2 = service.set_target(actor,"autos",agent,"2026-11","510","Fixture revision")
    assert v2>v1 and service.read(actor,"autos",agent,"2026-11")["adjusted_target"]=="510"
    assert service.read(actor,"autos",agent,"2026-12")["state"]=="pending_configuration"
    reduction = service.reduce(actor,"autos",agent,"2026-11-02","2026-11-02","0.5","support","Fixture support")
    service.reduce(actor,"autos",agent,"2026-11-02","2026-11-02","0.25","support","Fixture correction",reduction)
    with db.connect("config") as c:
        assert c.execute("SELECT count(*) FROM target_reductions").fetchone()[0]==2
    with pytest.raises(AccessError):
        service.reduce(actor,"motos",agent,"2026-11-02","2026-11-02","0.5","support","Wrong primary")
    with pytest.raises(AccessError):
        service.reduce(actor,"autos",agent,"2026-11-02","2026-11-02","1","unauthorized_absence","No")
    viewer = Principal(1,"viewer",frozenset({"autos"}),agent)
    assert service.read(viewer,"autos",agent,"2026-11")["state"]=="configured"
    with pytest.raises(AccessError):
        service.set_target(viewer,"autos",agent,"2026-11","400","Forbidden")
    with pytest.raises(AccessError):
        service.read(viewer,"autos",agent+1,"2026-11")


@pytest.mark.parametrize("expression",["__import__('os')","result.__class__","[x for x in result]","result[0]",
    "2**1000000","open('x')","sum([1,2])","lambda: 1","1/0","min()"])
def test_formula_interpreter_blocks_code_and_invalid_math(expression):
    with pytest.raises(AccessError):
        evaluate(expression,dict(result="1",target="100",achievement="0.01",base_incentive="100"))


@pytest.mark.parametrize("count,cents",[(49,0),(50,5000),(60,6000),(70,7000),(80,8000),(90,9000),(95,10000),(100,10000),(101,10100),(151,15000)])
def test_exact_legacy_tiers(count,cents):
    amount = evaluate(LEGACY_EXPRESSION,dict(result=count,target=100,achievement=Fraction(count,100),base_incentive=100))
    assert money_cents(amount,"half_up")==cents


def test_money_tie_mode_requires_configuration():
    assert money_cents(Fraction(1005,1000),"half_up")==101
    assert money_cents(Fraction(1005,1000),"half_even")==100
    assert money_cents(Fraction(-1005,1000),"half_up")==-101
    with pytest.raises(AccessError): money_cents(Fraction(1),"unspecified")

def test_exact_input_bounds_reject_huge_exponents_before_fraction_allocation():
    from cgo_v2.targets import exact,storage_text
    for value in ('1e-1000000','1e1000000','1/0','1'+'0'*1301+'/3'):
        with pytest.raises(AccessError):exact(value)
    assert exact(storage_text(Fraction(1,3)))==Fraction(1,3)


def test_policy_isolation_missing_inputs_and_zero_target_unresolved(environment):
    db,identity,agent,actor,now = setup(environment)
    service = CommissionService(db,identity.clock)
    assert service.calculate("autos","2026-11",50,100)["amount_cents"] is None
    service.policy(actor,"autos","2026-11",LEGACY_EXPRESSION,"100","half_even",["Preventivo"],"Synthetic policy")
    assert service.calculate("autos","2026-11",50,100)["amount_cents"]==5000
    assert service.calculate("motos","2026-11",50,100)["amount_cents"] is None
    assert service.calculate("autos","2026-12",50,100)["amount_cents"] is None
    assert service.calculate("autos","2026-11",50,0)["state"]=="pending_superadmin_review"


def test_immutable_close_day8_adjustments_dedup_and_rejection(environment):
    db,identity,agent,actor,now = setup(environment)
    now[0] = int(datetime(2026,12,7,15,tzinfo=timezone.utc).timestamp())
    service = CommissionService(db,identity.clock)
    service.policy(actor,"autos","2026-11",LEGACY_EXPRESSION,"100","half_even",["Preventivo"],"Synthetic policy")
    TargetService(db,identity.clock).set_target(actor,"autos",agent,"2026-11","100","Synthetic target")
    def record(value,**kw):
        return service.record("autos",agent,"2026-11",dict(amount_cents=value,policy_version=1),target_version=1,
            reconciled_at=datetime.fromtimestamp(now[0],timezone.utc).isoformat(),unresolved_conflicts=kw.get("conflicts",0),coverage_verified=True,input_version="fixture")
    assert record(10000)>0
    with pytest.raises(AccessError,match="día 8"):
        service.close(actor,"autos",agent,"2026-11")
    now[0] = int(datetime(2026,12,8,15,tzinfo=timezone.utc).timestamp())
    with pytest.raises(AccessError,match='maduración'):service.close(actor,'autos',agent,'2026-11')
    record(10000)
    with pytest.raises(AccessError):
        service.close(Principal(2,"admin",frozenset({"autos"})),"autos",agent,"2026-11")
    service.close(actor,"autos",agent,"2026-11")
    record(12000)
    record(12000)
    with db.connect("autos") as c:
        assert c.execute("SELECT count(*) FROM commission_adjustments").fetchone()[0]==1
        adjustment = c.execute("SELECT id FROM commission_adjustments").fetchone()[0]
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("UPDATE commission_closings SET approved_cents=0")
    service.decide(actor,"autos",adjustment,False,"Fixture rejection")
    record(12000)
    with db.connect("autos") as c:
        assert c.execute("SELECT count(*) FROM commission_adjustments").fetchone()[0]==1
    record(13000)
    with db.connect("autos") as c:
        adjustment = c.execute("SELECT id FROM commission_adjustments WHERE status='pending'").fetchone()[0]
    service.decide(actor,"autos",adjustment,True,"Fixture approval")
    record(12000)
    with db.connect("autos") as c:
        assert c.execute("SELECT difference_cents FROM commission_adjustments WHERE status='pending'").fetchone()[0]==-1000
        assert c.execute("SELECT approved_cents FROM commission_closings").fetchone()[0]==10000
