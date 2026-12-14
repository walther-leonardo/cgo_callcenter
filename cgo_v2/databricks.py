"""Bounded read contracts using the verified, distinct quotation and SAP unit fields.

No connection at import, arbitrary SQL API, token configuration or source writes.
The caller owns an authenticated SQL connection; a failed read publishes no cache.
"""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from .tidb import CollectorError


QUOTATIONS = """SELECT Placa, NumeroDocumento, fechaDocumento AS FechaDocumento,
    `Categoría1` AS source_category
    FROM catalog_lhcl_prod_gp.gp_adv_app_cotizador.cotizacionser_pa
    WHERE `Categoría1` = :category AND fechaDocumento >= CAST(:start AS DATE)
    AND fechaDocumento < CAST(:end AS DATE)"""
ORDERS = """SELECT ID_OPERACION, FECHA_CONTABILIZACION, PLACA, SECTOR AS source_sector
    FROM hive_metastore.db_gold.ordenes_unegocio_s4
    WHERE ORG_VENTAS = 'PA22' AND SECTOR = :sector
    AND FECHA_CONTABILIZACION >= CAST(:start AS DATE)
    AND FECHA_CONTABILIZACION < CAST(:end AS DATE)
    AND COALESCE(UPPER(TRIM(STATUS_CANCELACION_ORDEN)), '') <> 'X'"""

# Category labels were verified in the saved 2026-12-13 aggregate probe.
# IdSector 66–69 is intentionally never used to infer a unit.
UNIT_FILTERS = {"autos": (358, "13"), "motos": (359, "14")}
CONTRACTS = {
    "quotations": (QUOTATIONS, ["Placa", "NumeroDocumento", "FechaDocumento", "source_category"]),
    "orders": (ORDERS, ["ID_OPERACION", "FECHA_CONTABILIZACION", "PLACA", "source_sector"]),
}

APPOINTMENT_FIELDS=['Key_merge','appointmentNumber','workshop_id','licensePlate','mobile','userWhoSchedule','appointmentOrigin','creationDate','startDate','status','isDeleted','description','detalle_description']
TIMEZONE_QUERY='SELECT current_timezone() AS source_timezone'


class AppointmentReader:
    """Autos source rows only; supplied workshop IDs must come from manual masters."""
    def __init__(self,connection,workshop_ids,*,max_rows=100000,page_size=500):
        if (not workshop_ids or len(workshop_ids)>20 or len(set(workshop_ids))!=len(workshop_ids)
            or any(not isinstance(value,str) or not value or len(value)>200 for value in workshop_ids)
            or type(max_rows) is not int or not 1<=max_rows<=100000 or type(page_size) is not int or not 1<=page_size<=1000):
            raise CollectorError('databricks_appointment_bounds')
        self.connection,self.workshops,self.max_rows,self.page_size=connection,tuple(workshop_ids),max_rows,page_size
        self.timezone_verified=False

    def read(self,start,end):
        if type(start) is not date or type(end) is not date or not 0<(end-start).days<=31:
            raise CollectorError('databricks_read_bounds')
        parameters={f'workshop{i}':value for i,value in enumerate(self.workshops)}
        for key,day in [('start_utc',start),('end_utc',end)]:
            parameters[key]=datetime.combine(day,time.min,ZoneInfo('America/Lima')).astimezone(timezone.utc).isoformat()
        query=('SELECT '+','.join(APPOINTMENT_FIELDS)+' FROM db_silver.ro_pa_cmos_citas WHERE workshop_id IN ('+
            ','.join(':workshop'+str(i) for i in range(len(self.workshops)))+') AND CAST(startDate AS TIMESTAMP)>=CAST(:start_utc AS TIMESTAMP) AND CAST(startDate AS TIMESTAMP)<CAST(:end_utc AS TIMESTAMP)')
        records=[]
        try:
            with self.connection.cursor() as cursor:
                if not self.timezone_verified:
                    cursor.execute(TIMEZONE_QUERY)
                    if cursor.fetchone()[0] not in {'UTC','Etc/UTC','GMT'}: raise CollectorError('databricks_timezone_contract')
                    self.timezone_verified=True
                cursor.execute(query,parameters=parameters)
                if [field[0] for field in cursor.description]!=APPOINTMENT_FIELDS: raise CollectorError('databricks_schema')
                while True:
                    page=cursor.fetchmany(self.page_size)
                    if not page:break
                    if len(page)>self.page_size or len(records)+len(page)>self.max_rows: raise CollectorError('databricks_row_bound')
                    for row in page:
                        record=dict(zip(APPOINTMENT_FIELDS,tuple(row)))
                        scheduled=pd.to_datetime(record['startDate'],errors='coerce',utc=True)
                        if (record['workshop_id'] not in self.workshops or pd.isna(scheduled)
                            or not start<=scheduled.tz_convert('America/Lima').date()<end):
                            raise CollectorError('databricks_appointment_contract')
                        records.append(record)
        except CollectorError:raise
        except Exception:raise CollectorError('databricks_connection',True) from None
        return pd.DataFrame.from_records(records,columns=APPOINTMENT_FIELDS)


class AttendanceReader:
    def __init__(self, connection, *, max_rows=100000, page_size=500):
        if type(max_rows) is not int or not 1 <= max_rows <= 100000 or type(page_size) is not int or not 1 <= page_size <= 1000:
            raise ValueError("Invalid read bounds")
        self.connection, self.max_rows, self.page_size = connection, max_rows, page_size

    def read(self, kind, unit, start, end):
        if (kind not in CONTRACTS or unit not in UNIT_FILTERS or type(start) is not date
            or type(end) is not date or not timedelta(0) < end-start <= timedelta(days=31)):
            raise CollectorError("databricks_read_bounds")
        category, sector = UNIT_FILTERS[unit]
        query, columns = CONTRACTS[kind]
        parameters = {"start": start.isoformat(), "end": end.isoformat(),
                      **({"category": category} if kind == "quotations" else {"sector": sector})}
        records = []
        try:
            with self.connection.cursor() as cursor:
                cursor.execute(query, parameters=parameters)
                if [field[0] for field in cursor.description] != columns:
                    raise CollectorError("databricks_schema")
                while True:
                    page = cursor.fetchmany(self.page_size)
                    if not page:
                        break
                    if len(page) > self.page_size or len(records)+len(page) > self.max_rows:
                        raise CollectorError("databricks_row_bound")
                    for row in page:
                        record = dict(zip(columns, tuple(row)))
                        value = record["source_category" if kind == "quotations" else "source_sector"]
                        if value != (category if kind == "quotations" else sector):
                            raise CollectorError("databricks_unit_contract")
                        day = pd.to_datetime(record["FechaDocumento" if kind == "quotations" else "FECHA_CONTABILIZACION"], errors="coerce")
                        if pd.isna(day) or not start <= day.date() < end:
                            raise CollectorError("databricks_date_contract")
                        records.append(record)
        except CollectorError:
            raise
        except Exception:
            # Connector errors can contain SQL data or OAuth details. Never echo them.
            raise CollectorError("databricks_connection", True) from None
        return pd.DataFrame.from_records(records, columns=columns).drop(columns=columns[-1])

    def presences(self, unit, start, end):
        # Pure legacy normalization/plate+date consolidation; these functions do not
        # initialize/open a V1 database or invoke the legacy interactive collector.
        from scripts.diagnostico_efectividad_databricks import (
            consolidar_cotizaciones, consolidar_ordenes, construir_presencias,
        )
        quotations = self.read("quotations", unit, start, end)
        orders = self.read("orders", unit, start, end)
        return construir_presencias(consolidar_cotizaciones(quotations)[0], consolidar_ordenes(orders)[0])
