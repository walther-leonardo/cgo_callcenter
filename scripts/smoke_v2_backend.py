"""Run an isolated loopback HTTP smoke check, then stop the temporary server."""
import json
import os
from pathlib import Path
import platform
import secrets
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import httpx
from cgo_v2.auth import IdentityService
from cgo_v2.storage import DatabaseSet


def main():
    with tempfile.TemporaryDirectory(prefix="cgo-v2-http-") as folder:
        root = Path(folder)
        db = DatabaseSet(root / "instance")
        db.initialize()
        identity = IdentityService(db)
        password = secrets.token_urlsafe(24)
        identity.bootstrap("synthetic",password)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1",0))
            port = probe.getsockname()[1]
        environment = dict(os.environ,CGO_V2_INSTANCE_ROOT=str(db.root))
        started = time.perf_counter()
        with (root / "server.log").open("w",encoding="utf-8") as log:
            process = subprocess.Popen([sys.executable,"-m","uvicorn","cgo_v2.api:from_environment","--factory",
                "--host","127.0.0.1","--port",str(port),"--no-access-log"],cwd=ROOT,env=environment,
                stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                with httpx.Client(base_url=f"http://127.0.0.1:{port}",timeout=2,trust_env=False) as client:
                    while True:
                        try:
                            response = client.get("/api/v2/health")
                            if response.status_code == 200:
                                break
                        except httpx.TransportError:
                            pass
                        if process.poll() is not None or time.perf_counter()-started > 15:
                            raise RuntimeError("Temporary loopback API failed to start; inspect isolated execution permissions")
                        time.sleep(0.05)
                    startup = time.perf_counter()-started
                    response = client.post("/api/v2/auth/login",json={"username":"synthetic","password":password})
                    response.raise_for_status()
                    headers = {"Authorization":"Bearer " + response.json()["access_token"]}
                    assert client.get("/api/v2/units/autos/status",headers=headers).status_code == 403
                    new_password = secrets.token_urlsafe(24)
                    response = client.post("/api/v2/auth/password",headers=headers,
                        json={"current_password":password,"new_password":new_password})
                    assert response.status_code == 204
                    response = client.post("/api/v2/auth/login",json={"username":"synthetic","password":new_password})
                    response.raise_for_status()
                    headers = {"Authorization":"Bearer " + response.json()["access_token"]}
                    durations = []
                    for _ in range(20):
                        start = time.perf_counter()
                        response = client.get("/api/v2/units/autos/status",headers=headers)
                        assert response.status_code == 200 and response.json() == {"sources":[]}
                        durations.append((time.perf_counter()-start)*1000)
                    assert client.get("/api/v2/units/autos/status").status_code == 401
                    assert client.post("/api/v2/auth/logout",headers=headers).status_code == 204
                    assert client.get("/api/v2/auth/me",headers=headers).status_code == 401
                report = {"status":"PASS — Simulated", "transport_status":"PASS — Live", "scope":"Synthetic data over real loopback HTTP", "python":platform.python_version(),
                    "os":platform.platform(),"dataset":"1 synthetic account, empty source cache, three temporary DBs",
                    "startup_seconds":round(startup,4),"authenticated_status_requests":20,
                    "status_latency_ms":{"min":round(min(durations),3),"mean":round(sum(durations)/20,3),"max":round(max(durations),3)},
                    "cpu_memory":"Not measured in this transport check; M7 workload measurements pending",
                    "limitations":"No external integration, frontend/device, real dataset or V1 performance comparison"}
                (ROOT / "docs" / "CGO_V2_BACKEND_SMOKE.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
                print(json.dumps(report,ensure_ascii=False))
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


if __name__ == "__main__":
    main()
