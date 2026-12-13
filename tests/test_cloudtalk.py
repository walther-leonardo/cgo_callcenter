from datetime import date,datetime,timedelta,timezone
import json
import pandas as pd
import pytest

from test_api import environment,ready,BASE
from cgo_v2.auth import AccessError
from cgo_v2.cloudtalk import CloudTalkCache,RAW_COLUMNS
from cgo_v2.masters import MasterService
from cgo_v2.permissions import Principal
from actualizador_cloudtalk import normalizar_cloudtalk
from metricas_cloudtalk import construir_resumen_agentes


def setup(environment):
    db,identity,client,now = environment
    headers = ready(client)
    agent = client.post(BASE+"/agents",headers=headers,json={"display_name":"Internal fixture","primary_unit":"autos","authorized_units":["autos","motos"],"effective_from":"2026-01-01"}).json()["id"]
    actor = identity.authenticate(headers["Authorization"].split()[1]).principal
    masters = MasterService(db,identity.clock)
    masters.map_identifier(actor,"cloudtalk","100","2026-01-01",None,"Explicit fixture ID",agent_id=agent)
    masters.assign(actor,agent,"motos","2026-12-15","Synthetic permanent change")
    return db,identity,client,headers,agent,actor


def calls():
    return pd.DataFrame([dict(fecha="14 Dec 2026",hora="08:01:00",duracion="00:01:30",tipo_llamada="Inbound",agente="External label via PA Motos",telefono_contacto="000",agent_external_id="100"),
        dict(fecha="15 Dec 2026",hora="08:02:00",duracion="00:02:00",tipo_llamada="Outbound",agente="External label via PA Autos",telefono_contacto="000",agent_external_id="100")])


def test_primary_unit_on_call_date_overrides_channel_and_preserves_legacy_kpis(environment):
    db,identity,client,headers,agent,actor = setup(environment)
    raw = calls(); now = datetime(2026,12,15,15,tzinfo=timezone.utc)
    cache = CloudTalkCache(db,identity.clock)
    result = cache.persist(raw,[date(2026,12,14),date(2026,12,15)],now,covered_units=["autos","motos"])
    assert result["rows_by_unit"]=={"autos":1,"motos":1}
    assert cache.persist(raw,[date(2026,12,14),date(2026,12,15)],now,covered_units=["autos","motos"])==result
    legacy = construir_resumen_agentes(normalizar_cloudtalk(raw.iloc[:1]))
    payload = cache.read(actor,"autos",date(2026,12,14))
    assert payload["summary"]["entrantes_atendidas"]==int(legacy.entrantes_atendidas.sum())==1
    assert payload["summary"]["duracion_segundos"]==90
    assert cache.read(actor,"motos",date(2026,12,15))["summary"]["salientes_conectadas"]==1
    assert cache.read(actor,"autos",date(2026,12,15))["summary"]["salientes_realizadas"]==0
    assert cache.read(actor,"autos",date(2026,12,13))["available"] is False
    viewer = Principal(99,"viewer",frozenset({"autos"}),agent)
    assert cache.read(viewer,"autos",date(2026,12,14))["rows"]==[]
    with pytest.raises(AccessError): cache.read(viewer,"autos",date(2026,12,14),agents=True)
    with pytest.raises(AccessError): cache.read(viewer,"motos",date(2026,12,15))
    response = client.get(BASE+"/units/autos/cloudtalk?date=2026-12-14",headers=headers)
    assert response.status_code==200 and "External label" not in response.text and "telefono" not in response.text


def test_manual_name_fallback_unknown_identity_never_becomes_unit_zero(environment):
    db,identity,client,headers,agent,actor = setup(environment)
    raw = calls().iloc[:1].drop(columns="agent_external_id")
    cache = CloudTalkCache(db,identity.clock); now = datetime(2026,12,14,15,tzinfo=timezone.utc)
    outcome = cache.persist(raw,[date(2026,12,14)],now,covered_units=["autos","motos"])
    assert outcome["unmapped_identifiers"]==["name:External label"]
    assert cache.read(actor,"autos",date(2026,12,14))["available"] is False
    MasterService(db,identity.clock).map_identifier(actor,"cloudtalk","name:External label","2026-01-01",None,"Explicit name mapping, no auto matching",agent_id=agent)
    cache.persist(raw,[date(2026,12,14)],now+timedelta(minutes=1),covered_units=["autos","motos"])
    assert cache.read(actor,"autos",date(2026,12,14))["summary"]["entrantes_atendidas"]==1
    assert cache.read(actor,"motos",date(2026,12,14))["summary"]["entrantes_atendidas"]==0


def test_failed_observation_preserves_last_valid_and_empty_confirmed_day_is_zero(environment):
    db,identity,client,headers,agent,actor = setup(environment)
    cache = CloudTalkCache(db,identity.clock); now = datetime(2026,12,14,15,tzinfo=timezone.utc)
    raw = calls().iloc[:1]
    cache.persist(raw,[date(2026,12,14)],now,covered_units=["autos","motos"])
    invalid = raw.copy();invalid["fecha"]="Invalid timestamp"
    with pytest.raises(ValueError): cache.persist(invalid,[date(2026,12,14)],now+timedelta(minutes=1),covered_units=["autos","motos"])
    assert cache.read(actor,"autos",date(2026,12,14))["summary"]["entrantes_atendidas"]==1
    empty = pd.DataFrame(columns=RAW_COLUMNS)
    cache.persist(empty,[date(2026,12,14)],now+timedelta(minutes=2),covered_units=["autos","motos"])
    assert cache.read(actor,"autos",date(2026,12,14))["summary"]["entrantes_atendidas"]==0
    with db.connect("autos") as c:
        assert c.execute("SELECT count(*) FROM operational_snapshots WHERE source='cloudtalk'").fetchone()[0]==2

def test_autos_filtered_export_cannot_fabricate_motos_zero(environment):
    db,identity,client,headers,agent,actor = setup(environment)
    cache = CloudTalkCache(db,identity.clock); now = datetime(2026,12,14,15,tzinfo=timezone.utc)
    cache.persist(calls().iloc[:1],[date(2026,12,14)],now,covered_units=["autos"])
    assert cache.read(actor,"motos",date(2026,12,14))["available"] is False
    assert cache.version(actor,"autos",date(2026,12,14))["version"] is not None
    assert cache.version(actor,"motos",date(2026,12,14))["version"] is None
