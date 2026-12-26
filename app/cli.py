"""Offline administration. See docs/DEPLOYMENT.md."""

import argparse
import getpass
import os
from pathlib import Path

from .core import DB, TOKEN, db, init
from .maintenance import backup, integrity, restore


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=["token", "verify", "restore", "backup", "check", "reset-password"],
    )
    parser.add_argument("archive", nargs="?", type=Path)
    args = parser.parse_args()
    if args.action == "token":
        if not TOKEN.is_file():
            parser.error("Setup is complete or the server has not started yet.")
        print(TOKEN.read_text())
        return
    if args.action in ("restore", "verify", "backup") and args.archive is None:
        parser.error("Supply archive path")
    if args.action in ("restore", "verify"):
        restore(args.archive, args.action == "verify")
        print("Backup " + ("restored" if args.action == "restore" else "verified"))
        return
    if not DB.exists():
        parser.error("No existing database")
    init()
    errors = []

    def emit(event: dict) -> None:
        if "error" in event:
            errors.append(event["error"])
            print(event["error"])

    if args.action == "backup":
        backup(args.archive, emit, lambda: False)
    elif args.action == "check":
        integrity(emit, lambda: False)
    elif args.action == "reset-password":
        from .http import hasher

        password = getpass.getpass("New password: ")
        if not 12 <= len(password) <= 512 or password != getpass.getpass("Repeat: "):
            parser.error("Passwords must match and be at least 12 characters.")
        with db(True) as c:
            if not c.execute("UPDATE users SET password=?", (hasher.hash(password),)).rowcount:
                parser.error("Complete setup first")
            c.execute("DELETE FROM sessions")
    if errors:
        raise SystemExit(1)
    print("Completed.")


if __name__ == "__main__":
    main()
