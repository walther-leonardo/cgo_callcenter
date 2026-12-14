import base64
from datetime import datetime
import json
import pytest

from cgo_v2.notifications import NotificationService,endpoint_valid
from cgo_v2.auth import AccessError
from cgo_v2.scheduling import LIMA
from test_api import environment,ready,create_user,login,BASE,TEMP_PASSWORD,NEW_PASSWORD

def key(data): return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

def fixture(environment):
    db,identity,client,now = environment
    headers = ready(client)
    admin = identity.authenticate(headers["Authorization"].split()[1]).principal
    agent = client.post(BASE+"/agents",headers=headers,json={"display_name":"Synthetic","primary_unit":"autos"}).json()["id"]
    create_user(client,headers,"viewer","viewer",["autos"],agent)
    viewer_headers = login(client,"viewer")
    viewer = identity.authenticate(viewer_headers["Authorization"].split()[1]).principal
    service = NotificationService(db,clock=lambda:datetime(2026,12,14,12,tzinfo=LIMA))
    service.subscribe(viewer,"autos","https://fcm.googleapis.com/wp/synthetic",key(b"\x04"+b"x"*64),key(b"a"*16))
    return db,service,admin,viewer

@pytest.mark.parametrize("endpoint",["http://fcm.googleapis.com/a","https://example.invalid/a","https://127.0.0.1/a",
    "https://fcm.googleapis.com@evil.invalid/a","https://fcm.googleapis.com:8443/a","https://fcm.googleapis.com/a#x"])
def test_only_secure_known_push_provider_endpoints(endpoint):
    assert endpoint_valid(endpoint) is False


def test_configuration_read_hides_subscription_secrets_and_restricts_technical_rules(environment):
    from cgo_v2.permissions import Principal
    db,service,admin,viewer=fixture(environment)
    service.configure(admin,'autos',admin.user_id,'technical_alert',True)
    data=service.configuration(admin,'autos')
    assert next(row for row in data['recipients'] if row['id']==viewer.user_id)['opted_in_devices']==1
    encoded=json.dumps(data)
    assert 'endpoint' not in encoded and 'p256dh' not in encoded and 'https://' not in encoded
    local_admin=Principal(99,'admin',frozenset({'autos'}))
    assert all(row['event']=='operational_summary' for row in service.configuration(local_admin,'autos')['rules'])
    with pytest.raises(AccessError):service.configuration(viewer,'autos')
    with pytest.raises(AccessError):service.configuration(local_admin,'motos')


def test_vapid_contact_is_validated_before_browser_registration_or_delivery(tmp_path):
    from cgo_v2.push_delivery import generate_key,PushSettings
    private=tmp_path/'private.pem';generate_key(private)
    config=tmp_path/'push.env'
    config.write_text(f'CGO_V2_VAPID_PRIVATE_KEY_PATH={private.as_posix()}\nCGO_V2_VAPID_SUBJECT=https://example.invalid/contact\n')
    with pytest.raises(AccessError,match='VAPID'):PushSettings.from_file(config)
    config.write_text(f'CGO_V2_VAPID_PRIVATE_KEY_PATH={private.as_posix()}\nCGO_V2_VAPID_SUBJECT=mailto:fixture@example.invalid\n')
    assert PushSettings.from_file(config).public_key()

def test_default_disabled_schedule_dedup_and_aggregate_only_payload(environment):
    db,service,admin,viewer = fixture(environment)
    summary = {"agenda_actual":42,"agenda_buckets":{"HOY":10,"MANANA":12,"PASADO_MANANA_O_MAS":20},"commission":999,"agent_name":"private-identity"}
    assert service.queue_summary("autos",summary)==0
    service.configure(admin,"autos",viewer.user_id,"operational_summary",True)
    assert service.queue_summary("autos",summary)==1
    assert service.queue_summary("autos",summary)==0
    assert service.queue_summary("autos",summary,datetime(2026,12,13,12,tzinfo=LIMA))==0
    assert service.queue_summary("autos",summary,holidays={"2026-12-14"})==0
    delivered = []
    service.deliver("autos",lambda subscription,payload:delivered.append(payload))
    assert len(delivered)==1
    text = json.dumps(delivered)
    assert "999" not in text and "private-identity" not in text
    assert delivered[0]["counts"]=={"agenda":42,"hoy":10,"manana":12,"futuro":20}
    service.deliver("autos",lambda *_:pytest.fail("Duplicate delivery"))

def test_revoked_account_skips_queued_push_and_technical_alerts_are_confidential(environment):
    db,service,admin,viewer = fixture(environment)
    with pytest.raises(AccessError): service.configure(admin,"autos",viewer.user_id,"technical_alert",True)
    service.configure(admin,"autos",viewer.user_id,"operational_summary",True)
    service.queue_summary("autos",{"agenda_actual":0,"agenda_buckets":{"HOY":0,"MANANA":0,"PASADO_MANANA_O_MAS":0}})
    with db.connect("config") as c:
        c.execute("UPDATE users SET active=0 WHERE id=?",(viewer.user_id,)); c.commit()
    service.deliver("autos",lambda *_:pytest.fail("Deactivated account received push"))
    with db.connect("autos") as c:
        assert c.execute("SELECT state FROM notification_outbox").fetchone()[0]=="skipped"

def test_recoverable_delivery_is_bounded_and_technical_alert_demoted_recipient_denied(environment):
    from cgo_v2.push_delivery import PushFailure
    db,service,admin,viewer = fixture(environment)
    service.sleep = lambda seconds:None
    service.configure(admin,"autos",viewer.user_id,"operational_summary",True)
    service.queue_summary("autos",{"agenda_actual":0,"agenda_buckets":{"HOY":0,"MANANA":0,"PASADO_MANANA_O_MAS":0}})
    attempts = []
    def fail(*_): attempts.append(1); raise PushFailure(True)
    result = service.deliver("autos",fail)
    assert len(attempts)==4 and result["failed"]==1
    service.subscribe(admin,"autos","https://fcm.googleapis.com/wp/admin",key(b"\x04"+b"x"*64),key(b"a"*16))
    service.configure(admin,"autos",admin.user_id,"technical_alert",True)
    service.queue_technical("autos","episode-1")
    with db.connect("config") as c:
        c.execute("UPDATE users SET role='admin' WHERE id=?",(admin.user_id,))
        c.execute("INSERT INTO user_units VALUES (?,'autos')",(admin.user_id,)); c.commit()
    result = service.deliver("autos",lambda *_:pytest.fail("Technical alert sent after demotion"))
    assert result["skipped"]==1

def test_vapid_public_key_is_not_private_key_and_generation_never_overwrites(tmp_path):
    from cgo_v2.push_delivery import generate_key,PushSettings
    path = tmp_path / "private.pem"
    generate_key(path)
    public = PushSettings(path,"mailto:fixture@example.invalid").public_key()
    assert len(base64.urlsafe_b64decode(public+"="*((-len(public))%4)))==65
    assert "PRIVATE" not in public
    with pytest.raises(FileExistsError): generate_key(path)


def test_expired_provider_subscription_is_retired_without_affecting_current_device(environment):
    from cgo_v2.push_delivery import PushFailure
    db,service,admin,viewer=fixture(environment)
    current='https://fcm.googleapis.com/wp/current'
    service.subscribe(viewer,'autos',current,key(b'\x04'+b'z'*64),key(b'b'*16))
    service.configure(admin,'autos',viewer.user_id,'operational_summary',True)
    summary={'agenda_actual':0,'agenda_buckets':{'HOY':0,'MANANA':0,'PASADO_MANANA_O_MAS':0}}
    assert service.queue_summary('autos',summary)==2
    def sender(subscription,payload):
        if subscription['endpoint']!=current:raise PushFailure(False,410)
    assert service.deliver('autos',sender)=={'sent':1,'failed':0,'skipped':1}
    with db.connect('config') as connection:
        assert connection.execute('SELECT endpoint FROM push_subscriptions').fetchall()==[(current,)]
    service.clock=lambda:datetime(2026,12,15,12,tzinfo=LIMA)
    assert service.queue_summary('autos',summary)==1


def test_expired_response_does_not_remove_concurrently_renewed_subscription(environment):
    from cgo_v2.push_delivery import PushFailure
    db,service,admin,viewer=fixture(environment)
    service.configure(admin,'autos',viewer.user_id,'operational_summary',True)
    service.queue_summary('autos',{'agenda_actual':0,'agenda_buckets':{'HOY':0,'MANANA':0,'PASADO_MANANA_O_MAS':0}})
    def renew_then_expire(subscription,payload):
        service.subscribe(viewer,'autos',subscription['endpoint'],key(b'\x04'+b'z'*64),key(b'b'*16))
        raise PushFailure(False,410)
    assert service.deliver('autos',renew_then_expire)['skipped']==1
    with db.connect('config') as connection:
        assert connection.execute('SELECT p256dh FROM push_subscriptions').fetchone()[0]==key(b'\x04'+b'z'*64)

def test_browser_account_switch_detaches_old_owner_and_audits_schedule_change(environment):
    db,service,admin,viewer = fixture(environment)
    service.configure(admin,"autos",viewer.user_id,"operational_summary",True)
    service.queue_summary("autos",{"agenda_actual":0,"agenda_buckets":{"HOY":0,"MANANA":0,"PASADO_MANANA_O_MAS":0}})
    service.subscribe(admin,"autos","https://fcm.googleapis.com/wp/synthetic",key(b"\x04"+b"z"*64),key(b"b"*16))
    result = service.deliver("autos",lambda *_:pytest.fail("Old account received notification on shared browser"))
    assert result["skipped"]==1
    service.configure(admin,"autos",viewer.user_id,"operational_summary",False,["11:00"],["12:00"])
    with db.connect("config") as c:
        before,after = c.execute("SELECT before_json,after_json FROM audit_events WHERE action='notification_rule' ORDER BY id DESC LIMIT 1").fetchone()
    assert json.loads(before)["enabled"] is True and json.loads(after)["weekday_times"]==["11:00"]
