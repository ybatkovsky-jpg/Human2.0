#!/usr/bin/env python3
"""Apply SQL migrations from infra/migrations to the local Human2 database."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "infra" / "migrations"
DEFAULT_DSN = "postgresql://postgres@127.0.0.1:55432/human2"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dsn", default=os.environ.get("H2_DSN", DEFAULT_DSN))
    args = parser.parse_args()

    with psycopg.connect(args.dsn, autocommit=True) as con:
        with con.transaction():
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version text PRIMARY KEY,
                    applied_at timestamptz NOT NULL DEFAULT now()
                )
                """
            )
        applied = {row[0] for row in con.execute("SELECT version FROM schema_migrations")}
        for path in sorted(MIGRATIONS.glob("*.sql")):
            version = path.name
            if version in applied:
                print(f"skip {version} (already applied)")
                continue
            sql = path.read_text(encoding="utf-8-sig")
            with con.transaction():
                con.execute(sql)
                con.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
            print(f"applied {version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
