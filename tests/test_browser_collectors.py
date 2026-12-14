from contextlib import contextmanager
from datetime import date,datetime
from types import SimpleNamespace
import pandas as pd
import pytest

from cgo_v2 import browser_collectors as collectors
from cgo_v2.storage import DatabaseSet
from cgo_v2.scheduling import LIMA
from cgo_v2.tidb import CollectorError
from cgo_v2.masters import MasterService
from test_api import environment
from test_cloudtalk import setup


def test_browser_uses_only_instance_profile_and_never_cdp(tmp_path):
    db=DatabaseSet(tmp_path/'instance');db.initialize();calls=[]
    page=SimpleNamespace(set_default_timeout=lambda value:None)
    context=SimpleNamespace(pages=[page],close=lambda:calls.append('closed'))
    @contextmanager
    def factory():
        def launch(**kwargs):calls.append(kwargs);return context
        yield SimpleNamespace(chromium=SimpleNamespace(launch_persistent_context=launch))
    with collectors.browser(db,'cloudtalk',factory=factory) as received:assert received is page
    assert calls[0]['user_data_dir']==str((db.root/'profiles'/'cloudtalk').resolve())
    assert calls[0]['channel']=='chrome' and calls[0]['headless'] is True and calls[-1]=='closed'


def test_cloudtalk_requires_explicit_id_and_name_alias_before_browser(environment):
    db,identity,client,headers,agent,actor=setup(environment)
    with pytest.raises(CollectorError,match='cloudtalk_agent_mapping_required'):collectors.cloudtalk_scope(db,'autos',[date(2026,12,14)])
    MasterService(db,identity.clock).map_identifier(actor,'cloudtalk','name:External label','2026-01-01',None,'Explicit fixture alias',agent_id=agent)
    assert collectors.cloudtalk_scope(db,'autos',[date(2026,12,14)])==[100]
    assert collectors.cloudtalk_scope(db,'motos',[date(2026,12,15)])==[100]


class Row:
    def __init__(self,label):self.label=label
    def inner_text(self):return self.label


class Page:
    def __init__(self,count=1):self.count=count;self.urls=[];self.url=''
    def goto(self,url,**kwargs):self.urls.append(url);self.url=url
    def locator(self,selector):return SimpleNamespace(count=lambda:self.count,nth=lambda index:Row(f'{len(self.urls)}:{index}'))


def test_cloudtalk_reuses_parser_and_refuses_incomplete_pagination(monkeypatch):
    import extraer_cloudtalk
    monkeypatch.setattr(extraer_cloudtalk,'esperar_historial',lambda *args,**kwargs:'CON_DATOS')
    parsed=[]
    def parse(row,number):parsed.append((row.label,number));return dict(fecha='14 Dec 2026',hora='08:00:00',duracion='00:01:00',tipo_llamada='Inbound',agente='Fixture',telefono_contacto='000')
    monkeypatch.setattr(extraer_cloudtalk,'parsear_fila',parse)
    page=Page();rows=collectors.cloudtalk_rows(page,[100,200],'today')
    assert len(rows)==1 and parsed==[('1:0',1)] and 'agentIds=100&agentIds=200' in page.urls[0]
    assert 'duration=0%20day' in page.urls[0]
    with pytest.raises(CollectorError,match='cloudtalk_pagination_incomplete'):collectors.cloudtalk_rows(Page(20),[100],'today',max_pages=2)


def test_clearmechanic_reuses_selectors_fixed_download_and_actual_observation(tmp_path,monkeypatch):
    import downloader
    from procesamiento import MAPEO_COLUMNAS
    from test_operational import appointment
    from cgo_v2.operational import AutosCache
    db=DatabaseSet(tmp_path/'instance');db.initialize();steps=[];destinations=[]
    now=datetime(2026,12,14,10,tzinfo=LIMA)
    for function in ('abrir_reportes','seleccionar_fecha_inicio','seleccionar_fecha_fin','abrir_reporte_cgo'):
        monkeypatch.setattr(downloader,function,lambda *args,_name=function,**kwargs:steps.append((_name,kwargs)))
    def save(path):
        destinations.append(path)
        pd.DataFrame([appointment(1)]).rename(columns={value:key for key,value in MAPEO_COLUMNAS.items()}).to_excel(path,index=False)
    @contextmanager
    def expect(**kwargs):yield SimpleNamespace(value=SimpleNamespace(save_as=save))
    page=SimpleNamespace(url=collectors.SOURCES['clearmechanic'],title=lambda:'Fixture reports',expect_download=expect,get_by_role=lambda *args,**kwargs:SimpleNamespace(click=lambda:None))
    @contextmanager
    def browser(db,source):assert source=='clearmechanic';yield page
    monkeypatch.setattr(collectors,'authenticated',lambda *args:True)
    collectors.collect_autos(db,clock=lambda:now,browser_factory=browser)
    assert [row[0] for row in steps]==['abrir_reportes','seleccionar_fecha_inicio','seleccionar_fecha_fin','abrir_reporte_cgo']
    assert steps[2][1]['fecha_fin']==date(2027,1,14)
    from pathlib import Path
    assert not Path(destinations[0]).exists()
    assert AutosCache(db).latest()['summary']['agenda_actual']==1


def test_failed_browser_read_preserves_last_valid_cache_and_records_structured_status(tmp_path,monkeypatch):
    from cgo_v2.operational import AutosCache
    from test_operational import appointment
    db=DatabaseSet(tmp_path/'instance');db.initialize();now=datetime(2026,12,14,10,tzinfo=LIMA)
    AutosCache(db).persist(pd.DataFrame([appointment(1)]),now)
    def fail(*args,**kwargs):raise CollectorError('browser_authentication')
    monkeypatch.setattr(collectors,'collect_autos',fail)
    with pytest.raises(CollectorError):collectors.collect(db,'clearmechanic',clock=lambda:now)
    assert AutosCache(db).latest()['summary']['agenda_actual']==1
    assert AutosCache(db).latest()['state']=='error'


def test_browser_jobs_are_explicit_independent_and_do_not_launch_at_worker_construction(tmp_path,monkeypatch):
    from cgo_v2.worker import make_worker
    db=DatabaseSet(tmp_path/'instance');db.initialize();now=datetime(2026,12,14,9,tzinfo=LIMA)
    calls=[]
    def collect(db,source,unit,**kwargs):
        calls.append((source,unit))
        if source=='clearmechanic':raise CollectorError('browser_authentication')
    monkeypatch.setattr(collectors,'collect',collect)
    baseline=make_worker(db,clock=lambda:now)
    assert not any(name.startswith(('clearmechanic_','cloudtalk_')) for name in baseline.jobs);baseline.close()
    worker=make_worker(db,clock=lambda:now,browser_collectors=True)
    assert calls==[]
    import json
    with db.connect('config') as c:
        c.execute("INSERT INTO settings(unit,name,value_json,updated_at) VALUES ('autos','cloudtalk_schedule',?,'fixture')",(json.dumps({'normal_minutes':15}),));c.commit()
    assert worker.jobs['cloudtalk_autos'].following(now).minute==15
    assert worker.jobs['clearmechanic_autos'].following(now).minute==5
    browser_jobs=[job for name,job in worker.jobs.items() if name.startswith(('clearmechanic_','cloudtalk_'))]
    worker.jobs={job.name:job for job in browser_jobs}
    worker.tick(wait=True);worker.close()
    assert set(calls)=={('clearmechanic','autos'),('cloudtalk','autos'),('cloudtalk','motos')}
    with db.connect('autos') as c:
        assert c.execute("SELECT state,error_code FROM job_status WHERE source='clearmechanic_autos'").fetchone()==('error','browser_authentication')
        assert c.execute("SELECT state FROM job_status WHERE source='cloudtalk_autos'").fetchone()[0]=='success'


def test_forbidden_error_document_is_never_accepted_as_authenticated():
    page=SimpleNamespace(url=collectors.SOURCES['clearmechanic'],title=lambda:'403 Forbidden')
    assert collectors.authenticated(page,'clearmechanic') is False


def test_normal_chrome_attaches_only_to_new_owned_ephemeral_port(tmp_path,monkeypatch):
    from pathlib import Path
    original=Path.is_file
    monkeypatch.setattr(Path,'is_file',lambda path:path.name=='chrome.exe' or original(path))
    calls=[];closed=[False];context=object()
    def launch(arguments,**kwargs):
        calls.append(arguments)
        profile=Path(next(value.split('=',1)[1] for value in arguments if value.startswith('--user-data-dir=')))
        (profile/'DevToolsActivePort').write_text('54321\n/devtools/browser/synthetic\n')
        import os,time
        fresh=time.time()+1;os.utime(profile/'DevToolsActivePort',(fresh,fresh))
        return SimpleNamespace(poll=lambda:0 if closed[0] else None,terminate=lambda:pytest.fail('Unrelated process termination'),wait=lambda **kwargs:None)
    monkeypatch.setattr(collectors.subprocess,'Popen',launch)
    def connect(url):
        calls.append(url)
        return SimpleNamespace(contexts=[context],close=lambda:closed.__setitem__(0,True))
    playwright=SimpleNamespace(chromium=SimpleNamespace(connect_over_cdp=connect))
    with collectors.normal_chrome(playwright,tmp_path/'own-profile',False) as result:assert result is context
    assert '--remote-debugging-port=0' in calls[0] and '--remote-debugging-address=127.0.0.1' in calls[0]
    assert calls[1]=='http://127.0.0.1:54321' and closed[0]
