"""Synthetic reference checks; no V1 storage, browser or remote source is opened."""
from datetime import date

import pandas as pd
import pytest

from matching_efectividad import clasificar_nivel, construir_candidatos
from efectividad_reportes import calcular_comision_agente, calcular_indicadores_periodo
from metricas import clasificar_fecha_programada


@pytest.mark.parametrize("delta,expected", [(-5,None),(-4,3),(-2,3),(-1,2),
    (0,1),(1,2),(3,2),(4,3),(7,3),(8,None)])
def test_matching_boundaries(delta, expected):
    assert clasificar_nivel(delta) == expected


def test_year_boundary_and_plate_isolation():
    citas = pd.DataFrame([dict(id_cita="a", appointment_number=1,
        placa_normalizada="TEST01", fecha_cita=date(2026,12,31),
        fecha_creacion_lima=pd.Timestamp("2026-12-01"), agente="Synthetic", motivos="Preventivo")])
    presencias = pd.DataFrame([
        dict(presencia_id="p", placa_normalizada="TEST01", fecha_visita=date(2027,1,3), fuente="fixture"),
        dict(presencia_id="other", placa_normalizada="OTHER", fecha_visita=date(2026,12,31), fuente="fixture")])
    result = construir_candidatos(citas, presencias)
    assert result.presencia_id.tolist() == ["p"]
    assert result.nivel.tolist() == [2]


@pytest.mark.parametrize("count,factor", [(49,0),(50,50),(59,50),(60,60),(70,70),
    (80,80),(90,90),(95,100),(100,100),(101,101),(150,150),(151,150)])
def test_legacy_commission_tiers(count, factor):
    detail = pd.DataFrame([dict(id_cita=str(i), motivos="Preventivo", persona_creditada="Synthetic",
        fecha_cita="2026-11-12", es_efectiva=True) for i in range(count)])
    result = calcular_comision_agente(detail, 2026, 11, "Synthetic", "FIXTURE",
        {"FIXTURE":{"PREVENTIVO":{11:60},"NO_PREVENTIVO":{11:40}}}, {"FIXTURE":{11:100}})
    assert result["factor_incentivo_pct"] == factor
    assert result["comision"] == factor


def test_missing_policy_is_unavailable():
    result = calcular_comision_agente(pd.DataFrame(), 2026,11,"Synthetic","FIXTURE",{}, {})
    assert result["comision"] is None
    assert result["resultado"] is None


def test_indicator_denominator_is_unique_appointments():
    detail = pd.DataFrame([dict(id_cita="a", es_efectiva=True, nivel="N1"),
                           dict(id_cita="b", es_efectiva=False, nivel=None)])
    assert calcular_indicadores_periodo(detail) == dict(cita_agendada=2,cita_efectiva=1,n1=1,n2=0,n3=0,efectividad_pct=50.0)


@pytest.mark.parametrize("day,expected", [("2026-12-12","PASADO"),("2026-12-13","HOY"),
    ("2026-12-14","MANANA"),("2026-12-15","PASADO_MANANA_O_MAS"),(None,"SIN_FECHA")])
def test_operational_buckets(day, expected):
    assert clasificar_fecha_programada(pd.to_datetime(day), pd.Timestamp("2026-12-13")) == expected
