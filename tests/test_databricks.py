from datetime import date
import pytest
from cgo_v2.databricks import AttendanceReader, CONTRACTS, QUOTATIONS, ORDERS
from cgo_v2.tidb import CollectorError


class Cursor:
    def __init__(self, kind, rows):
        self.description = [(name,) for name in CONTRACTS[kind][1]]
        self.rows, self.calls = rows, []
    def __enter__(self): return self
    def __exit__(self, *_): pass
    def execute(self, query, parameters): self.calls.append((query, parameters))
    def fetchmany(self, count):
        page, self.rows = self.rows[:count], self.rows[count:]
        return page
    def cursor(self): return self


@pytest.mark.parametrize("unit,category,sector", [("autos",358,"13"),("motos",359,"14")])
def test_distinct_verified_category_and_sector_predicates(unit,category,sector):
    start,end = date(2026,11,1),date(2026,12,1)
    quotations = Cursor("quotations",[("FIX-001","Q1",start,category)])
    result = AttendanceReader(quotations).read("quotations",unit,start,end)
    assert quotations.calls==[(QUOTATIONS,{"start":"2026-11-01","end":"2026-12-01","category":category})]
    assert list(result.columns)==["Placa","NumeroDocumento","FechaDocumento"]
    assert "IdSector" not in QUOTATIONS
    orders = Cursor("orders",[("O1",start,"FIX001",sector)])
    AttendanceReader(orders).read("orders",unit,start,end)
    assert orders.calls[0][0]==ORDERS and orders.calls[0][1]["sector"]==sector
    assert "STATUS_CANCELACION_ORDEN" in ORDERS and "PA22" in ORDERS


@pytest.mark.parametrize("case",["unit","date","rows","schema","bounds"])
def test_fail_closed_before_cache_or_unbounded_read(case):
    start,end = date(2026,11,1),date(2026,12,1)
    cursor = Cursor("quotations",[("FIX001","Q1",start,358)])
    if case=="unit": cursor.rows[0] = ("FIX001","Q1",start,359)
    if case=="date": cursor.rows[0] = ("FIX001","Q1",date(2026,10,31),358)
    if case=="rows": cursor.rows *= 2
    if case=="schema": cursor.description = [("unexpected",)]
    if case=="bounds": end = date(2027,1,1)
    with pytest.raises(CollectorError): AttendanceReader(cursor,max_rows=1,page_size=1).read("quotations","autos",start,end)
    if case=="bounds": assert cursor.calls==[]


def test_consolidation_preserves_legacy_presence_identity_without_v1_io(monkeypatch):
    from scripts.diagnostico_efectividad_databricks import construir_presencias,consolidar_cotizaciones,consolidar_ordenes
    import pandas as pd
    start,end = date(2026,11,1),date(2026,12,1)
    quotes = [("FIX-001","Q1",start,359),("FIX001","Q2",start,359)]
    orders = [("O1",start,"FIX001","14")]
    class Connection:
        def __init__(self): self.cursors = iter([Cursor("quotations",quotes),Cursor("orders",orders)])
        def cursor(self): return next(self.cursors)
    actual = AttendanceReader(Connection()).presences("motos",start,end)
    expected = construir_presencias(consolidar_cotizaciones(pd.DataFrame(quotes,columns=CONTRACTS["quotations"][1]))[0],
        consolidar_ordenes(pd.DataFrame(orders,columns=CONTRACTS["orders"][1]))[0])
    pd.testing.assert_frame_equal(actual,expected)
    assert len(actual)==1 and actual.iloc[0].tiene_orden and actual.iloc[0].tiene_cotizacion
