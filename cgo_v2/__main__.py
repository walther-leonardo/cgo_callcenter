"""Manual host commands; never store credentials in command arguments."""
import argparse
import getpass
import sqlite3
from datetime import datetime, date, timezone
from contextlib import closing
from pathlib import Path

from .auth import AccessError, IdentityService
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from .storage import DatabaseSet


def main():
    parser = argparse.ArgumentParser(description="CGO V2 isolated instance administration")
    parser.add_argument("command", choices=["initialize", "bootstrap", "backup", "restore", "import-autos", "import-cloudtalk", "collect-motos", "worker", "push-key", "reconcile-commissions", "refresh-autos-history", "refresh-motos-history",'authenticate-browser','collect-browser'])
    parser.add_argument("--instance", required=True, type=Path)
    parser.add_argument("--backup", type=Path, help="Backup destination, or verified source for restore")
    parser.add_argument("--confirm-instance", help="Required for restore: exact absolute instance path")
    parser.add_argument("--file", type=Path, help="Read-only ClearMechanic report export")
    parser.add_argument("--observed-at", help="Actual export observation ISO timestamp including UTC offset")
    parser.add_argument("--credentials",type=Path,help="TiDB-only local .env file; dedicated read-only default or explicit D79 exception, kept outside Git")
    parser.add_argument("--databricks-config",type=Path,help="Ignored endpoint-only Databricks configuration; interactive host OAuth")
    parser.add_argument("--push-config",type=Path,help="Ignored VAPID-only local configuration")
    parser.add_argument("--branch-id",type=int,action="append",help="Explicit verified source branch ID; repeat as needed")
    parser.add_argument("--from-date",type=date.fromisoformat)
    parser.add_argument("--to-date",type=date.fromisoformat,help="Exclusive range end; at most 31 days per collection")
    parser.add_argument("--unit",choices=["autos","motos"])
    parser.add_argument("--covered-unit",choices=["autos","motos"],action="append",help="CloudTalk units with verified complete day coverage; repeat only if both are complete")
    parser.add_argument("--agent-id",type=int)
    parser.add_argument("--month",help="Configured commission month YYYY-MM, November 2026 onward")
    parser.add_argument('--source',choices=['clearmechanic','cloudtalk'])
    parser.add_argument('--browser-collectors',action='store_true',help='Explicitly enable isolated V2 scheduled source browsers')
    args = parser.parse_args()
    root = args.instance.resolve()
    legacy = Path(__file__).resolve().parents[1] / "data"
    if root == legacy or root.is_relative_to(legacy):
        parser.error("Use an independent V2 directory outside legacy data")
    databases = DatabaseSet(root)
    if args.command == "initialize":
        databases.initialize()
        print("Isolated V2 database set initialized; no source connection performed.")
    elif args.command == "bootstrap":
        username = input("Superadmin username: ").strip()
        password = getpass.getpass("Temporary password (12–256 characters): ")
        if password != getpass.getpass("Confirm password: "):
            parser.error("Passwords differ")
        IdentityService(databases).bootstrap(username, password)
        print("Superadmin created; password change required at first login.")
    elif args.command == "import-autos":
        from .operational import AutosCache
        if args.file is None or args.observed_at is None:
            parser.error("--file and actual --observed-at including timezone are required")
        try:
            observed = datetime.fromisoformat(args.observed_at)
            if observed.tzinfo is None:
                raise ValueError
        except ValueError:
            parser.error("Observation timestamp must include timezone")
        cache = AutosCache(databases)
        try:
            snapshot = cache.import_excel(args.file,observed)
        except (ValueError,OSError):
            cache.record_failure(observed,"invalid_export")
            raise RuntimeError("Export rejected; prior valid cache preserved. Verify file/header/observation contract locally.") from None
        print(f"Isolated Autos cache persisted, version {snapshot}; no browser or source writes.")
    elif args.command == "import-cloudtalk":
        import pandas as pd
        from datetime import timedelta
        from .cloudtalk import CloudTalkCache
        if not args.file or not args.observed_at or not args.covered_unit or not args.from_date or not args.to_date or not 1<=(args.to_date-args.from_date).days<=2:
            parser.error("--file, actual --observed-at, --covered-unit and a one/two-day --from-date/--to-date range are required")
        try:
            observed = datetime.fromisoformat(args.observed_at)
            if observed.tzinfo is None: raise ValueError
            raw = pd.read_csv(args.file,dtype=str,keep_default_na=False)
            result = CloudTalkCache(databases).persist(raw,[args.from_date+timedelta(days=i) for i in range((args.to_date-args.from_date).days)],observed,covered_units=args.covered_unit)
        except (ValueError,OSError):
            raise RuntimeError("CloudTalk export rejected; prior valid cache preserved. Check local dates/headers/observation.") from None
        print(f"Local CloudTalk cache updated; {len(result['unmapped_identifiers'])} identifiers need manual mapping. No browser or legacy database opened.")
    elif args.command == "collect-motos":
        from .tidb import TiDBSettings, MotosCollector
        if not args.credentials or not args.branch_id or not args.from_date or not args.to_date:
            parser.error("--credentials, --branch-id, --from-date and --to-date are required")
        settings = TiDBSettings.from_file(args.credentials)
        result = MotosCollector(databases,settings).collect(args.branch_id,args.from_date,args.to_date,datetime.now(timezone.utc))
        print(f"Complete bounded Motos raw snapshot persisted locally: {result['rows']} rows; no analytical projection until mappings validated.")
    elif args.command in {"refresh-autos-history","refresh-motos-history"}:
        from .databricks_session import DatabricksSettings,oauth_connection
        from .historical import refresh_autos,prepare_autos,refresh_motos,prepare_motos
        from .tidb import CollectorError,TiDBSettings
        if not args.databricks_config or not args.from_date or not args.to_date:
            parser.error("--databricks-config, --from-date and --to-date are required")
        try:
            motos=args.command=='refresh-motos-history'
            prepared=(prepare_motos if motos else prepare_autos)(databases,args.from_date,args.to_date)
            if motos and not args.credentials:parser.error("--credentials required for Motos history")
            tidb=TiDBSettings.from_file(args.credentials) if motos else None
            settings=DatabricksSettings.from_file(args.databricks_config)
            print("Databricks host OAuth may require browser sign-in. Only bounded read queries will run.",flush=True)
            with oauth_connection(settings) as connection:
                result=refresh_motos(databases,connection,tidb,args.from_date,args.to_date,prepared=prepared) if motos else refresh_autos(databases,connection,args.from_date,args.to_date,prepared=prepared)
        except CollectorError as error:
            print(f"Historical refresh blocked: {error.code}. Previous cache preserved.")
            raise SystemExit(2) from None
        print(f"Historical {'Motos' if motos else 'Autos'} cache reconciled: {result['rows']} rows, {result['manual_review']} review flags, {result['context_rounds']} context rounds. No source writes.")
    elif args.command == "reconcile-commissions":
        from .commission_reconciliation import reconcile_month
        if not args.unit or not args.agent_id or not args.month:
            parser.error("--unit, --agent-id and --month are required")
        result = reconcile_month(databases,args.unit,args.agent_id,args.month)
        print(f"Local reconciliation: {result['state']}; unchanged={result['unchanged']}. No source queries or closing performed.")
    elif args.command in {'authenticate-browser','collect-browser'}:
        from .browser_collectors import authenticate,collect
        from .tidb import CollectorError
        if not args.source:parser.error('--source required')
        if args.command=='collect-browser' and args.source=='cloudtalk' and not args.unit:parser.error('--unit required for CloudTalk')
        try:
            if args.command=='authenticate-browser':
                print('Complete sign-in in the separate V2 Chrome window; waiting up to five minutes. No password is read by CGO.',flush=True)
                authenticate(databases,args.source)
                print('Separate V2 browser session authenticated and closed; profile retained locally.')
            else:
                collect(databases,args.source,args.unit or 'autos')
                print('Complete source read persisted in isolated V2 cache; no V1 profile/source writes.')
        except CollectorError as error:
            print(f'Browser source blocked: {error.code}. Previous valid cache preserved.');raise SystemExit(2) from None
    elif args.command == "worker":
        from .worker import run
        run(databases,args.credentials,args.push_config,args.databricks_config,args.browser_collectors)
    elif args.command == "push-key":
        from .push_delivery import generate_key
        generate_key(root / "push_keys" / "private.pem")
        print("Local VAPID key created; keep private.pem outside Git. Existing key is never overwritten.")
    else:
        if args.backup is None:
            parser.error("--backup is required")
        if args.command == "restore" and args.confirm_instance != str(root):
            parser.error("Confirm the exact absolute isolated instance with --confirm-instance")
        username = input("Superadmin username: ").strip()
        password = getpass.getpass("Current password: ")
        marker = root / "RESTORE_INCOMPLETE"
        auth_root = Path(marker.read_text(encoding="utf-8")) if marker.exists() else root
        # Read-only authentication: never mutate an immutable recovery backup.
        path = auth_root / "config.db"
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as connection:
            row = connection.execute(
                "SELECT password_hash,role,active,must_change_password FROM users WHERE username=? COLLATE NOCASE",
                (username,),
            ).fetchone()
        try:
            valid = row and row[1] == "superadmin" and row[2] and not row[3] and PasswordHasher().verify(row[0],password)
        except (VerificationError, InvalidHashError):
            valid = False
        if not valid:
            raise AccessError(403, "Active Superadmin with completed first password change required")
        if args.command == "backup":
            databases.backup(args.backup)
            print("Complete local backup verified; protect its account and business data.")
        else:
            databases.restore(args.backup)
            print("Complete set restored; human sessions and TV credentials revoked. Sign in again.")


if __name__ == "__main__":
    main()
