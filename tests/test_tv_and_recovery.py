from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from cgo_v2.api import create_app
from cgo_v2.auth import IdentityService
from cgo_v2.storage import DatabaseSet
from test_api import BASE, environment, ready, login, create_user, TEMP_PASSWORD, NEW_PASSWORD


def test_tv_credentials_persist_are_unit_scoped_revocable_and_not_human(environment):
    db, identity, client, now = environment
    headers = ready(client)
    response = client.post(BASE + "/tv/devices",headers=headers,json={"label":"Sala","unit":"autos"})
    assert response.status_code == 201
    device = response.json()
    tv = {"Authorization":"Bearer " + device["device_token"]}
    restarted = TestClient(create_app(db.root,identity=identity))
    assert restarted.get(BASE + "/tv/units/autos/status",headers=tv).json() == {"unit":"autos","sources":[]}
    assert restarted.get(BASE + "/tv/units/motos/status",headers=tv).status_code == 403
    assert restarted.get(BASE + "/tv/units/autos/status",headers=headers).status_code == 401
    for path in ("/auth/me","/units/autos/status","/units/autos/integrations","/units/autos/settings"):
        assert restarted.get(BASE + path,headers=tv).status_code == 401
    assert restarted.post(BASE + "/tv/devices",headers=tv,json={"label":"bad","unit":"autos"}).status_code == 401
    with db.connect("config") as connection:
        assert device["device_token"] not in str(connection.execute("SELECT * FROM tv_devices").fetchall())
    assert restarted.delete(BASE + f"/tv/devices/{device['id']}",headers=headers).status_code == 204
    assert restarted.get(BASE + "/tv/units/autos/status",headers=tv).status_code == 401
    response = restarted.post(BASE + "/tv/devices",headers=headers,json={"label":"Expiry","unit":"motos","lifetime_days":1})
    token = response.json()["device_token"]
    now[0] += 86401
    assert restarted.get(BASE + "/tv/units/motos/status",headers={"Authorization":"Bearer " + token}).status_code == 401


def test_admin_cannot_provision_tv_or_change_collection_schedule(environment):
    db, identity, client, now = environment
    headers = ready(client)
    create_user(client,headers,"admin","admin",["autos"])
    headers = login(client,"admin")
    client.post(BASE + "/auth/password",headers=headers,json={"current_password":TEMP_PASSWORD,"new_password":NEW_PASSWORD})
    headers = login(client,"admin",NEW_PASSWORD)
    assert client.post(BASE + "/tv/devices",headers=headers,json={"label":"Bad","unit":"autos"}).status_code == 403
    assert client.put(BASE + "/units/autos/settings/appointment_schedule",headers=headers,json={"value":{},"reason":"bad"}).status_code == 403


def test_backup_restore_preserves_all_files_and_revokes_old_sessions(environment, tmp_path):
    db, identity, client, now = environment
    headers = ready(client)
    with db.connect("autos") as connection:
        connection.execute("INSERT INTO source_status(source,state) VALUES ('fixture','actualizado')")
        connection.commit()
    backup = tmp_path / "saved"
    db.backup(backup)
    with db.connect("autos") as connection:
        connection.execute("DELETE FROM source_status")
        connection.commit()
    db.restore(backup)
    with db.connect("autos") as connection:
        assert connection.execute("SELECT source FROM source_status").fetchone()[0] == "fixture"
    assert client.get(BASE + "/auth/me",headers=headers).status_code == 401
    assert len(list((db.root.parent / "backups").glob("pre-restore-*"))) == 1


def test_backup_corruption_is_rejected_before_instance_changes(tmp_path):
    db = DatabaseSet(tmp_path / "instance")
    db.initialize()
    backup = tmp_path / "saved"
    db.backup(backup)
    with (backup / "autos.db").open("ab") as stream:
        stream.write(b"tamper")
    with pytest.raises(ValueError,match="checksum"):
        db.restore(backup)
    assert not (db.root / "RESTORE_INCOMPLETE").exists()
    db.initialize()


def test_interrupted_restore_fails_closed_and_recovers_complete_set(tmp_path):
    db = DatabaseSet(tmp_path / "instance")
    db.initialize()
    backup = tmp_path / "saved"
    db.backup(backup)
    import os
    replace = os.replace
    calls = [0]

    def interrupted(source, target):
        calls[0] += 1
        if calls[0] == 2:
            raise OSError("simulated interruption")
        return replace(source,target)

    with patch("os.replace",interrupted), pytest.raises(RuntimeError,match="Restore incomplete"):
        db.restore(backup)
    marker = db.root / "RESTORE_INCOMPLETE"
    with pytest.raises(RuntimeError,match="Restore interrupted"):
        with db.connect("config"):
            pass
    checkpoint = Path(marker.read_text())
    db.restore(checkpoint)
    assert not marker.exists()
    db.initialize()


def test_concurrent_writer_waits_until_complete_backup_set(tmp_path):
    db = DatabaseSet(tmp_path / "instance")
    db.initialize()
    # A second DatabaseSet object must participate in the same instance lock.
    other = DatabaseSet(db.root)
    import threading
    entered = threading.Event()
    release = threading.Event()

    def write():
        with other.connect("config") as connection:
            entered.set()
            assert release.wait(3)
            connection.execute("INSERT INTO agents(display_name,primary_unit) VALUES ('Fixture','autos')")
            connection.commit()

    with ThreadPoolExecutor(max_workers=2) as pool:
        writer = pool.submit(write)
        assert entered.wait(3)
        backup = pool.submit(db.backup,tmp_path / "saved")
        assert not backup.done()
        release.set()
        writer.result()
        backup.result()
    with closing(sqlite3.connect(tmp_path / "saved" / "config.db")) as connection:
        assert connection.execute("SELECT count(*) FROM agents").fetchone()[0] == 1
