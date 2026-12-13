"""Read an authorized export, compare pure V1 business outputs, retain aggregates only."""
import argparse
from contextlib import redirect_stdout, closing, contextmanager
from datetime import date, datetime, time
import hashlib
import io
import json
from pathlib import Path
import sys
import sqlite3
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import pandas as pd
import database
import metricas
from procesamiento import MAPEO_COLUMNAS
from reportes import construir_reporte_servicios, construir_reporte_canal_agenda
from cgo_v2.operational import AutosCache, LIMA, read_autos_export, serialize, deserialize
from cgo_v2.storage import DatabaseSet


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file",type=Path,required=True)
    parser.add_argument("--reference-date",type=date.fromisoformat,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    raw = read_autos_export(args.file)
    observed = datetime.combine(args.reference_date,time(12),tzinfo=LIMA)
    with tempfile.TemporaryDirectory(prefix="cgo-v2-export-check-") as folder:
        root = Path(folder)
        db = DatabaseSet(root / "v2")
        db.initialize()
        cache = AutosCache(db)
        cache.persist(raw,observed)
        normalized = deserialize(serialize(raw))
        columns = list(MAPEO_COLUMNAS.values())
        # All legacy writes target this temporary synthetic reference instance.
        @contextmanager
        def reference_connection():
            with closing(sqlite3.connect(root / "reference.db")) as connection:
                with connection:
                    yield connection

        with patch.object(database,"get_connection",reference_connection), patch.object(metricas,"get_connection",reference_connection), redirect_stdout(io.StringIO()):
            database.inicializar_base()
            with database.get_connection() as connection:
                cursor = connection.execute("INSERT INTO snapshots(fecha_hora_corte,archivo_origen,cantidad_citas) VALUES (?,?,?)",
                    (observed.replace(tzinfo=None).isoformat(sep=" "),"authorized-export-validation",len(raw)))
                snapshot_id = cursor.lastrowid
                for row in json.loads(serialize(normalized)):
                    connection.execute("INSERT INTO citas_snapshot(snapshot_id,"+",".join(columns)+") VALUES ("+",".join("?" for _ in range(len(columns)+1))+")",
                        [snapshot_id]+[row[column] for column in columns])
                connection.commit()
            metricas.guardar_analitica_snapshot(snapshot_id)
            with database.get_connection() as connection:
                reference_total = connection.execute("SELECT valor FROM metricas_snapshot WHERE snapshot_id=? AND metrica='AGENDA_ACTUAL' AND dimension='TOTAL' AND segmento='TOTAL'",(snapshot_id,)).fetchone()[0]
        summary = cache.latest()["summary"]
        assert summary["agenda_actual"] == reference_total
        tables = {}
        active = metricas.construir_vista_operativa_citas(normalized)
        samples = {args.reference_date}
        for _,group in active.groupby(active.fecha_programada.dt.strftime("%Y-%m")):
            samples.add(group.fecha_programada.min().date())
        for sample in sorted(samples):
            tables[sample.isoformat()] = {}
            for kind,builder in (("services",construir_reporte_servicios),("channels",construir_reporte_canal_agenda)):
                table = builder(active,sample)
                expected = json.loads(table.to_json(orient="split",date_format="iso",force_ascii=False))
                actual = cache.table(sample,kind)
                assert actual["columns"] == expected["columns"] and actual["rows"] == expected["data"]
                tables[sample.isoformat()][kind] = {"rows":len(actual["rows"]),"columns":len(actual["columns"]),"parity":True}
        result = {"status":"PASS — Live","scope":"Authorized Excel read / isolated business-output parity",
            "source_filename":args.file.name,"sha256":hashlib.sha256(args.file.read_bytes()).hexdigest(),
            "raw_rows":len(raw),"scheduled_min":str(raw.fecha_programada.min()),"scheduled_max":str(raw.fecha_programada.max()),
            "created_min":str(raw.fecha_creacion.min()),"created_max":str(raw.fecha_creacion.max()),
            "missing_scheduled":int(raw.fecha_programada.isna().sum()),"missing_created":int(raw.fecha_creacion.isna().sum()),
            "scheduled_month_counts":raw.fecha_programada.dt.strftime("%Y-%m").value_counts().sort_index().to_dict(),
            "source_status_counts":raw.estatus_cita.value_counts().to_dict(),"operational_after_cancellation_dedup":summary["agenda_actual"],
            "aggregate_parity":True,"tables":tables,"reference_date":args.reference_date.isoformat(),
            "observation_timestamp":"Synthetic noon for comparison only; actual export observation time unknown",
            "compatibility_fixes":["Observed alternate advisor header accepted in V2 only","Excel datetime values preserved before numeric serial conversion"],
            "limitations":"Not source completeness or browser collection acceptance; no attendance/commission validation; no permanent source cache populated"}
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False))


if __name__ == "__main__":
    main()
