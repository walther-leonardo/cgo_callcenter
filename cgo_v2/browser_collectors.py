"""Existing source browser methods, bound to isolated V2 profiles and bounded reads."""
from contextlib import contextmanager,redirect_stdout,redirect_stderr
from datetime import datetime,timedelta
from io import StringIO
from pathlib import Path
import calendar
import uuid
import os
import subprocess
import time

import pandas as pd

from .locking import instance_lock
from .masters import MasterService
from .scheduling import LIMA
from .tidb import CollectorError

SOURCES={'clearmechanic':'https://hondapanasanisidro.clearmechanic.com/dashboard',
    'cloudtalk':'https://dashboard.cloudtalk.io/menu/dashboard'}


@contextmanager
def normal_chrome(playwright,profile,visible):
    """Use the existing normal-Chrome/CDP method for the demonstrated 403 launch defect.

    An ephemeral port file from this newly owned process avoids V1's fixed CDP port and
    refuses stale/foreign browser connections. Only this process/profile is closed.
    """
    executable=Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe')
    if not executable.is_file():raise CollectorError('browser_launch')
    profile.mkdir(parents=True,exist_ok=True)
    startup=None
    if os.name=='nt':
        startup=subprocess.STARTUPINFO();startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW;startup.wShowWindow=1 if visible else 0
    started=time.time()
    process=subprocess.Popen([str(executable),f'--user-data-dir={profile}','--remote-debugging-address=127.0.0.1','--remote-debugging-port=0','--no-first-run','--no-default-browser-check','about:blank'],
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,startupinfo=startup)
    connection=None
    try:
        marker=profile/'DevToolsActivePort'
        for _ in range(60):
            if process.poll() is not None:raise CollectorError('browser_profile_busy')
            if marker.is_file() and marker.stat().st_mtime>=started:
                port=marker.read_text(encoding='utf-8').splitlines()[0]
                if port.isdigit() and 1024<=int(port)<=65535:break
            time.sleep(.25)
        else:raise CollectorError('browser_launch')
        connection=playwright.chromium.connect_over_cdp('http://127.0.0.1:'+port)
        if len(connection.contexts)!=1:raise CollectorError('browser_profile_scope')
        yield connection.contexts[0]
    finally:
        try:
            if connection:connection.close()
        finally:
            if process.poll() is None:
                process.terminate()
                try:process.wait(timeout=10)
                except subprocess.TimeoutExpired:raise CollectorError('browser_close') from None


@contextmanager
def browser(databases,source,*,visible=False,factory=None):
    if source not in SOURCES:raise ValueError('Unknown browser source')
    from playwright.sync_api import sync_playwright
    profile=(databases.root/'profiles'/source).resolve()
    if not profile.is_relative_to(databases.root.resolve()):raise CollectorError('browser_profile_scope')
    with instance_lock(databases.root/'job_locks'/('browser_'+source),timeout=0):
        with (factory or sync_playwright)() as playwright:
            if source=='clearmechanic' and factory is None:
                with normal_chrome(playwright,profile,visible) as context:
                    page=context.pages[0] if context.pages else context.new_page()
                    page.set_default_timeout(30000)
                    yield page
                return
            try:context=playwright.chromium.launch_persistent_context(user_data_dir=str(profile),channel='chrome',headless=not visible,accept_downloads=True,timezone_id='America/Lima')
            except Exception:raise CollectorError('browser_launch') from None
            try:
                page=context.pages[0] if context.pages else context.new_page()
                page.set_default_timeout(30000)
                yield page
            finally:context.close()


def authenticated(page,source):
    if source=='clearmechanic':
        import downloader
        if '403' in page.title() or 'forbidden' in page.title().lower() or page.locator('button').count()==0:return False
        try:downloader.validar_sesion(page)
        except RuntimeError:return False
        return page.url.startswith(SOURCES[source]) and '/login' not in page.url.lower()
    return page.url.startswith(SOURCES['cloudtalk']) and (page.locator('tbody tr').count()>0 or page.get_by_text('Tus llamadas aparecerán aquí.',exact=False).is_visible())


def authenticate(databases,source,*,factory=None):
    with browser(databases,source,visible=True,factory=factory) as page:
        response=page.goto(SOURCES[source],wait_until='domcontentloaded',timeout=60000)
        if response is not None and response.status==403:raise CollectorError('browser_access_denied')
        for _ in range(300):
            if authenticated(page,source):return
            page.wait_for_timeout(1000)
        raise CollectorError('browser_authentication')


def collect_autos(databases,*,clock=lambda:datetime.now(LIMA),browser_factory=browser):
    import downloader
    from .operational import AutosCache
    today=clock().astimezone(LIMA).date();year=today.year+int(today.month==12);month=today.month%12+1
    last=today.replace(year=year,month=month,day=min(today.day,calendar.monthrange(year,month)[1]))
    folder=(databases.root/'temp').resolve();folder.mkdir(parents=True,exist_ok=True)
    target=folder/('clear-'+uuid.uuid4().hex+'.xlsx')
    stage='navigation'
    try:
        with browser_factory(databases,'clearmechanic') as page:
            # Existing navigation/selector methods; suppress source URLs/DOM details in logs.
            with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
                try:downloader.abrir_reportes(page)
                except RuntimeError:
                    if not authenticated(page,'clearmechanic'):raise CollectorError('browser_authentication') from None
                    raise
                if '403' in page.title() or 'forbidden' in page.title().lower():raise CollectorError('browser_access_denied')
                if not authenticated(page,'clearmechanic'):raise CollectorError('browser_authentication')
                stage='date_selection'
                downloader.seleccionar_fecha_inicio(page=page,fecha_inicio=today)
                downloader.seleccionar_fecha_fin(page=page,fecha_fin=last)
                stage='report_selection'
                downloader.abrir_reporte_cgo(page)
                stage='download_event'
                with page.expect_download(timeout=60000) as download:
                    page.get_by_role('button',name='Descargar reporte',exact=True).click()
                # A fixed destination avoids trusting a source-supplied filename or URL.
                stage='download_save'
                download.value.save_as(str(target))
            if not target.is_file() or not 0<target.stat().st_size<=50*1024*1024:raise CollectorError('clearmechanic_export_bounds')
            stage='export_import'
            return AutosCache(databases).import_excel(target,clock())
    except CollectorError:raise
    except Exception:raise CollectorError('clearmechanic_'+stage,True) from None
    finally:
        if target.resolve().parent!=folder:raise CollectorError('browser_export_scope')
        target.unlink(missing_ok=True)


def cloudtalk_scope(databases,unit,days):
    masters=MasterService(databases,lambda:datetime.now(LIMA).timestamp());identifiers=set()
    with databases.connect('config') as connection:
        agents=[row[0] for row in connection.execute('SELECT a.id FROM agents a JOIN agent_authorized_units u ON u.agent_id=a.id WHERE a.active=1 AND u.unit=?',(unit,))]
        for day in days:
            relevant=[agent for agent in agents if masters.primary_unit(agent,day.isoformat())==unit]
            if not relevant:raise CollectorError('cloudtalk_agent_mapping_required')
            for agent in relevant:
                mappings=[row[0] for row in connection.execute("SELECT external_id FROM source_mappings WHERE source='cloudtalk' AND agent_id=? AND effective_from<=? AND (effective_to IS NULL OR effective_to>?)",(agent,day.isoformat(),day.isoformat()))]
                stable=[value for value in mappings if value.isdigit()]
                if not stable or not any(value.startswith('name:') for value in mappings):raise CollectorError('cloudtalk_agent_mapping_required')
                identifiers.update(int(value) for value in stable)
    if not 1<=len(identifiers)<=20:raise CollectorError('cloudtalk_agent_scope_bounds')
    return sorted(identifiers)


def cloudtalk_rows(page,identifiers,period,*,max_pages=50):
    from extraer_cloudtalk import esperar_historial,parsear_fila
    from .cloudtalk import RAW_COLUMNS
    records=[];seen=set()
    duration={'today':'0%20day','yesterday':'yesterday'}[period]
    agents='&'.join(f'agentIds={identifier}' for identifier in identifiers)
    for number in range(1,max_pages+1):
        page.goto(f"{SOURCES['cloudtalk']}?pageIndex={number}&{agents}&duration={duration}",wait_until='domcontentloaded',timeout=60000)
        if '/login' in page.url.lower() or 'dashboard.cloudtalk.io' not in page.url:raise CollectorError('browser_authentication')
        state=esperar_historial(page,timeout_ms=30000)
        if state=='VACIO':return pd.DataFrame(records,columns=RAW_COLUMNS+['canal_agente'])
        rows=page.locator('tbody tr');count=rows.count()
        if not 1<=count<=20:raise CollectorError('cloudtalk_page_contract')
        signature=(rows.nth(0).inner_text(),rows.nth(count-1).inner_text())
        if signature in seen:raise CollectorError('cloudtalk_repeated_page')
        seen.add(signature)
        records.extend(parsear_fila(rows.nth(index),number) for index in range(count))
        if count<20:return pd.DataFrame(records,columns=RAW_COLUMNS+['canal_agente'])
    raise CollectorError('cloudtalk_pagination_incomplete')


def collect_cloudtalk(databases,unit,*,clock=lambda:datetime.now(LIMA),browser_factory=browser):
    from .cloudtalk import CloudTalkCache
    today=clock().astimezone(LIMA).date();days=[today-timedelta(days=1),today]
    scopes=[cloudtalk_scope(databases,unit,[day]) for day in days]
    try:
        with browser_factory(databases,'cloudtalk') as page:
            frames=[cloudtalk_rows(page,identifiers,period) for identifiers,period in zip(scopes,('yesterday','today'))]
        return CloudTalkCache(databases).persist(pd.concat(frames,ignore_index=True),days,clock(),covered_units=[unit])
    except CollectorError:raise
    except Exception:raise CollectorError('cloudtalk_collection',True) from None


def collect(databases,source,unit='autos',*,clock=lambda:datetime.now(LIMA)):
    if source not in SOURCES or unit not in {'autos','motos'} or (source=='clearmechanic' and unit!='autos'):raise ValueError('Invalid source/unit')
    try:return collect_autos(databases,clock=clock) if source=='clearmechanic' else collect_cloudtalk(databases,unit,clock=clock)
    except Exception as error:
        code=error.code if isinstance(error,CollectorError) else 'browser_busy' if isinstance(error,TimeoutError) else 'browser_collection'
        if source=='clearmechanic':
            from .operational import AutosCache
            status='authentication' if code=='browser_authentication' else 'invalid_export' if code=='clearmechanic_export_bounds' else 'connection'
            AutosCache(databases).record_failure(clock(),status)
        else:
            with databases.connect(unit) as connection:
                connection.execute("INSERT INTO source_status(source,last_attempt_at,state,error_code) VALUES ('cloudtalk',?,'error',?) ON CONFLICT(source) DO UPDATE SET last_attempt_at=excluded.last_attempt_at,state='error',error_code=excluded.error_code",(clock().isoformat(),code));connection.commit()
        if isinstance(error,CollectorError):raise
        raise CollectorError(code,True) from None
