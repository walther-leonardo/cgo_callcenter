from datetime import date, datetime, timedelta, timezone
from contextlib import closing, contextmanager
import json
import sqlite3
from unittest.mock import patch

import pandas as pd
import pytest

import database
import metricas
from procesamiento import MAPEO_COLUMNAS

from cgo_v2.operational import AutosCache, normalize, read_autos_export, parse_export_dates
from cgo_v2.storage import DatabaseSet
from test_api import BASE, environment, ready, login, create_user, TEMP_PASSWORD, NEW_PASSWORD


def appointment(identifier, **changes):
    row = dict(id_cita=identifier,estatus_cita="PROGRAMADA",motivo_visita="Preventivo",
        fecha_programada="2026-12-14",hora_programada="09:00",origen_cita="fixture",
        persona_agenda="Synthetic unknown",fecha_creacion="2026-12-01",nombre="Fixture",
        celular=f"999000{identifier:03d}",asesor_servicio="Synthetic advisor",modelo="Fixture",placa=f"FIX{identifier:03d}",kilometraje=100)
    return {**row,**changes}


def test_excel_datetime_and_serial_headers_preserve_actual_values(tmp_path):
    expected = pd.Timestamp("2026-12-13 14:30:00")
    serial = (expected-pd.Timestamp("1899-12-30"))/pd.Timedelta(days=1)
    for values in ([expected],[serial],[expected,serial]):
        result = parse_export_dates(pd.Series(values))
        assert result.notna().all()
        assert all(abs((value-expected).total_seconds()) < .001 for value in result)
    assert abs((parse_export_dates(pd.Series([serial])).iloc[0]-expected).total_seconds()) < .001
    assert parse_export_dates(pd.Series([expected])).iloc[0] == expected
    raw = appointment(1,fecha_programada=expected,fecha_creacion=pd.Timestamp("2026-12-01 12:15:00"))
    frame = pd.DataFrame([raw]).rename(columns={v:k for k,v in MAPEO_COLUMNAS.items()})
    alternate = tmp_path / "alternate.xlsx"
    frame.rename(columns={"ASESOR DE SERVICIO":"CITA - ASESOR DE SERVICIO"}).to_excel(alternate,index=False)
    normalized = read_autos_export(alternate)
    assert normalized.fecha_programada.iloc[0] == expected.normalize()
    assert normalized.hora_programada.iloc[0] == "14:30"
    assert normalized.fecha_creacion.iloc[0] == pd.Timestamp("2026-12-01 12:15:00")
    ambiguous = frame.assign(**{"CITA - ASESOR DE SERVICIO":"Fixture"})
    ambiguous.to_excel(tmp_path / "ambiguous.xlsx",index=False)
    with pytest.raises(ValueError,match="Ambiguous"):
        read_autos_export(tmp_path / "ambiguous.xlsx")


def test_snapshot_atomicity_idempotence_failure_restart_and_unit_isolation(tmp_path):
    db = DatabaseSet(tmp_path / "instance")
    db.initialize()
    cache = AutosCache(db)
    assert cache.latest()["available"] is False
    now = datetime(2026,12,13,13,tzinfo=timezone.utc)
    initial = pd.DataFrame([appointment(1),appointment(2,estatus_cita="CANCELADA")])
    version = cache.persist(initial,now)
    assert cache.persist(initial,now) == version
    with pytest.raises(ValueError,match="Conflicting"):
        cache.persist(pd.DataFrame([appointment(3)]),now)
    cache.record_failure(now+timedelta(minutes=5),"timeout")
    restarted = AutosCache(DatabaseSet(db.root))
    assert restarted.latest()["summary"]["agenda_actual"] == 1
    assert restarted.latest()["version"] == str(version)
    assert restarted.latest()["state"] == "error"
    broken = pd.DataFrame([appointment(1),appointment(1)])
    with pytest.raises(ValueError,match="unique"):
        restarted.persist(broken,now+timedelta(minutes=10))
    assert restarted.latest()["version"] == str(version)
    with db.connect("motos") as connection:
        assert connection.execute("SELECT count(*) FROM operational_snapshots").fetchone()[0] == 0
    empty = pd.DataFrame(columns=MAPEO_COLUMNAS.values())
    restarted.persist(empty,now+timedelta(minutes=15))
    assert restarted.latest()["available"] is True
    assert restarted.latest()["summary"]["agenda_actual"] == 0
    assert restarted.latest()["state"] == "actualizado"


def test_full_legacy_metric_persistence_parity_on_isolated_fixture(tmp_path):
    db = DatabaseSet(tmp_path / "v2")
    db.initialize()
    cache = AutosCache(db)
    inputs = [pd.DataFrame([appointment(1),appointment(2)]),
        pd.DataFrame([appointment(1,fecha_programada="2026-12-15",hora_programada="10:00"),
                      appointment(2,estatus_cita="CANCELADA"),appointment(3)])]
    @contextmanager
    def reference_connection():
        with closing(sqlite3.connect(tmp_path / "v1-reference.db")) as connection:
            with connection:
                yield connection

    # Patch both imported references and close every temporary connection on Windows.
    with patch.object(database,"get_connection",reference_connection), patch.object(metricas,"get_connection",reference_connection):
        database.inicializar_base()
        for index, raw in enumerate(inputs):
            observed = datetime(2026,12,13,8,index*5,tzinfo=timezone(timedelta(hours=-5)))
            with database.get_connection() as connection:
                cursor = connection.execute("INSERT INTO snapshots(fecha_hora_corte,archivo_origen,cantidad_citas) VALUES (?,?,?)",
                    (observed.replace(tzinfo=None).isoformat(sep=" "),"synthetic",len(raw)))
                snapshot_id = cursor.lastrowid
                columns = list(MAPEO_COLUMNAS.values())
                for row in raw.to_dict("records"):
                    connection.execute("INSERT INTO citas_snapshot(snapshot_id,"+",".join(columns)+") VALUES ("+",".join("?" for _ in range(len(columns)+1))+")",
                        [snapshot_id]+[row[column] for column in columns])
                connection.commit()
            metricas.guardar_analitica_snapshot(snapshot_id)
            cache.persist(raw,observed)
        with database.get_connection() as connection:
            totals = dict(connection.execute("SELECT metrica,valor FROM metricas_snapshot WHERE snapshot_id=? AND dimension='TOTAL' AND segmento='TOTAL'",(snapshot_id,)))
    summary = cache.latest()["summary"]
    assert totals["AGENDA_ACTUAL"] == summary["agenda_actual"] == 2
    assert totals["NUEVAS_ULTIMO_CORTE"] == summary["ultimo_corte"]["nuevas"] == 1
    assert totals["DESAPARECIDAS_ULTIMO_CORTE"] == summary["ultimo_corte"]["desaparecidas"] == 1
    assert totals["CAMBIOS_ESTADO_ULTIMO_CORTE"] == summary["ultimo_corte"]["cambios_estado"] == 1
    assert totals["REPROGRAMACIONES_ULTIMO_CORTE"] == summary["ultimo_corte"]["reprogramaciones"] == 1
    assert totals["NUEVAS_DESDE_INICIO_DIA"] == summary["nuevas_desde_inicio_dia"]["total"] == 1


def test_deduplication_priority_missing_keys_and_cancellation(tmp_path):
    db = DatabaseSet(tmp_path / "instance")
    db.initialize()
    cache = AutosCache(db)
    common = dict(placa="FIX123",celular="999000123",persona_agenda="Workshop")
    raw = pd.DataFrame([appointment(1,**common),appointment(3,**common),
        appointment(2,**{**common,"persona_agenda":"Rocio Miranda Ausejo"}),
        appointment(4,estatus_cita="CANCELADA"),appointment(5,placa=""),appointment(6,placa="")])
    cache.persist(raw,datetime(2026,12,13,8,tzinfo=timezone(timedelta(hours=-5))))
    assert cache.latest()["summary"]["agenda_actual"] == 3
    assert cache.latest()["summary"]["agenda_buckets"]["MANANA"] == 3
    # Report survives JSON/cache roundtrip and preserves full MultiIndex contracts.
    table = cache.table(date(2026,12,14),"channels")
    assert table["available"] is True
    assert any("Rocio" in str(column) for column in table["columns"])
    assert table["rows"]


def test_retention_protects_previous_successful_day_after_long_closure(tmp_path):
    db = DatabaseSet(tmp_path / "instance")
    db.initialize()
    cache = AutosCache(db)
    raw = pd.DataFrame([appointment(1)])
    for day in (1,2,3,20):
        cache.persist(raw,datetime(2026,12,day,13,tzinfo=timezone.utc))
    assert cache.cleanup(date(2027,1,20),7) == 2
    with db.connect("autos") as connection:
        assert [r[0] for r in connection.execute("SELECT business_date FROM operational_snapshots ORDER BY business_date")] == ["2026-12-03","2026-12-20"]


def test_previous_day_trend_uses_prior_cutoff_without_lookahead(tmp_path):
    db = DatabaseSet(tmp_path / "instance")
    db.initialize()
    cache = AutosCache(db)
    tz = timezone(timedelta(hours=-5))
    cache.persist(pd.DataFrame([appointment(1)]),datetime(2026,12,10,8,tzinfo=tz))
    cache.persist(pd.DataFrame([appointment(1),appointment(2)]),datetime(2026,12,10,9,tzinfo=tz))
    cache.persist(pd.DataFrame([appointment(1)]),datetime(2026,12,13,8,30,tzinfo=tz))
    trend = cache.trend()
    assert trend["previous_day"] == "2026-12-10"
    assert trend["comparison"]["previous"] == 0
    assert trend["comparison"]["reference_observed_at"].endswith("13:00:00+00:00")


def test_operational_api_etag_viewer_table_denial_tv_and_failure_state(environment):
    db, identity, client, now = environment
    headers = ready(client)
    assert client.get(BASE + "/units/autos/operational",headers=headers).json()["summary"] is None
    cache = AutosCache(db)
    cache.persist(pd.DataFrame([appointment(1)]),datetime(2026,12,13,13,tzinfo=timezone.utc))
    response = client.get(BASE + "/units/autos/operational",headers=headers)
    assert response.status_code == 200
    assert "Fixture" not in response.text and "999000001" not in response.text
    assert client.get(BASE + "/units/autos/operational",headers={**headers,"If-None-Match":response.headers["etag"]}).status_code == 304
    cache.record_failure(datetime(2026,12,13,13,5,tzinfo=timezone.utc),"timeout")
    assert client.get(BASE + "/units/autos/operational",headers={**headers,"If-None-Match":response.headers["etag"]}).status_code == 200
    assert client.get(BASE + "/units/autos/operational",headers=headers).json()["summary"]["agenda_actual"] == 1
    report = client.get(BASE + "/units/autos/reports/services?date=2026-12-14",headers=headers)
    assert report.status_code == 200, report.text
    agent = client.post(BASE + "/agents",headers=headers,json={"display_name":"Fixture","primary_unit":"autos"}).json()["id"]
    create_user(client,headers,"viewer","viewer",["autos"],agent)
    viewer = login(client,"viewer")
    client.post(BASE + "/auth/password",headers=viewer,json={"current_password":TEMP_PASSWORD,"new_password":NEW_PASSWORD})
    viewer = login(client,"viewer",NEW_PASSWORD)
    assert client.get(BASE + "/units/autos/operational",headers=viewer).status_code == 200
    assert client.get(BASE + "/units/autos/reports/channels?date=2026-12-14",headers=viewer).status_code == 403
    device = client.post(BASE + "/tv/devices",headers=headers,json={"label":"Fixture","unit":"autos"}).json()
    tv = {"Authorization":"Bearer " + device["device_token"]}
    assert client.get(BASE + "/tv/units/autos/operational",headers=tv).json()["summary"]["agenda_actual"] == 1
    assert client.get(BASE + "/units/autos/reports/services?date=2026-12-14",headers=tv).status_code == 401
