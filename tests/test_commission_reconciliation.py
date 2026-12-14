from datetime import date, datetime, timezone
import pandas as pd
import pytest

from test_api import environment
from test_business import setup
from cgo_v2.auth import AccessError
from cgo_v2.targets import TargetService
from cgo_v2.commissions import CommissionService
from cgo_v2.commission_reconciliation import reconcile_month
from cgo_v2.effectiveness import EffectivenessService
from cgo_v2.formulas import LEGACY_EXPRESSION
from cgo_v2.masters import MasterService


def configure(environment):
    db,identity,agent,actor,now = setup(environment)
    now[0] = int(datetime(2026,12,8,15,tzinfo=timezone.utc).timestamp())
    targets = TargetService(db,identity.clock)
    targets.set_target(actor,"autos",agent,"2026-11","2","Synthetic target")
    commissions = CommissionService(db,identity.clock)
    commissions.policy(actor,"autos","2026-11",LEGACY_EXPRESSION,"100","half_even",["Preventivo"],"Synthetic policy")
    return db,identity,agent,actor,targets,commissions


def refresh(db,agent,unit="autos",empty=False):
    appointments = []
    presences = []
    for i,(day,motive) in enumerate([("2026-11-02","Preventivo"),("2026-11-16","Correctivo")]):
        appointments.append(dict(id_cita=str(i),appointment_number=i+1,placa_normalizada=f"FIX{i}",fecha_cita=day,
            fecha_hora_cita_lima=day+"T10:00:00",fecha_creacion_lima="2026-10-01",agente="fixture",agent_id=agent,
            motivos=motive,canal_agenda="CALL CENTER",status="scheduled"))
        presences.append(dict(presencia_id=f"p{i}",placa_normalizada=f"FIX{i}",fecha_visita=day,fuente="fixture",
            tiene_cotizacion=True,tiene_orden=False,numeros_cotizacion=f"Q{i}",numeros_orden=""))
    citas,presences = pd.DataFrame(appointments),pd.DataFrame(presences)
    if empty: citas,presences = citas.iloc[:0],presences.iloc[:0]
    return EffectivenessService(db).refresh(unit,citas,presences,date(2026,11,1),date(2026,12,1),context_complete=True,input_version="synthetic")


def test_bridge_never_invents_missing_history_and_filters_services_idempotently(environment):
    db,identity,agent,actor,targets,commissions = configure(environment)
    assert reconcile_month(db,"autos",agent,"2026-11",clock=identity.clock)["state"]=="pending_reconciliation"
    refresh(db,agent)
    result = reconcile_month(db,"autos",agent,"2026-11",clock=identity.clock)
    assert result["result"]==1 and result["amount_cents"]==5000
    saved = commissions.read(actor,"autos",agent,"2026-11")["calculation"]
    assert saved["result"]==1 and saved["achievement_pct"]=="50" and saved["factor_incentive_pct"]=="50"
    assert saved["next_threshold_pct"]=="60" and saved["missing_next_threshold"]==1
    duplicate = reconcile_month(db,"autos",agent,"2026-11",clock=identity.clock)
    assert duplicate["unchanged"] and duplicate["calculation_id"]==result["calculation_id"]
    # Even with source/config present, supported-unit work cannot generate a second commission.
    targets.set_target(actor,"motos",agent,"2026-11","2","Explicit synthetic target")
    commissions.policy(actor,"motos","2026-11",LEGACY_EXPRESSION,"100","half_even",["Preventivo"],"Synthetic")
    refresh(db,agent,"motos")
    assert reconcile_month(db,"motos",agent,"2026-11",clock=identity.clock)["state"]=="outside_primary_unit"


def test_unchanged_inputs_skip_target_distribution_and_effectiveness_processing(environment,monkeypatch):
    import cgo_v2.commission_reconciliation as bridge
    db,identity,agent,actor,targets,commissions=configure(environment)
    refresh(db,agent)
    saved=reconcile_month(db,'autos',agent,'2026-11',clock=identity.clock)
    with monkeypatch.context() as patched:
        def unexpected(*args,**kwargs):raise AssertionError('Unchanged inputs must use the cached calculation')
        patched.setattr(TargetService,'calculate',unexpected)
        patched.setattr(bridge.pd,'DataFrame',unexpected)
        for _ in range(3):
            cached=reconcile_month(db,'autos',agent,'2026-11',clock=identity.clock)
            assert cached['unchanged'] and cached['calculation_id']==saved['calculation_id'] and cached['result']==1
    targets.set_target(actor,'autos',agent,'2026-11','4','Explicit changed historical target')
    updated=reconcile_month(db,'autos',agent,'2026-11',clock=identity.clock)
    assert not updated['unchanged'] and updated['amount_cents']==0
    assert updated['calculation_id']!=saved['calculation_id']


def test_successful_source_reconciliation_refreshes_closing_evidence_even_when_rows_unchanged(environment):
    db,identity,agent,actor,targets,commissions=configure(environment)
    refresh(db,agent)
    previous=reconcile_month(db,'autos',agent,'2026-11',clock=identity.clock)
    with db.connect('autos') as c:
        c.execute("UPDATE effectiveness_reconciliations SET observed_at='2026-12-09T12:00:00+00:00'");c.commit()
    updated=reconcile_month(db,'autos',agent,'2026-11',clock=identity.clock)
    assert not updated['unchanged'] and updated['amount_cents']==previous['amount_cents']
    assert reconcile_month(db,'autos',agent,'2026-11',clock=identity.clock)['unchanged']


def test_zero_target_pending_review_survives_record_and_api_projection(environment):
    db,identity,agent,actor,targets,commissions = configure(environment)
    refresh(db,agent)
    targets.reduce(actor,"autos",agent,"2026-11-01","2026-11-30","1","vacation","Synthetic approved leave")
    result = reconcile_month(db,"autos",agent,"2026-11",clock=identity.clock)
    assert result["state"]=="pending_superadmin_review" and result["amount_cents"] is None and result["result"]==1
    assert commissions.read(actor,"autos",agent,"2026-11")["state"]=="pending_superadmin_review"
    assert commissions.read(actor,"autos",agent,"2026-11")["calculation"]["result"]==1
    assert commissions.read(actor,"autos",agent,"2026-11")["calculation"]["achievement_pct"] is None
    with pytest.raises(AccessError): commissions.close(actor,"autos",agent,"2026-11")


def test_new_reduction_blocks_stale_close_and_changed_source_blocks_adjustment_approval(environment):
    db,identity,agent,actor,targets,commissions = configure(environment)
    refresh(db,agent)
    reconcile_month(db,"autos",agent,"2026-11",clock=identity.clock)
    targets.reduce(actor,"autos",agent,"2026-11-02","2026-11-02","0.5","authorized_leave","Synthetic reduction")
    with pytest.raises(AccessError,match="reducciones"): commissions.close(actor,"autos",agent,"2026-11")
    reconcile_month(db,"autos",agent,"2026-11",clock=identity.clock)
    commissions.close(actor,"autos",agent,"2026-11")
    targets.set_target(actor,"autos",agent,"2026-11","1","Synthetic revision")
    reconcile_month(db,"autos",agent,"2026-11",clock=identity.clock)
    adjustment = commissions.adjustments(actor,"autos")[0]["id"]
    refresh(db,agent,empty=True)
    with pytest.raises(AccessError,match="Conciliar"): commissions.decide(actor,"autos",adjustment,True,"Must reject stale source")


def test_dated_primary_assignment_limits_actuals_without_transferring_targets(environment):
    db,identity,agent,actor,targets,commissions = configure(environment)
    MasterService(db,identity.clock).assign(actor,agent,"motos","2026-11-01","Synthetic permanent assignment")
    MasterService(db,identity.clock).assign(actor,agent,"autos","2026-11-15","Synthetic permanent return")
    refresh(db,agent)
    result = reconcile_month(db,"autos",agent,"2026-11",clock=identity.clock)
    # The only Preventivo occurred while Motos was primary; Correctivo remains ineligible.
    assert result["result"]==0 and result["amount_cents"]==0
    assert targets.read(actor,"autos",agent,"2026-11")["adjusted_target"]=="2"

def test_source_mapping_change_requires_source_refresh_not_only_local_commission_recalculation(environment):
    db,identity,agent,actor,targets,commissions = configure(environment)
    refresh(db,agent)
    reconcile_month(db,"autos",agent,"2026-11",clock=identity.clock)
    MasterService(db,identity.clock).map_identifier(actor,"databricks","fixture-creator","2026-01-01",None,"Synthetic mapping change",agent_id=agent)
    with pytest.raises(AccessError,match="fuentes"): commissions.close(actor,"autos",agent,"2026-11")
    result = reconcile_month(db,"autos",agent,"2026-11",clock=identity.clock)
    assert result["state"]=="pending_reconciliation" and result["amount_cents"] is None
    refresh(db,agent)
    assert reconcile_month(db,"autos",agent,"2026-11",clock=identity.clock)["state"]=="provisional"
