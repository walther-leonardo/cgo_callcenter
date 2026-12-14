from datetime import date
import pandas as pd
import pytest

from cgo_v2.effectiveness import EffectivenessService
from cgo_v2.auth import AccessError
from cgo_v2.permissions import Principal
from cgo_v2.storage import DatabaseSet


def database_set(tmp_path):
    db = DatabaseSet(tmp_path / "instance"); db.initialize()
    with db.connect("config") as connection:
        connection.execute("INSERT INTO agents(id,display_name,primary_unit) VALUES (1,'Synthetic','autos')")
        connection.execute("INSERT INTO agent_authorized_units VALUES (1,'autos')")
        connection.commit()
    return db


def fixtures():
    citas = pd.DataFrame([
        dict(id_cita="a",appointment_number=1,placa_normalizada="FIX01",fecha_cita="2026-01-31",fecha_hora_cita_lima="2026-01-31T10:00:00",fecha_creacion_lima="2026-01-20",agente="fixture",agent_id=1,motivos="Preventivo",canal_agenda="CALL CENTER",status="scheduled"),
        dict(id_cita="b",appointment_number=2,placa_normalizada="FIX01",fecha_cita="2026-02-01",fecha_hora_cita_lima="2026-02-01T10:00:00",fecha_creacion_lima="2026-01-21",agente="fixture",agent_id=1,motivos="Preventivo",canal_agenda="CALL CENTER",status="scheduled"),
    ])
    presences = pd.DataFrame([dict(presencia_id="p",placa_normalizada="FIX01",fecha_visita="2026-02-01",fuente="fixture",tiene_cotizacion=True,tiene_orden=False,numeros_cotizacion="synthetic",numeros_orden="")])
    return citas,presences


def test_global_month_boundary_idempotence_and_unit_isolation(tmp_path):
    db = database_set(tmp_path)
    service = EffectivenessService(db)
    citas,presences = fixtures()
    service.refresh("autos",citas,presences,date(2026,1,1),date(2026,3,1),context_complete=True,input_version="fixture")
    admin = Principal(1,"superadmin",frozenset())
    rows = service.read(admin,"autos",date(2026,1,1),date(2026,3,1))["rows"]
    effective = [r for r in rows if r["es_efectiva"]]
    assert len(effective)==1 and effective[0]["id_cita"]=="b" and effective[0]["nivel"]=="N1"
    service.refresh("autos",citas,presences,date(2026,1,1),date(2026,3,1),context_complete=True,input_version="fixture")
    with db.connect("autos") as c:
        assert c.execute("SELECT count(*) FROM effectiveness_changes").fetchone()[0]==0
    assert service.read(admin,"motos",date(2026,1,1),date(2026,3,1))["available"] is False
    with pytest.raises(AccessError):
        service.refresh("autos",citas,presences,date(2026,1,1),date(2026,2,1),context_complete=False,input_version="incomplete")


def test_manual_override_survives_refresh_and_enforces_one_to_one(tmp_path):
    db = database_set(tmp_path)
    service = EffectivenessService(db); citas,presences = fixtures()
    admin = Principal(1,"superadmin",frozenset())
    service.refresh("autos",citas,presences,date(2026,1,1),date(2026,3,1),context_complete=True,input_version="fixture",observed_at='2026-02-02T12:00:00+00:00')
    service.override(admin,"autos","p","a","Synthetic manual attribution")
    with db.connect('autos') as c:assert c.execute('SELECT observed_at FROM effectiveness_state').fetchone()[0]=='2026-02-02T12:00:00+00:00'
    rows = service.read(admin,"autos",date(2026,1,1),date(2026,3,1))["rows"]
    assert next(r for r in rows if r["es_efectiva"])["id_cita"]=="a"
    service.refresh("autos",citas,presences,date(2026,1,1),date(2026,3,1),context_complete=True,input_version="fixture2")
    rows = service.read(admin,"autos",date(2026,1,1),date(2026,3,1))["rows"]
    assert sum(r["es_efectiva"] for r in rows)==1
    viewer = Principal(2,"viewer",frozenset({"autos"}),1)
    with pytest.raises(AccessError): service.override(viewer,"autos","p","b","Forbidden")
    assert len(service.read(viewer,"autos",date(2026,1,1),date(2026,3,1),agent_id=1)["rows"])==2
    with pytest.raises(AccessError): service.read(viewer,"autos",date(2026,1,1),date(2026,3,1),agent_id=2)


def test_unknown_agent_requires_review_and_bad_refresh_preserves_cache(tmp_path):
    db = database_set(tmp_path)
    service = EffectivenessService(db); citas,presences = fixtures()
    citas["agent_id"] = None
    result = service.refresh("autos",citas,presences,date(2026,1,1),date(2026,3,1),context_complete=True,input_version="fixture")
    assert result["manual_review"]==2
    with pytest.raises(AccessError):
        service.refresh("autos",pd.concat([citas,citas]),presences,date(2026,1,1),date(2026,3,1),context_complete=True,input_version="invalid")
    with db.connect("autos") as c:
        assert c.execute("SELECT count(*) FROM effectiveness_current").fetchone()[0]==2


def test_complete_empty_result_is_distinct_from_source_failure(tmp_path):
    db = database_set(tmp_path); service = EffectivenessService(db)
    citas,presences = fixtures()
    result = service.refresh("autos",citas.iloc[:0],presences.iloc[:0],date(2026,1,1),date(2026,3,1),context_complete=True,input_version="verified-empty")
    assert result["rows"]==0
    state = service.read(Principal(1,"superadmin",frozenset()),"autos",date(2026,1,1),date(2026,3,1))
    assert state["available"] is True and state["rows"]==[]

def test_unscanned_month_is_not_zero_and_adjacent_complete_windows_combine(tmp_path):
    db = database_set(tmp_path); service = EffectivenessService(db)
    citas,presences = fixtures(); actor = Principal(1,"superadmin",frozenset())
    service.refresh("autos",citas,presences,date(2026,1,1),date(2026,2,1),context_complete=True,input_version="jan")
    assert service.summary(actor,"autos",date(2026,2,1),date(2026,3,1))["available"] is False
    assert service.summary(actor,"autos",date(2026,2,1),date(2026,3,1))["summary"] is None
    assert service.read(actor,"autos",date(2026,2,1),date(2026,3,1))["available"] is False
    service.refresh("autos",citas,presences,date(2026,2,1),date(2026,3,1),context_complete=True,input_version="feb")
    assert service.summary(actor,"autos",date(2026,1,1),date(2026,3,1))["available"] is True
    assert service.summary(actor,"autos",date(2026,1,1),date(2026,4,1))["available"] is False

def test_mapping_change_invalidates_coverage_and_cannot_be_hidden_by_manual_override(tmp_path):
    db = database_set(tmp_path); service = EffectivenessService(db)
    citas,presences = fixtures(); actor = Principal(1,"superadmin",frozenset())
    service.refresh("autos",citas,presences,date(2026,1,1),date(2026,3,1),context_complete=True,input_version="fixture")
    with db.connect("config") as c:
        # A changed authorized identity universe requires source normalization again.
        c.execute("INSERT INTO agents(id,display_name,primary_unit) VALUES (2,'Second fixture','autos')")
        c.execute("INSERT INTO agent_authorized_units VALUES (2,'autos')");c.commit()
    assert service.summary(actor,"autos",date(2026,1,1),date(2026,3,1))["available"] is False
    with pytest.raises(AccessError,match="Mapeos"): service.override(actor,"autos","p","a","Cannot refresh stale mapping context")
