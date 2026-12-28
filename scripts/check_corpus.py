#!/usr/bin/env python3
"""Check corpus completeness: manifest files vs PostgreSQL SHA-256 records.

Example:
    python scripts/check_corpus.py
    python scripts/check_corpus.py --manifest <local-manifest.json> \
        --directory "\\\\host\\share\\folder1" --directory "\\\\host\\share\\folder2"

Exit code 0 only when every manifest file exists, is ingested with matching
SHA-256, and no extra files of the selected extensions are found in the
optional directories. Paths from the manifest are never printed; only
source_keys, file names and counts are shown.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Iterable

import psycopg

DSN = os.environ.get("H2_DSN", "postgresql://postgres@127.0.0.1:55432/human2")


def default_manifest() -> Path:
    if os.name == "nt":
        return Path(os.environ["LOCALAPPDATA"]) / "Human2.0" / "fresco_manifest.json"
    return Path.home() / ".local" / "share" / "Human2.0" / "fresco_manifest.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalized(path: Path) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=str(default_manifest()))
    parser.add_argument(
        "--directory",
        action="append",
        dest="directories",
        default=[],
        help="directory to scan for unregistered files (repeatable)",
    )
    parser.add_argument(
        "--extensions",
        default=".pdf",
        help="comma-separated extensions for the directory scan (default: .pdf)",
    )
    parser.add_argument("--dsn", default=DSN)
    args = parser.parse_args(list(argv) if argv is not None else None)

    manifest_path = Path(args.manifest)
    if not manifest_path.exists():
        raise SystemExit(f"manifest not found: {manifest_path}")
    items = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    extensions = {ext.strip().lower() for ext in args.extensions.split(",") if ext.strip()}
    manifest_paths = {normalized(Path(item["path"])) for item in items}
    problems = 0

    with psycopg.connect(args.dsn) as con:
        db = {
            row[0]: {"sha256": row[1], "size": row[2], "pages": row[3]}
            for row in con.execute(
                """
                SELECT s.source_key, sf.sha256, sf.size_bytes, sf.page_count
                FROM source s JOIN source_file sf ON sf.source_id = s.id
                """
            )
        }
        manifest_keys = {item["source_key"] for item in items}
        for key in sorted(set(db) - manifest_keys):
            print(f"IN_DB_NOT_IN_MANIFEST {key}")
        unique_keys = len(manifest_keys)
        duplicates = len(items) - unique_keys
        if duplicates:
            problems += 1
            print(f"DUPLICATE_MANIFEST_KEYS {duplicates}")
        for item in items:
            key = item["source_key"]
            path = Path(item["path"])
            if not path.exists():
                problems += 1
                print(f"MISSING_FILE {key} ({path.name})")
                continue
            digest = sha256_file(path)
            row = db.get(key)
            if row is None:
                problems += 1
                print(f"NOT_INGESTED {key} ({path.name}) sha256={digest[:12]}")
            elif row["sha256"] != digest:
                problems += 1
                print(f"SHA_MISMATCH {key} ({path.name})")
            else:
                print(
                    f"OK {key} | {path.name} | sha256={digest[:12]} | "
                    f"pages={row['pages']}"
                )

        unregistered = []
        for directory in args.directories:
            root = Path(directory)
            if not root.exists():
                problems += 1
                print(f"MISSING_DIRECTORY {directory}")
                continue
            for path in sorted(root.rglob("*")):
                if not path.is_file() or path.suffix.lower() not in extensions:
                    continue
                if normalized(path) not in manifest_paths:
                    unregistered.append(path)
        for path in unregistered:
            problems += 1
            print(f"UNREGISTERED_FILE {path.name} ({path.stat().st_size} bytes)")
        print(
            f"summary: manifest_entries={len(items)} unique_keys={unique_keys} "
            f"db_sources={len(db)} unregistered_files={len(unregistered)} problems={problems}"
        )
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
