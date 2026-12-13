"""New bounded service-category evidence, no customer/agent records or source mutations."""
import argparse
from datetime import date,datetime,timezone
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from cgo_v2.tidb import TiDBSettings,connect_source,ReadCursor,TLS_QUERY,CollectorError

QUERY="""SELECT (legacy_id_lg IS NOT NULL) AS imported,
    service_level_1_snapshot AS level_1,service_level_2_snapshot AS level_2,
    service_level_3_snapshot AS level_3,call_direction,COUNT(*) AS row_count
    FROM appointments WHERE branch_id IN (%s,%s) AND scheduled_date>=%s AND scheduled_date<%s
    GROUP BY imported,service_level_1_snapshot,service_level_2_snapshot,
    service_level_3_snapshot,call_direction ORDER BY row_count DESC LIMIT 101"""


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--credentials',required=True,type=Path);parser.add_argument('--out',required=True,type=Path)
    args=parser.parse_args();started=time.monotonic()
    try:
        settings=TiDBSettings.from_file(args.credentials)
        with connect_source(settings) as connection:
            with connection.cursor() as raw:
                cursor=ReadCursor(raw,{TLS_QUERY,'EXPLAIN '+QUERY,QUERY})
                cursor.execute(TLS_QUERY)
                if not cursor.fetchone().get('Value'): raise CollectorError('tls_required')
                params=(2,4,date(2026,11,1),date(2026,12,1))
                cursor.execute('EXPLAIN '+QUERY,params)
                if not cursor.fetchall(): raise CollectorError('query_plan_unavailable')
                cursor.execute(QUERY,params);groups=cursor.fetchall()
                if len(groups)>100: raise CollectorError('diagnostic_group_bound')
        result={'status':'PASS — Live','observed_at':datetime.now(timezone.utc).isoformat(),
            'scope':{'branches':[2,4],'from':'2026-11-01','to_exclusive':'2026-12-01'},
            'service_groups':groups,'duration_seconds':round(time.monotonic()-started,3),
            'limitations':'Service/category aggregates only; not appointment/identity completeness or business-rule approval.'}
        args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({'status':result['status'],'groups':len(groups),'duration_seconds':result['duration_seconds']}))
    except CollectorError as error:
        print(json.dumps({'status':'BLOCKED','error_code':error.code}));raise SystemExit(2) from None


if __name__=='__main__':main()
