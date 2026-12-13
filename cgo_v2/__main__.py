"""Manual host commands; never store credentials in command arguments."""
import argparse
import getpass
import sqlite3
from contextlib import closing
from pathlib import Path

from .auth import AccessError, IdentityService
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from .storage import DatabaseSet


def main():
    parser = argparse.ArgumentParser(description="CGO V2 isolated instance administration")
    parser.add_argument("command", choices=["initialize", "bootstrap", "backup", "restore"])
    parser.add_argument("--instance", required=True, type=Path)
    parser.add_argument("--backup", type=Path, help="Backup destination, or verified source for restore")
    parser.add_argument("--confirm-instance", help="Required for restore: exact absolute instance path")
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
