from datetime import date,datetime,timedelta,timezone
import json
import pytest
from cgo_v2.motos_operational import MotosCache
from cgo_v2.tidb import MotosCollector,CollectorError
from cgo_v2.masters import MasterService
from test_tidb import settings,row,factory,FakeConnection
from test_api import environment,ready,BASE


def configure(environment):
    db,identity,client,_ = environment
    headers = ready(client)
    workshop = client.post(BASE+"/workshops",headers=headers,json={"unit":"motos","display_name":"Fixture workshop"}).json()["id"]
    actor = identity.authenticate(headers["Authorization"].split()[1]).principal
    MasterService(db,identity.clock).map_identifier(actor,"tidb","1","2026-01-01",None,"Synthetic mapping",workshop_id=workshop)
    return db,identity,client,headers


def test_d82_same_booking_distinct_ids_cancellation_reschedule_and_privacy(environment,tmp_path):
    db,identity,client,headers = configure(environment)
    rows = [row(1),row(2),row(3,"cancelled"),row(4,"rescheduled")]
    collector = MotosCollector(db,settings(tmp_path),factory(FakeConnection(rows)))
    now = datetime(2026,12,12,15,tzinfo=timezone.utc)
    collector.collect([1],date(2026,12,12),date(2026,12,13),now)
    payload = MotosCache(db).latest()
    assert payload["summary"]["agenda_actual"]==2 and payload["summary"]["agenda_buckets"]["HOY"]==2
    assert payload["summary"]["nuevas_desde_inicio_dia"]["total"]==0
    response = client.get(BASE+"/units/motos/operational",headers=headers)
    assert response.status_code==200 and response.json()["summary"]["agenda_actual"]==2
    assert "FIXTURE" not in response.text and "phone" not in response.text and "created_by_user_id" not in response.text
    assert client.get(BASE+"/units/motos/operational",headers={**headers,"If-None-Match":response.headers["etag"]}).status_code==304
    device = client.post(BASE+"/tv/devices",headers=headers,json={"label":"Fixture TV","unit":"motos"}).json()["device_token"]
    assert client.get(BASE+"/tv/units/motos/operational",headers={"Authorization":"Bearer "+device}).json()==response.json()
    failing = MotosCollector(db,settings(tmp_path),factory(FakeConnection(rows,failure_page=1)))
    with pytest.raises(CollectorError): failing.collect([1],date(2026,12,12),date(2026,12,13),now+timedelta(minutes=5))
    assert MotosCache(db).latest()["summary"]==payload["summary"]


def test_missing_mapping_is_unavailable_valid_empty_is_zero_and_changed_window_has_no_delta(environment,tmp_path):
    db,identity,client,headers = configure(environment)
    cache = MotosCache(db)
    assert cache.latest()["available"] is False
    collector = MotosCollector(db,settings(tmp_path),factory(FakeConnection([])))
    now = datetime(2026,12,12,15,tzinfo=timezone.utc)
    collector.collect([1],date(2026,12,12),date(2026,12,13),now)
    assert cache.latest()["available"] and cache.latest()["summary"]["agenda_actual"]==0
    collector.collect([1],date(2026,12,12),date(2026,12,14),now+timedelta(minutes=5))
    assert cache.latest()["summary"]["ultimo_corte"] is None
    assert cache.latest()["summary"]["nuevas_desde_inicio_dia"] is None
    with db.connect("config") as c:
        c.execute("UPDATE workshops SET active=0");c.commit()
    assert cache.latest()["available"] is False and cache.latest()["summary"] is None


def test_operational_month_horizon_is_chunked_in_one_source_transaction_and_failure_is_atomic(environment,tmp_path):
    db,*_ = configure(environment)
    records = [row(1),row(2)]
    records[0]["scheduled_date"],records[1]["scheduled_date"] = date(2026,12,13),date(2027,1,13)
    class WindowSource(FakeConnection):
        def execute(self,query,parameters=None):
            if query.startswith("SELECT ") and "FROM appointments" in query:
                self.sql.append((query,parameters));self.page+=1
                if self.failure_page==self.page: raise CollectorError("timeout",True)
                first,last,after,limit = parameters[-4:]
                self.result = [r for r in self.records if first<=r["scheduled_date"]<last and r["id"]>after][:limit]
            else: super().execute(query,parameters)
    now = datetime(2026,12,13,15,tzinfo=timezone.utc)
    source = WindowSource(records)
    result = MotosCollector(db,settings(tmp_path),factory(source)).collect_operational([1],now)
    assert result["rows"]==2 and sum(query=="START TRANSACTION" for query,_ in source.sql)==1 and source.rolled_back
    queries = [(q,p) for q,p in source.sql if q.startswith("SELECT ") and "FROM appointments" in q]
    assert len(queries)==2 and all((p[-3]-p[-4]).days<=31 for _,p in queries)
    assert MotosCache(db).latest()["coverage"]["to_exclusive"]=="2027-01-14"
    failing = WindowSource(records,failure_page=2)
    with pytest.raises(CollectorError): MotosCollector(db,settings(tmp_path),factory(failing)).collect_operational([1],now+timedelta(minutes=5))
    with db.connect("motos") as c:
        assert c.execute("SELECT count(*) FROM operational_snapshots").fetchone()[0]==1

def test_aggregate_cannot_claim_complete_unit_when_a_configured_workshop_is_not_covered(environment,tmp_path):
    db,identity,client,headers=configure(environment)
    collector=MotosCollector(db,settings(tmp_path),factory(FakeConnection([])))
    now=datetime(2026,12,12,15,tzinfo=timezone.utc)
    collector.collect([1],date(2026,12,12),date(2026,12,13),now)
    assert MotosCache(db).latest()['available']
    client.post(BASE+'/workshops',headers=headers,json={'unit':'motos','display_name':'Unmapped fixture site'})
    assert MotosCache(db).latest()['available'] is False


def test_motos_tables_keep_active_ids_workshops_unknown_advisor_and_creator(environment,tmp_path):
    db,identity,client,headers=configure(environment)
    records=[row(1),row(2),row(3,'cancelled')]
    for record in records:record['service_level_1_snapshot']='MEC Mantenimiento Preventivo'
    MotosCollector(db,settings(tmp_path),factory(FakeConnection(records))).collect([1],date(2026,12,12),date(2026,12,13),datetime(2026,12,12,15,tzinfo=timezone.utc))
    service=client.get(BASE+'/units/motos/reports/services?date=2026-12-12',headers=headers).json()
    assert service['available'] and service['columns'][-2:]==['INDETERMINADO','TOTAL']
    assert service['rows'][0][0]=='Fixture workshop' and service['rows'][0][2]=='Preventivo'
    assert service['rows'][-1][-1]==2
    channels=client.get(BASE+'/units/motos/reports/channels?date=2026-12-12',headers=headers).json()
    assert channels['rows'][-1][-2]==2 and ['INDETERMINADO','INDETERMINADO'] in channels['columns']
    assert client.get(BASE+'/units/motos/reports/services?date=2026-12-14',headers=headers).json()['available'] is False


def test_motos_trend_reuses_first_valid_cut_and_previous_operating_day(environment,tmp_path):
    db,identity,client,headers=configure(environment)
    for day,count,hour in [(11,1,15),(11,2,17),(12,2,15),(12,3,17)]:
        MotosCollector(db,settings(tmp_path),factory(FakeConnection([row(i) for i in range(1,count+1)]))).collect([1],date(2026,12,11),date(2026,12,14),datetime(2026,12,day,hour,tzinfo=timezone.utc))
    result=client.get(BASE+'/units/motos/operational/trend',headers=headers).json()
    assert result['previous_day']=='2026-12-11' and len(result['points'])==2
    assert result['comparison']['today']==result['comparison']['previous']==1
    device=client.post(BASE+'/tv/devices',headers=headers,json={'label':'Fixture TV','unit':'motos'}).json()['device_token']
    assert client.get(BASE+'/tv/units/motos/operational/trend',headers={'Authorization':'Bearer '+device}).json()==result
    assert client.get(BASE+'/tv/units/autos/operational/trend',headers={'Authorization':'Bearer '+device}).status_code==403
