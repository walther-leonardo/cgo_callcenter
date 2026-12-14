"""Host diagnostic: control labels only, never input values, page text or customer rows."""
import argparse
from contextlib import redirect_stdout,redirect_stderr
from io import StringIO
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from cgo_v2.browser_collectors import browser,authenticated
from cgo_v2.storage import DatabaseSet
import downloader

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--instance',required=True,type=Path);args=parser.parse_args()
    with browser(DatabaseSet(args.instance),'clearmechanic') as page:
        failures=[]
        page.on('requestfailed',lambda request:failures.append(request.failure))
        with redirect_stdout(StringIO()),redirect_stderr(StringIO()):downloader.abrir_reportes(page)
        try:page.wait_for_function("document.querySelectorAll('button').length>0",timeout=30000)
        except Exception:pass
        if not authenticated(page,'clearmechanic'):raise RuntimeError('Authentication required')
        controls=page.evaluate("""() => ({
          buttons: Array.from(document.querySelectorAll('button')).map(e=>({aria:e.getAttribute('aria-label'),title:e.getAttribute('title'),text:e.innerText.slice(0,70),visible:!!(e.offsetWidth||e.offsetHeight)})),
          inputs: Array.from(document.querySelectorAll('input')).map(e=>({type:e.type,placeholder:e.getAttribute('placeholder'),'aria-label':e.getAttribute('aria-label')}))
        })""")
        controls['document']=page.evaluate("() => ({ready:document.readyState,title:document.title,elements:document.body.children.length,scripts:document.scripts.length})")
        controls['network_failures']=failures
        print(json.dumps(controls,ensure_ascii=False))

if __name__=='__main__':main()
