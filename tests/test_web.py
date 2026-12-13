from fastapi.testclient import TestClient
from cgo_v2.api import create_app
from cgo_v2.web import mount_frontend
from cgo_v2.storage import DatabaseSet


def test_compiled_frontend_same_origin_never_serves_secrets_or_unknown_api(tmp_path):
    db = DatabaseSet(tmp_path / "instance"); db.initialize()
    build = tmp_path / "web"; build.mkdir()
    (build / "index.html").write_text("<html>CGO</html>")
    (build / "flutter_bootstrap.js").write_text("// public bootstrap")
    (build / ".env.tidb-readonly").write_text("secret-fixture")
    (build / "private.pem").write_text("secret-fixture")
    app = create_app(db.root); mount_frontend(app,build)
    client = TestClient(app)
    assert client.get("/").status_code==200
    assert client.get("/api/v2/health").json()["service"]=="cgo-v2"
    for path in ("/.env.tidb-readonly","/private.pem","/api/v2/arbitrary","/../private.pem"):
        response = client.get(path)
        assert response.status_code==404
        assert "secret-fixture" not in response.text
