import json
from test_api import environment,ready,create_user,login,BASE,TEMP_PASSWORD,NEW_PASSWORD


def test_master_read_scope_shared_settings_and_device_secrets(environment):
    db,identity,client,now = environment
    sa = ready(client)
    first = client.post(BASE+"/agents",headers=sa,json={"display_name":"Autos only","primary_unit":"autos"}).json()["id"]
    broader = client.post(BASE+"/agents",headers=sa,json={"display_name":"Broader scope","primary_unit":"autos","authorized_units":["autos","motos"]}).json()["id"]
    create_user(client,sa,"admin","admin",["autos"])
    admin=login(client,"admin")
    client.post(BASE+"/auth/password",headers=admin,json={"current_password":TEMP_PASSWORD,"new_password":NEW_PASSWORD})
    admin=login(client,"admin",NEW_PASSWORD)
    visible = client.get(BASE+"/units/autos/masters",headers=admin)
    assert visible.status_code==200 and [a["id"] for a in visible.json()["agents"]]==[first]
    assert len(client.get(BASE+"/units/autos/masters",headers=sa).json()["agents"])==2
    assert client.get(BASE+"/units/motos/masters",headers=admin).status_code==403
    assert client.get(BASE+"/shared-settings/backup",headers=admin).status_code==403
    assert client.put(BASE+"/units/autos/settings/recovery",headers=admin,json={"value":{"retries":1},"reason":"Denied"}).status_code==403
    assert client.put(BASE+"/shared-settings/backup",headers=sa,json={"value":{"retention_days":14},"reason":"Synthetic retention"}).status_code==200
    assert client.get(BASE+"/shared-settings/backup",headers=sa).json()["value"]["retention_days"]==14
    assert client.put(BASE+"/shared-settings/backup",headers=sa,json={"value":{"retention_days":0},"reason":"Invalid"}).status_code==422
    issued=client.post(BASE+"/tv/devices",headers=sa,json={"unit":"autos","label":"Fixture display"}).json()
    listed=client.get(BASE+"/tv/devices",headers=sa)
    assert listed.json()["devices"][0]["id"]==issued["id"]
    assert issued["device_token"] not in listed.text and "token_hash" not in listed.text
    assert client.get(BASE+"/tv/devices",headers=admin).status_code==403
    with db.connect("config") as c:
        event=c.execute("SELECT after_json FROM audit_events WHERE action='backup_retention'").fetchone()[0]
    assert json.loads(event)["value"]["retention_days"]==14
