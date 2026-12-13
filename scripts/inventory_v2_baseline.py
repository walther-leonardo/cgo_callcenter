"""Extract static V1 UI/table contracts without importing or running production."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["app.py", "pages/2_Efectividad.py", "procesamiento.py", "clasificaciones.py",
         "metricas.py", "reportes.py", "agenda_dia.py", "cloudtalk_dashboard.py",
         "metricas_cloudtalk.py", "matching_efectividad.py", "efectividad_reportes.py",
         "actualizador_cloudtalk.py", "extraer_cloudtalk.py", "database.py",
         "scripts/diagnostico_efectividad_databricks.py"]


def extract(path):
    source = path.read_text(encoding="utf-8-sig")
    tree = ast.parse(source)
    functions, ui, columns, metrics = [], [], [], []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append({"name": node.name, "line": node.lineno,
                              "signature": ast.unparse(node.args)})
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in {"tabs", "selectbox", "multiselect", "radio", "checkbox",
                                  "metric", "dataframe", "plotly_chart", "download_button"}:
                ui.append({"line": node.lineno, "call": ast.unparse(node)})
        if isinstance(node, ast.Assign):
            targets = [ast.unparse(t) for t in node.targets]
            if any("columna" in t.lower() or t == "MAPEO_COLUMNAS" for t in targets):
                if isinstance(node.value, (ast.List, ast.Tuple, ast.Dict)):
                    columns.append({"line": node.lineno, "names": targets,
                                    "expression": ast.unparse(node.value)})
        if isinstance(node, ast.keyword) and node.arg in {"metrica", "nombre_metrica"}:
            if isinstance(node.value, ast.Constant):
                metrics.append(node.value.value)
    return {"sha256": hashlib.sha256(source.encode()).hexdigest(),
            "functions": sorted(functions, key=lambda x: x["line"]),
            "ui": sorted(ui, key=lambda x: x["line"]),
            "column_contracts": sorted(columns, key=lambda x: x["line"]),
            "metric_names": sorted(set(metrics))}


if __name__ == "__main__":
    result = {name: extract(ROOT / name) for name in FILES}
    output = ROOT / "docs" / "CGO_V2_BASELINE_INVENTORY.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Inventoried {len(result)} production source files; no imports or source connections.")
