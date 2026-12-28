#!/usr/bin/env python3
"""Control the project's portable PostgreSQL+pgvector on native Windows.

Defaults (can be overridden with H2_PG_BIN, H2_PGDATA, H2_PGPORT):
  binaries: %LOCALAPPDATA%\\Human2.0\\runtime\\pg\\Library\\bin
  data:     %LOCALAPPDATA%\\Human2.0\\pgdata
  port:     55432 (localhost only)

Usage:
  python scripts/pg_local.py status
  python scripts/pg_local.py start
  python scripts/pg_local.py stop
  python scripts/pg_local.py init
  python scripts/pg_local.py url
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

if os.name == "nt":
    BASE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Human2.0"
else:
    BASE = Path(os.environ.get("H2_PG_BASE", Path.home() / ".local" / "share" / "human2"))

BINDIR = Path(os.environ.get("H2_PG_BIN", str(BASE / "runtime" / "pg" / "Library" / "bin")))
PGDATA = Path(os.environ.get("H2_PGDATA", str(BASE / "pgdata")))
LOG = Path(os.environ.get("H2_PGLOG", str(BASE / "postgres.log")))
PORT = os.environ.get("H2_PGPORT", "55432")
DB_NAME = os.environ.get("H2_PGDATABASE", "human2")


def exe(name: str) -> str:
    path = BINDIR / (name + ".exe" if os.name == "nt" else name)
    if not path.exists():
        raise SystemExit(f"PostgreSQL binary not found: {path}")
    return str(path)


def run(args: list[str], timeout: int = 30) -> int:
    # pg_ctl starts a daemon; DEVNULL prevents inherited pipes from keeping
    # the caller waiting for EOF.
    result = subprocess.run(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=timeout,
    )
    return result.returncode


def is_ready() -> bool:
    return run([exe("pg_isready"), "-h", "127.0.0.1", "-p", PORT, "-U", "postgres"]) == 0


def main() -> int:
    action = sys.argv[1] if len(sys.argv) > 1 else "status"
    if action == "url":
        print(f"postgresql://postgres@127.0.0.1:{PORT}/{DB_NAME}")
        return 0
    if action == "status":
        ready = is_ready()
        print(f"postgres {PORT}: {'RUNNING' if ready else 'not running'}")
        print(f"data: {PGDATA}")
        return 0 if ready else 1
    if action == "init":
        if (PGDATA / "PG_VERSION").exists():
            print(f"already initialized: {PGDATA}")
            return 0
        PGDATA.parent.mkdir(parents=True, exist_ok=True)
        code = run([exe("initdb"), "-D", str(PGDATA), "-U", "postgres", "-A", "trust", "-E", "UTF8", "--locale=C"], timeout=120)
        print(f"initdb: {'OK' if code == 0 else 'FAILED (' + str(code) + ')'}")
        return code
    if action == "start":
        if is_ready():
            print(f"postgres {PORT}: already running")
            return 0
        if not (PGDATA / "PG_VERSION").exists():
            print("pgdata is not initialized; run: python scripts/pg_local.py init")
            return 1
        LOG.parent.mkdir(parents=True, exist_ok=True)
        code = run(
            [
                exe("pg_ctl"),
                "-D",
                str(PGDATA),
                "-l",
                str(LOG),
                "-o",
                f"-p {PORT} -c listen_addresses=127.0.0.1",
                "-w",
                "start",
            ],
            timeout=60,
        )
        for _ in range(20):
            if is_ready():
                print(f"postgres {PORT}: started")
                return 0
            time.sleep(0.5)
        print(f"postgres start failed; see {LOG}")
        return 1
    if action == "stop":
        if not (PGDATA / "PG_VERSION").exists() or not is_ready():
            print("postgres is not running")
            return 0
        code = run([exe("pg_ctl"), "-D", str(PGDATA), "-m", "fast", "-w", "stop"], timeout=60)
        print(f"postgres stop: {'OK' if code == 0 else 'FAILED (' + str(code) + ')'}")
        return code
    raise SystemExit(__doc__)


if __name__ == "__main__":
    raise SystemExit(main())
