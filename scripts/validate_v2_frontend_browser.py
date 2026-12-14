"""Compiled Flutter in real Chrome, synthetic data/credentials and temporary loopback API."""
from datetime import datetime,timedelta,timezone
import json,os,secrets,socket,subprocess,sys,tempfile,time,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import httpx
import pandas as pd
import threading
import uvicorn
from playwright.sync_api import sync_playwright
from cgo_v2.storage import DatabaseSet
from cgo_v2.auth import IdentityService
from cgo_v2.operational import AutosCache,LIMA
from cgo_v2.api import create_app
from cgo_v2.web import mount_frontend


def enter(page,name,value):
    # Flutter semantics text fields require keyboard events to update their controllers.
    field=page.get_by_role('textbox',name=name,exact=True)
    field.click();page.keyboard.press('ControlOrMeta+A');page.keyboard.type(value,delay=20);page.keyboard.press('Tab')


def main():
    started=time.perf_counter();checks=[]
    with tempfile.TemporaryDirectory(prefix='cgo-v2-ui-') as temporary:
        temporary=Path(temporary).resolve()
        if not temporary.is_relative_to(Path(tempfile.gettempdir()).resolve()):raise RuntimeError('Temporary scope mismatch')
        db=DatabaseSet(temporary/'instance');db.initialize()
        password,changed=secrets.token_hex(16),secrets.token_hex(16)
        identity=IdentityService(db);identity.bootstrap('synthetic',password)
        credentials=identity.login('synthetic',password,'synthetic-fixture')
        identity.change_password(identity.authenticate(credentials['access_token']),password,changed)
        now=datetime.now(LIMA);day=now.date().isoformat()
        records=[dict(id_cita=i,estatus_cita='PROGRAMADA',motivo_visita='Preventivo',fecha_programada=day,hora_programada='10:00',origen_cita='fixture',persona_agenda='Synthetic',fecha_creacion=day,nombre='Synthetic customer',celular='000',asesor_servicio='INDETERMINADO',modelo='Fixture',placa=f'FIX{i}',kilometraje=100) for i in (1,2)]
        AutosCache(db).persist(pd.DataFrame(records),now)
        with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
        origin=f'http://127.0.0.1:{port}'
        environment=dict(os.environ,CGO_V2_INSTANCE_ROOT=str(db.root),CGO_V2_FRONTEND_BUILD=str(ROOT/'frontend/build/web'))
        environment.pop('CGO_V2_PUSH_CONFIG',None)
        screenshots=ROOT/'instances'/'ui-validation';screenshots.mkdir(parents=True,exist_ok=True)
        with (temporary/'server.log').open('w',encoding='utf-8') as log:
            app=create_app(db.root);mount_frontend(app,ROOT/'frontend/build/web')
            server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,access_log=False,log_level='error'))
            thread=threading.Thread(target=server.run);thread.start()
            try:
                with httpx.Client(base_url=origin,timeout=2,trust_env=False) as client:
                    for _ in range(200):
                        try:
                            if client.get('/api/v2/health').status_code==200:break
                        except httpx.TransportError:pass
                        time.sleep(.1)
                    else:raise RuntimeError('Temporary preview unavailable')
                    with sync_playwright() as playwright:
                        browser=playwright.chromium.launch(channel='chrome',headless=True)
                        try:
                            context=browser.new_context(viewport={'width':1365,'height':900},accept_downloads=True)
                            page=context.new_page();errors=[];statuses=[];page.on('pageerror',lambda error:errors.append(type(error).__name__))
                            page.on('response',lambda response:statuses.append((response.request.method,response.url.split('/api/v2/')[-1],response.status)) if '/api/v2/' in response.url else None)
                            page.goto(origin,wait_until='networkidle')
                            page.locator('flt-semantics-placeholder').evaluate('(element)=>element.click()')
                            enter(page,'Usuario','synthetic')
                            enter(page,'Contraseña',changed)
                            page.get_by_role('button',name='Ingresar',exact=True).click()
                            page.get_by_text('Seguimiento operativo',exact=True).wait_for()
                            page.screenshot(path=str(screenshots/'desktop.png'));checks.append('desktop login/aggregate rendering (first change validated separately)')
                            page.get_by_role('button',name=re.compile('^Reportes')).click()
                            page.get_by_role('button',name='Descargar tabla CSV',exact=True).wait_for()
                            with page.expect_download() as download:page.get_by_role('button',name='Descargar tabla CSV',exact=True).click()
                            export=temporary/'fixture.csv';download.value.save_as(str(export))
                            assert export.stat().st_size>0;checks.append('management CSV browser download')
                            page.get_by_role('button',name=re.compile('^Operación')).click()
                            page.get_by_text('Seguimiento operativo',exact=True).wait_for()
                            page.set_viewport_size({'width':390,'height':844})
                            page.screenshot(path=str(screenshots/'mobile.png'));checks.append('390px responsive aggregate/navigation rendering')
                            token=client.post('/api/v2/auth/login',json={'username':'synthetic','password':changed}).json()['access_token']
                            headers={'Authorization':'Bearer '+token}
                            credential=client.post('/api/v2/tv/devices',headers=headers,json={'label':'Synthetic TV','unit':'autos'}).json()['device_token']
                            tv_context=browser.new_context(viewport={'width':1920,'height':1080})
                            tv=tv_context.new_page();tv.goto(origin,wait_until='networkidle');tv.locator('flt-semantics-placeholder').evaluate('(element)=>element.click()')
                            tv.get_by_role('button',name='Acceso de pantalla TV',exact=True).click()
                            enter(tv,'Credencial del dispositivo',credential)
                            tv.get_by_role('button',name='Ingresar',exact=True).click()
                            tv.get_by_text('Seguimiento operativo',exact=True).wait_for()
                            assert tv.get_by_text('Comisiones',exact=True).count()==0
                            tv.screenshot(path=str(screenshots/'tv.png'));tv.reload(wait_until='networkidle')
                            if tv.locator('flt-semantics-placeholder').count():tv.locator('flt-semantics-placeholder').evaluate('(element)=>element.click()')
                            tv.get_by_text('Seguimiento operativo',exact=True).wait_for();checks.append('1920px TV unit aggregate/credential restore/no individual navigation')
                            assert not errors
                            tv_context.close();context.close()
                        except Exception:
                            page.screenshot(path=str(screenshots/'failure.png'))
                            print(json.dumps({'completed_checks':checks,'api_statuses':statuses,'browser_error_types':errors},ensure_ascii=False))
                            raise
                        finally:browser.close()
            finally:
                server.should_exit=True;thread.join(timeout=10)
                if thread.is_alive():raise RuntimeError('Temporary validation server did not stop')
    report={'status':'PASS — Simulated','scope':'Real Chrome/loopback/compiled Flutter with synthetic isolated data; simulated viewport sizes, not physical devices','checks':checks,'elapsed_seconds':round(time.perf_counter()-started,3),'limitations':'No external integration, real policy or push delivery; physical mobile/TV and installed PWA still require live acceptance.'}
    (ROOT/'docs/CGO_V2_FRONTEND_SMOKE.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
