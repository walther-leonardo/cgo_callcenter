"""Real ASGI requests against synthetic, isolated temporary SQLite sets."""
import json

import pytest
from fastapi.testclient import TestClient

from cgo_v2.api import create_app
from cgo_v2.auth import AccessError, IdentityService
from cgo_v2.storage import DatabaseSet

TEMP_PASSWORD = "Synthetic-initial-2026"
NEW_PASSWORD = "Synthetic-changed-2026"
BASE = "/api/v2"


@pytest.fixture
def environment(tmp_path):
    databases = DatabaseSet(tmp_path / "isolated")
    databases.initialize()
    now = [1_800_000_000]
    identity = IdentityService(databases, clock=lambda: now[0], session_seconds=3600)
    identity.bootstrap("walther", TEMP_PASSWORD)
    client = TestClient(create_app(databases.root, identity=identity))
    return databases, identity, client, now


def login(client, username="walther", password=TEMP_PASSWORD):
    response = client.post(BASE + "/auth/login", json={"username":username,"password":password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def ready(client):
    headers = login(client)
    assert client.post(BASE + "/auth/password", headers=headers,
        json={"current_password":TEMP_PASSWORD,"new_password":NEW_PASSWORD}).status_code == 204
    assert client.get(BASE + "/auth/me", headers=headers).status_code == 401
    return login(client, password=NEW_PASSWORD)


def create_user(client, headers, name, role, units, agent_id=None):
    return client.post(BASE + "/users", headers=headers, json={"username":name,"password":TEMP_PASSWORD,
        "role":role,"units":units,"agent_id":agent_id})


def test_first_change_expiry_logout_and_no_token_at_rest(environment):
    databases, identity, client, now = environment
    headers = login(client)
    assert client.get(BASE + "/auth/me", headers=headers).json()["must_change_password"] is True
    assert client.get(BASE + "/units/autos/status", headers=headers).status_code == 403
    headers = ready(client)
    token = headers["Authorization"].split()[1]
    with databases.connect("config") as connection:
        assert token not in str(connection.execute("SELECT * FROM sessions").fetchall())
        assert connection.execute("SELECT password_hash FROM users").fetchone()[0].startswith("$argon2id$")
    assert client.get(BASE + "/units/autos/status", headers=headers).json() == {"sources":[]}
    now[0] += 3601
    assert client.get(BASE + "/auth/me", headers=headers).status_code == 401
    headers = login(client, password=NEW_PASSWORD)
    assert client.post(BASE + "/auth/logout", headers=headers).status_code == 204
    assert client.get(BASE + "/auth/me", headers=headers).status_code == 401
    with pytest.raises(AccessError):
        identity.bootstrap("another", TEMP_PASSWORD)


def test_throttle_persists_across_service_restart(environment):
    databases, identity, client, now = environment
    for i in range(5):
        assert client.post(BASE + "/auth/login", json={"username":"walther","password":"wrong"}).status_code == 401
    restarted = TestClient(create_app(databases.root, identity=IdentityService(databases, clock=lambda:now[0])))
    response = restarted.post(BASE + "/auth/login", json={"username":"walther","password":TEMP_PASSWORD})
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) == 900
    now[0] += 901
    assert restarted.post(BASE + "/auth/login", json={"username":"walther","password":TEMP_PASSWORD}).status_code == 200


def test_admin_cannot_escalate_or_reset_broader_user(environment):
    databases, identity, client, now = environment
    super_headers = ready(client)
    assert create_user(client, super_headers, "admin", "admin", ["autos"]).status_code == 201
    assert create_user(client, super_headers, "broad", "supervisor", ["autos","motos"]).status_code == 201
    headers = login(client, "admin")
    client.post(BASE + "/auth/password", headers=headers, json={"current_password":TEMP_PASSWORD,"new_password":NEW_PASSWORD})
    headers = login(client, "admin", NEW_PASSWORD)
    assert create_user(client, headers, "escalation", "superadmin", ["autos"]).status_code == 403
    assert create_user(client, headers, "admin2", "admin", ["autos"]).status_code == 403
    assert create_user(client, headers, "wrongunit", "supervisor", ["motos"]).status_code == 403
    created = create_user(client, headers, "supervisor", "supervisor", ["autos"])
    assert created.status_code == 201
    assert client.post(BASE + "/users/1/reset-password", headers=headers,json={"password":TEMP_PASSWORD}).status_code == 403
    assert client.post(BASE + "/users/3/reset-password", headers=headers,json={"password":TEMP_PASSWORD}).status_code == 403
    assert client.get(BASE + "/units/motos/settings", headers=headers).status_code == 403
    assert client.get(BASE + "/units/autos/integrations", headers=headers).status_code == 403


def test_viewer_binding_unit_and_api_boundary(environment):
    databases, identity, client, now = environment
    super_headers = ready(client)
    agent = client.post(BASE + "/agents", headers=super_headers,json={"display_name":"Fixture","primary_unit":"autos"}).json()["id"]
    assert create_user(client, super_headers,"unbound","viewer",["autos"]).status_code == 422
    assert create_user(client, super_headers,"invalid","viewer",["motos"],agent).status_code == 422
    response = create_user(client, super_headers,"viewer","viewer",["autos"],agent)
    assert response.status_code == 201
    headers = login(client, "viewer")
    client.post(BASE + "/auth/password",headers=headers,json={"current_password":TEMP_PASSWORD,"new_password":NEW_PASSWORD})
    headers = login(client,"viewer",NEW_PASSWORD)
    assert client.get(BASE + "/units/autos/status",headers=headers).status_code == 200
    for path in ("/units/motos/status","/units/autos/settings","/units/autos/integrations"):
        assert client.get(BASE + path,headers=headers).status_code == 403
    assert create_user(client,headers,"bad","supervisor",["autos"]).status_code == 403
    # Individual and export routes are not exposed until their data contract is implemented.
    assert client.get(BASE + "/units/autos/exports",headers=headers).status_code == 404


def test_settings_are_validated_audited_and_unit_isolated(environment):
    databases, identity, client, now = environment
    headers = ready(client)
    initial = client.get(BASE + "/units/autos/settings",headers=headers).json()
    assert initial["appointment_schedule"]["value"]["weekdays"] == {"start":"08:00","intensive":"17:00","end":"19:00"}
    assert initial["polling"]["value"]["operational"] == 60
    assert client.put(BASE + "/units/autos/settings/polling",headers=headers,
        json={"value":{"operational":120},"reason":"Prueba"}).status_code == 200
    assert client.get(BASE + "/units/motos/settings",headers=headers).json()["polling"]["value"]["operational"] == 60
    for name,value in [("secret",{}),("polling",{"token":"secret"}),("polling",{"tv":True}),
        ("retention",{"operational_days":0}),("appointment_schedule",{"weekdays":{"start":"19:00","intensive":"17:00","end":"08:00"}})]:
        assert client.put(BASE + f"/units/autos/settings/{name}",headers=headers,json={"value":value,"reason":"fixture"}).status_code == 422
    with databases.connect("config") as connection:
        row = connection.execute("SELECT before_json,after_json FROM audit_events WHERE action='setting_changed'").fetchone()
        assert row[0] is None
        assert json.loads(row[1])["reason"] == "Prueba"


def test_reset_revokes_sessions_and_forces_new_change(environment):
    databases, identity, client, now = environment
    headers = ready(client)
    user = create_user(client, headers,"supervisor","supervisor",["autos"]).json()["id"]
    other = login(client,"supervisor")
    assert client.post(BASE + f"/users/{user}/reset-password",headers=headers,json={"password":NEW_PASSWORD}).status_code == 204
    assert client.get(BASE + "/auth/me",headers=other).status_code == 401
    other = login(client,"supervisor",NEW_PASSWORD)
    assert client.get(BASE + "/auth/me",headers=other).json()["must_change_password"] is True


def test_no_password_or_internal_details_in_validation_or_audit(environment):
    databases, identity, client, now = environment
    response = client.post(BASE + "/auth/login",json={"username":"walther","password":TEMP_PASSWORD,"role":"superadmin"})
    assert response.status_code == 422
    assert TEMP_PASSWORD not in response.text
    assert client.get(BASE + "/units/autos/status").status_code == 401
    headers = ready(client)
    assert client.get(BASE + "/health").headers["cache-control"] == "no-store"
    with databases.connect("config") as connection:
        audits = str(connection.execute("SELECT * FROM audit_events").fetchall())
        assert TEMP_PASSWORD not in audits and NEW_PASSWORD not in audits and "$argon2" not in audits
        connection.execute("UPDATE users SET active=0 WHERE id=1")
        connection.commit()
    assert client.get(BASE + "/auth/me",headers=headers).status_code == 401


def test_source_failures_do_not_leak_technical_details(environment):
    databases, identity, client, now = environment
    headers = ready(client)
    with databases.connect("autos") as connection:
        connection.execute("INSERT INTO source_status(source,state,error_code,checkpoint) VALUES (?,?,?,?)",
                           ("fixture","error","fixture_code","private-checkpoint"))
        connection.commit()
    result = client.get(BASE + "/units/autos/status",headers=headers)
    assert "private-checkpoint" not in result.text and "fixture_code" not in result.text
    assert client.get(BASE + "/units/autos/integrations",headers=headers).json()["sources"][0]["error_code"] == "fixture_code"
    for verb in ("run","restart","pause","resume"):
        assert client.post(BASE + f"/units/autos/integrations/{verb}",headers=headers).status_code == 404
