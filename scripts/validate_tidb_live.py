"""Owner-authorized D79 live diagnostics: fixed reads, sanitized results only."""
import argparse
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from cgo_v2.storage import DatabaseSet
from cgo_v2.tidb import (TiDBSettings,connect_source,ReadCursor,TLS_QUERY,GRANTS_QUERY,COLUMNS_QUERY,
                         SOURCE_FIELDS,verify_grants,bounded_query,CollectorError,MotosCollector,json_value)

BRANCHES = "SELECT id,code,name,timezone_name FROM branches ORDER BY id LIMIT 101"
INDEXES = "SELECT TABLE_NAME AS table_name,INDEX_NAME AS index_name,SEQ_IN_INDEX AS sequence_no,COLUMN_NAME AS column_name FROM information_schema.statistics WHERE table_schema=%s AND table_name IN ('appointments','branches') ORDER BY table_name,index_name,sequence_no"
STATS = ("SELECT COUNT(*) AS row_count,MIN(scheduled_date) AS first_date,MAX(scheduled_date) AS last_date,"
    "SUM(status='cancelled') AS cancelled,SUM(status='rescheduled') AS rescheduled,"
    "SUM(scheduled_time IS NULL) AS unknown_time,SUM(rescheduled_from_appointment_id IS NOT NULL) AS reschedule_links,"
    "COUNT(DISTINCT created_by_user_id) AS creator_ids,COUNT(DISTINCT legacy_created_by_name) AS legacy_creators,"
    "SUM(status NOT IN ('scheduled','cancelled','rescheduled')) AS unknown_status "
    "FROM appointments WHERE branch_id=%s AND scheduled_date>=%s AND scheduled_date<%s")
LINKS = ("SELECT COUNT(*) AS broken_links FROM appointments a LEFT JOIN appointments previous "
    "ON previous.id=a.rescheduled_from_appointment_id WHERE a.branch_id=%s AND a.scheduled_date>=%s "
    "AND a.scheduled_date<%s AND a.rescheduled_from_appointment_id IS NOT NULL AND previous.id IS NULL")
CREATORS = ("SELECT DISTINCT created_by_user_id FROM appointments WHERE branch_id=%s AND scheduled_date>=%s "
    "AND scheduled_date<%s AND created_by_user_id IS NOT NULL ORDER BY created_by_user_id LIMIT 501")


def validate(settings,today):
    started = time.monotonic()
    months = [date(2026,m,1) for m in range(1,13)] + [date(2027,1,1)]
    report = {"status":"NOT TESTED","source_environment":settings.source_environment,
        "account_mode":"D79 explicit elevated exception" if settings.allow_elevated_account else "dedicated read-only",
        "tls_certificate_verification":True,"tls_hostname_verification":True,
        "coverage_start":"2026-01-01","coverage_end_exclusive":"2027-01-01",
        "residual_risk":"Elevated mode has no database-enforced write protection" if settings.allow_elevated_account else None}
    with connect_source(settings) as connection:
        with connection.cursor() as raw:
            cursor = ReadCursor(raw,{TLS_QUERY,GRANTS_QUERY,COLUMNS_QUERY,INDEXES,BRANCHES,STATS,LINKS,CREATORS,"START TRANSACTION"})
            cursor.execute(TLS_QUERY)
            cipher = cursor.fetchone()
            if not cipher or not cipher.get("Value"):
                raise CollectorError("tls_required")
            report["tls_cipher"] = cipher["Value"]
            cursor.execute(GRANTS_QUERY)
            verify_grants([next(iter(row.values())) for row in cursor.fetchall()],settings.database,
                          allow_elevated_account=settings.allow_elevated_account)
            report["authentication_and_grants"] = "PASS — Live"
            cursor.execute(COLUMNS_QUERY,(settings.database,))
            columns = {(r["table_name"],r["column_name"]) for r in cursor.fetchall()}
            required = {("appointments",name) for name in SOURCE_FIELDS} | {("branches",n) for n in ("id","code","name","timezone_name")}
            if not required <= columns:
                raise CollectorError("schema")
            report["required_schema"] = "PASS — Live"
            cursor.execute(INDEXES,(settings.database,))
            report["indexes"] = cursor.fetchall()
            cursor.execute(BRANCHES)
            branches = cursor.fetchall()
            if not branches or len(branches) > 100:
                raise CollectorError("branch_bound_or_missing")
            if any(r["timezone_name"] != "America/Lima" for r in branches):
                raise CollectorError("branch_timezone_contract")
            report["workshops"] = branches
            report["coverage"] = []
            report["query_plans"] = []
            report["creator_ids"] = []
            creator_ids = set()
            sample = None
            cursor.execute("START TRANSACTION")
            try:
                for branch in branches:
                    query,params = bounded_query([int(branch["id"])],date(2026,12,1),date(2027,1,1),0,25)
                    plan_cursor = ReadCursor(raw,{"EXPLAIN " + query})
                    plan_cursor.execute("EXPLAIN " + query,params)
                    plan = plan_cursor.fetchall()
                    if not plan:
                        raise CollectorError("query_plan_unavailable")
                    report["query_plans"].append({"branch_id":branch["id"],"plan":plan})
                    for start,end in zip(months,months[1:]):
                        if time.monotonic()-started > 300:
                            raise CollectorError("diagnostic_time_bound",True)
                        params = (int(branch["id"]),start,end)
                        cursor.execute(STATS,params)
                        stats = cursor.fetchone()
                        cursor.execute(LINKS,params)
                        stats["broken_links"] = int(cursor.fetchone()["broken_links"])
                        for key,value in list(stats.items()):
                            if key not in {"first_date","last_date"}:
                                stats[key] = int(value or 0)
                        if stats["unknown_status"] or stats["broken_links"]:
                            raise CollectorError("status_or_lineage_contract")
                        report["coverage"].append({"branch_id":branch["id"],"month":start.strftime("%Y-%m"),**stats})
                        if stats["row_count"]:
                            cursor.execute(CREATORS,params)
                            ids = cursor.fetchall()
                            if len(ids) > 500:
                                raise CollectorError("creator_id_bound")
                            creator_ids.update(int(r["created_by_user_id"]) for r in ids)
                            if stats["first_date"] <= today:
                                sample = (int(branch["id"]),stats["first_date"])
            finally:
                connection.rollback()
    report["creator_ids"] = sorted(creator_ids)
    report["missing_branch_months"] = [{"branch_id":r["branch_id"],"month":r["month"]} for r in report["coverage"] if not r["row_count"]]
    report["history_completeness"] = "Observed month counts do not prove completeness against an independent source"
    if sample:
        with tempfile.TemporaryDirectory(prefix="cgo-v2-tidb-live-") as folder:
            databases = DatabaseSet(Path(folder))
            databases.initialize()
            branch,day = sample
            result = MotosCollector(databases,settings).collect([branch],day,day+timedelta(days=1),datetime.now(timezone.utc),page_size=25,max_rows=10000)
            report["collector_compatibility"] = {"status":"PASS — Live","branch_id":branch,"date":day,"rows":result["rows"],"temporary_cache_removed":True}
    else:
        report["collector_compatibility"] = {"status":"BLOCKED","reason":"No historical sample found"}
    report["status"] = "PASS — Live" if sample else "BLOCKED"
    report["duration_seconds"] = round(time.monotonic()-started,3)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--credentials",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path)
    args = parser.parse_args()
    try:
        settings = TiDBSettings.from_file(args.credentials)
        report = validate(settings,date(2026,12,13))
    except CollectorError as error:
        # Never print raw driver errors, connection strings, grants or secrets.
        print(json.dumps({"status":"BLOCKED" if error.recoverable else "FAIL","error_code":error.code}))
        raise SystemExit(2)
    args.out.write_text(json.dumps(report,default=json_value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"status":report["status"],"workshops":len(report["workshops"]),
        "rows_2026":sum(r["row_count"] for r in report["coverage"]),"missing_branch_months":len(report["missing_branch_months"]),
        "collector_compatibility":report["collector_compatibility"],"duration_seconds":report["duration_seconds"]},default=json_value))


if __name__ == "__main__":
    main()
