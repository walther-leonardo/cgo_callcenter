"""Read-only OAuth/schema discovery. No business extraction before sector fields verified."""
import argparse
from contextlib import redirect_stdout,redirect_stderr
from datetime import datetime,timezone
import io
import json
import logging
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

TABLES = ["db_silver.ro_pa_cmos_citas","catalog_lhcl_prod_gp.gp_adv_app_cotizador.cotizacionser_pa","hive_metastore.db_gold.ordenes_unegocio_s4"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--configuration",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--attendance-probe",action="store_true",help="Fixed bounded aggregate sector/category checks, no appointment rows")
    args = parser.parse_args()
    from dotenv import dotenv_values
    from databricks import sql
    keys = {"DATABRICKS_SERVER_HOSTNAME","DATABRICKS_HTTP_PATH"}
    selected = []
    with args.configuration.open(encoding="utf-8-sig") as file:
        for line in file:
            match = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*=",line)
            if match and match[1] in keys: selected.append(line)
    values = dotenv_values(stream=io.StringIO("".join(selected)),interpolate=False)
    if not all(values.get(key) for key in keys):
        print(json.dumps({"status":"BLOCKED","error_code":"endpoint_configuration"})); raise SystemExit(2)
    logging.disable(logging.CRITICAL)
    print("Waiting for Databricks OAuth authentication on the host; only fixed health/schema reads follow.",flush=True)
    started = time.monotonic()
    report = {"status":"NOT TESTED","observed_at":datetime.now(timezone.utc).isoformat(),"tables":{}}
    try:
        # Suppress connector debug/authorization URLs in captured tool output; browser sign-in remains interactive.
        with redirect_stdout(io.StringIO()),redirect_stderr(io.StringIO()):
            with sql.connect(server_hostname=values["DATABRICKS_SERVER_HOSTNAME"],http_path=values["DATABRICKS_HTTP_PATH"],
                auth_type="databricks-oauth",_socket_timeout=30,_retry_stop_after_attempts_count=1,oauth_token_cache_enabled=False) as connection:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT 1 AS connected")
                    if cursor.fetchone()[0]!=1: raise RuntimeError("health")
                    if args.attendance_probe:
                        queries = {
                            "quotations": "SELECT IdSector, `Categoría1` AS category, `Categoría1Descripcion` AS category_description, COUNT(*) AS row_count FROM catalog_lhcl_prod_gp.gp_adv_app_cotizador.cotizacionser_pa WHERE fechaDocumento >= CAST(:start AS DATE) AND fechaDocumento < CAST(:end AS DATE) GROUP BY IdSector, `Categoría1`, `Categoría1Descripcion` ORDER BY row_count DESC LIMIT 201",
                            "orders": "SELECT SECTOR, ORG_VENTAS, COUNT(*) AS row_count FROM hive_metastore.db_gold.ordenes_unegocio_s4 WHERE FECHA_CONTABILIZACION >= CAST(:start AS DATE) AND FECHA_CONTABILIZACION < CAST(:end AS DATE) AND SECTOR IN ('13','14') GROUP BY SECTOR,ORG_VENTAS ORDER BY SECTOR,ORG_VENTAS LIMIT 201",
                        }
                        report["attendance_counts"] = {}
                        for name,query in queries.items():
                            cursor.execute(query,parameters={"start":"2026-11-01","end":"2026-12-14"})
                            columns = [column[0] for column in cursor.description]
                            rows = cursor.fetchmany(201)
                            if len(rows)>200: raise RuntimeError("diagnostic row bound")
                            report["attendance_counts"][name] = [dict(zip(columns,tuple(row))) for row in rows]
                    else:
                        for table in TABLES:
                            cursor.execute("DESCRIBE TABLE " + table)
                            rows = cursor.fetchmany(1000)
                            report["tables"][table] = [{"column":str(r[0]),"type":str(r[1])} for r in rows if r[0] and not str(r[0]).startswith("#")]
        report["status"] = "PASS — Live"
        report["duration_seconds"] = round(time.monotonic()-started,3)
        args.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        print(json.dumps({"status":report["status"],"tables":len(report["tables"]),"duration_seconds":report["duration_seconds"]}))
    except Exception:
        print(json.dumps({"status":"BLOCKED","error_code":"databricks_authentication_or_schema_access"}))
        raise SystemExit(2) from None


if __name__=="__main__": main()
