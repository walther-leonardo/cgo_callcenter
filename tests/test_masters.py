import json

from cgo_v2.masters import MasterService
from test_api import BASE, environment, ready, login, create_user, TEMP_PASSWORD, NEW_PASSWORD


def test_effective_assignment_and_manual_mapping_history(environment):
    db, identity, client, now = environment
    headers = ready(client)
    agent = client.post(BASE + "/agents",headers=headers,json={"display_name":"Fixture","primary_unit":"autos",
        "authorized_units":["autos","motos"],"effective_from":"2026-01-01"}).json()["id"]
    masters = MasterService(db,identity.clock)
    assert masters.primary_unit(agent,"2025-12-31") is None
    assert masters.primary_unit(agent,"2026-06-30") == "autos"
    payload = {"unit":"motos","effective_from":"2026-07-01","reason":"Permanent transfer"}
    assert client.post(BASE + f"/agents/{agent}/assignments",headers=headers,json=payload).status_code == 201
    assert client.post(BASE + f"/agents/{agent}/assignments",headers=headers,json=payload).status_code == 409
    assert masters.primary_unit(agent,"2026-06-30") == "autos"
    assert masters.primary_unit(agent,"2026-07-01") == "motos"
    mapping = dict(source="cloudtalk",external_id="fixture-id",agent_id=agent,effective_from="2026-01-01",reason="Manual")
    response = client.post(BASE + "/mappings",headers=headers,json=mapping)
    assert response.status_code == 201
    assert client.post(BASE + "/mappings",headers=headers,json=mapping).status_code == 409
    assert masters.resolve("cloudtalk","fixture-id","2026-12-01","agent") == agent
    assert masters.resolve("cloudtalk","unmapped","2026-12-01","agent") is None
    assert masters.resolve("cloudtalk","fixture-id","2025-12-31","agent") is None
    mapping_id = response.json()["id"]
    assert client.put(BASE + f"/mappings/{mapping_id}/end",headers=headers,
        json={"effective_to":"2026-07-01","reason":"End old mapping"}).status_code == 204
    assert masters.resolve("cloudtalk","fixture-id","2026-07-01","agent") is None
    mapping["effective_from"] = "2026-07-01"
    assert client.post(BASE + "/mappings",headers=headers,json=mapping).status_code == 201
    assert masters.resolve("cloudtalk","fixture-id","2026-07-01","agent") == agent


def test_namespaces_dates_and_unit_scopes(environment):
    db, identity, client, now = environment
    headers = ready(client)
    agent = client.post(BASE + "/agents",headers=headers,json={"display_name":"Fixture","primary_unit":"autos"}).json()["id"]
    workshop = client.post(BASE + "/workshops",headers=headers,json={"display_name":"Fixture","unit":"motos"}).json()["id"]
    base = dict(source="tidb",external_id="42",effective_from="2026-01-01",effective_to="2026-12-31",reason="Manual")
    assert client.post(BASE + "/mappings",headers=headers,json={**base,"agent_id":agent}).status_code == 201
    assert client.post(BASE + "/mappings",headers=headers,json={**base,"workshop_id":workshop}).status_code == 201
    assert client.post(BASE + "/mappings",headers=headers,json={**base,"agent_id":agent,"workshop_id":workshop}).status_code == 422
    assert client.post(BASE + "/mappings",headers=headers,json={**base,"agent_id":agent,"effective_from":"2026-02-30"}).status_code == 422
    create_user(client,headers,"admin","admin",["autos"])
    admin = login(client,"admin")
    client.post(BASE + "/auth/password",headers=admin,json={"current_password":TEMP_PASSWORD,"new_password":NEW_PASSWORD})
    admin = login(client,"admin",NEW_PASSWORD)
    assert client.post(BASE + "/workshops",headers=admin,json={"display_name":"Forbidden","unit":"motos"}).status_code == 403
    assert client.post(BASE + "/mappings",headers=admin,json={**base,"external_id":"43","workshop_id":workshop}).status_code == 403
    assert client.post(BASE + f"/agents/{agent}/assignments",headers=admin,
        json={"unit":"motos","effective_from":"2026-02-01","reason":"No authorization"}).status_code == 403


def test_account_changes_revoke_sessions_preserve_last_admin_and_audit(environment):
    db, identity, client, now = environment
    headers = ready(client)
    supervisor = create_user(client,headers,"supervisor","supervisor",["autos"]).json()["id"]
    other = login(client,"supervisor")
    assert client.put(BASE + f"/users/{supervisor}/access",headers=headers,
        json={"role":"supervisor","units":["autos"],"active":False,"reason":"Offboarding"}).status_code == 204
    assert client.get(BASE + "/auth/me",headers=other).status_code == 401
    assert client.post(BASE + "/auth/login",json={"username":"supervisor","password":TEMP_PASSWORD}).status_code == 401
    assert client.put(BASE + "/users/1/access",headers=headers,
        json={"role":"superadmin","units":[],"active":False,"reason":"Last administrator"}).status_code == 409
    users = client.get(BASE + "/users",headers=headers)
    assert "password_hash" not in users.text
    assert users.json()["users"][1]["active"] is False
    with db.connect("config") as connection:
        before, after = connection.execute("SELECT before_json,after_json FROM audit_events WHERE action='user_access_changed'").fetchone()
        assert json.loads(before)["active"] is True
        assert json.loads(after)["reason"] == "Offboarding"
