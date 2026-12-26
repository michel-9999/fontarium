"""Non-destructive checks run as the container user before first launch."""

import json
import os
import shutil
import sqlite3
import tempfile

from . import core, ingest


def main() -> None:
    core.validate_environment()
    if not shutil.which("git"):
        raise RuntimeError("The image must include Git.")
    for directory in (core.CONFIG, core.LIB):
        if not directory.is_dir():
            raise OSError(f"{directory} is missing")
        with tempfile.TemporaryFile(dir=directory) as out:
            out.write(b"Fontarium")
            out.flush()
            os.fsync(out.fileno())
    if not core.INBOX.is_dir() or not os.access(core.INBOX, os.R_OK | os.X_OK):
        raise OSError("The mounted inbox is unreadable.")
    with sqlite3.connect(":memory:") as connection:
        connection.execute("CREATE VIRTUAL TABLE check_fts USING fts5(title)")
        connection.execute("SELECT json_array(1)").fetchone()
    with tempfile.TemporaryFile() as output:
        source = core.ROOT / "frontend/dist/fonts/Inter.woff2"
        ingest._worker(source, output, "inspect", 0, lambda: False)
        if not json.load(output)["faces"]:
            raise ValueError("The parser could not read the bundled font.")
    print("Storage, Git, SQLite and the sandboxed font parser passed.")


if __name__ == "__main__":
    main()
