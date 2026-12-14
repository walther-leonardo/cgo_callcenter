from datetime import date
import json
import pytest
from test_api import environment,ready,BASE
from cgo_v2.capacity import CapacityService
from cgo_v2.targets import TargetService
from cgo_v2.permissions import Principal
from cgo_v2.auth import AccessError


def setup(environment):
    db,identity,client,now=environment;headers=ready(client)
    actor=identity.authenticate(headers['Authorization'].split()[1]).principal
    ids=[client.post(BASE+'/workshops',headers=headers,json={'unit':'autos','display_name':name}).json()['id'] for name in ['Fixture A','Fixture B']]
    return db,identity,client,headers,actor,ids


def test_capacity_loss_requires_known_references_and_explicit_approval_with_immutable_evidence(environment):
    db,identity,client,headers,actor,ids=setup(environment)
    service=CapacityService(db,identity.clock)
    assert service.suggestion('autos','2026-11-02')['suggested_fraction'] is None
    for workshop in ids:service.configure(actor,workshop,'2026-01-01',60,30,'Synthetic normal capacity')
    service.limit(actor,ids[0],'2026-11-02',30,'Synthetic temporary cap')
    suggestion=service.suggestion('autos','2026-11-02')
    assert suggestion['suggested_fraction_exact']==[1,4] and suggestion['requires_approval']
    with db.connect('config') as c:assert c.execute('SELECT count(*) FROM target_reductions').fetchone()[0]==0
    target=TargetService(db,identity.clock)
    reduction=target.reduce(actor,'autos',None,'2026-11-02','2026-11-02','0.2','workshop_capacity','Explicit adjusted approval')
    with db.connect('config') as c:
        evidence=c.execute('SELECT capacity_basis_json FROM target_reductions WHERE id=?',(reduction,)).fetchone()[0]
        assert json.loads(evidence)[0]['suggested_fraction_exact']==[1,4]
    service.limit(actor,ids[0],'2026-11-02',0,'Later closure')
    with db.connect('config') as c:assert c.execute('SELECT capacity_basis_json FROM target_reductions WHERE id=?',(reduction,)).fetchone()[0]==evidence
    assert service.suggestion('autos','2026-11-02')['suggested_fraction_exact']==[1,2]
    service.limit(actor,ids[0],'2026-11-02',None,'Clear override with history')
    assert service.suggestion('autos','2026-11-02')['suggested_fraction']=='0'


def test_capacity_permission_scope_zero_unknown_and_dated_versions(environment):
    db,identity,client,headers,actor,ids=setup(environment)
    service=CapacityService(db,identity.clock)
    supervisor=Principal(2,'supervisor',frozenset({'autos'}))
    with pytest.raises(AccessError):service.configure(supervisor,ids[0],'2026-01-01',60,30,'Denied')
    service.configure(actor,ids[0],'2026-11-01',60,None,'Undefined Saturday')
    service.configure(actor,ids[1],'2026-11-01',60,30,'Known capacity')
    assert service.suggestion('autos','2026-10-31')['suggested_fraction'] is None
    assert service.suggestion('autos','2026-11-07')['suggested_fraction'] is None
    service.configure(actor,ids[0],'2026-11-01',60,30,'Explicit Saturday revision')
    service.limit(actor,ids[0],'2026-11-07',0,'Workshop closure')
    assert service.suggestion('autos','2026-11-07')['suggested_fraction_exact']==[1,2]
    response=client.get(BASE+'/units/autos/capacity-suggestion?date=2026-11-07',headers=headers)
    assert response.status_code==200 and response.json()['workshops'][0]['restricted']==0
    assert service.suggestion('motos','2026-11-07')['suggested_fraction'] is None
    with pytest.raises(AccessError):service.configure(actor,ids[0],'2026-11-01',True,30,'No boolean capacity')

def test_exact_third_suggestion_stale_approval_and_approved_fraction_storage(environment):
    from fractions import Fraction
    db,identity,client,headers,actor,ids=setup(environment)
    capacity=CapacityService(db,identity.clock)
    for workshop,normal in zip(ids,[60,30]):capacity.configure(actor,workshop,'2026-01-01',normal,normal,'Fixture exact reference')
    capacity.limit(actor,ids[0],'2026-11-02',30,'Fixture 30 of 90 loss')
    suggestion=capacity.suggestion('autos','2026-11-02')
    assert suggestion['suggested_fraction_exact']==[1,3]
    agent=client.post(BASE+'/agents',headers=headers,json={'display_name':'Exact fixture','primary_unit':'autos','effective_from':'2026-01-01'}).json()['id']
    target=TargetService(db,identity.clock)
    target.set_target(actor,'autos',agent,'2026-11','1/3','Exact rational target')
    assert target.read(actor,'autos',agent,'2026-11')['adjusted_target_exact']==[1,3]
    target.reduce(actor,'autos',None,'2026-11-02','2026-11-02','0','workshop_capacity','Explicit suggested approval',use_capacity_suggestion=True,capacity_version=suggestion['version'])
    daily=target.read(actor,'autos',agent,'2026-11')['days']
    chosen=next(day for day in daily if day['date']=='2026-11-02')
    # Month has exact total weight 23: Monday baseline (1/3)/23 reduced by 1/3.
    baseline=Fraction(1,3)/sum(Fraction(1) if date(2026,11,d).weekday()<5 else Fraction(1,2) if date(2026,11,d).weekday()==5 else 0 for d in range(1,31))
    assert Fraction(*chosen['adjusted_exact'])==baseline*Fraction(2,3)
    capacity.limit(actor,ids[0],'2026-11-02',0,'Changed capacity')
    with pytest.raises(AccessError,match='Capacidad cambió'):
        target.reduce(actor,'autos',None,'2026-11-02','2026-11-02','0','workshop_capacity','Cannot approve stale display',use_capacity_suggestion=True,capacity_version=suggestion['version'])
