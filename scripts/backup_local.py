#!/usr/bin/env python3
"""Make a plain (unencrypted) local snapshot of the project on a separate disk.

The snapshot is an ordinary folder tree with a SHA-256 manifest. No passwords,
no encryption, no network. Excludes local virtual environments and caches.

Example:
    python scripts/backup_local.py --target D:\\Human2.0-backup --label 2026-12-28_stage0_initial
    python scripts/backup_local.py --target D:\\Human2.0-backup --label 2026-12-28_claims --with-db

--with-db additionally runs pg_dump (custom format) for the local human2
database and verifies the archive with pg_restore --list.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_DIRS = {
    ".venv",
    "venv",
    "data",
    "library",
    "models",
    "backups",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".ipynb_checkpoints",
    "node_modules",
}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".log", ".tmp"}
EXCLUDED_NAMES = {"Thumbs.db", ".DS_Store"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_excluded(relative: Path) -> bool:
    if any(
        part in EXCLUDED_DIRS or part.startswith(".venv-")
        for part in relative.parts[:-1]
    ):
        return True
    if relative.suffix.lower() in EXCLUDED_SUFFIXES:
        return True
    return relative.name in EXCLUDED_NAMES


def collect_files(root: Path) -> list[Path]:
    return sorted(
        path.relative_to(root)
        for path in root.rglob("*")
        if path.is_file() and not is_excluded(path.relative_to(root))
    )


def pg_binary(name: str) -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Human2.0"
    else:
        base = Path(os.environ.get("H2_PG_BASE", Path.home() / ".local" / "share" / "human2"))
    bindir = Path(os.environ.get("H2_PG_BIN", str(base / "runtime" / "pg" / "Library" / "bin")))
    path = bindir / (name + ".exe" if os.name == "nt" else name)
    if not path.exists():
        raise SystemExit(f"PostgreSQL tool not found: {path}")
    return path


def dump_database(snapshot: Path) -> dict:
    """Create a plain pg_dump custom-format archive and verify it with pg_restore --list."""
    pg_dump = pg_binary("pg_dump")
    pg_restore = pg_binary("pg_restore")
    port = os.environ.get("H2_PGPORT", "55432")
    database = os.environ.get("H2_PGDATABASE", "human2")
    user = os.environ.get("H2_PGUSER", "postgres")
    dump_path = snapshot / f"{database}.dump"
    command = [
        str(pg_dump),
        "--format=custom",
        "--no-owner",
        "--no-privileges",
        "--file",
        str(dump_path),
        "--host",
        "127.0.0.1",
        "--port",
        port,
        "--username",
        user,
        "--dbname",
        database,
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=1800,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"pg_dump failed ({result.returncode}): {(result.stderr or result.stdout)[-2000:]}"
        )
    check = subprocess.run(
        [str(pg_restore), "--list", str(dump_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )
    if check.returncode != 0 or not check.stdout.strip():
        raise SystemExit(
            f"pg_restore --list failed ({check.returncode}): {(check.stderr or check.stdout)[-2000:]}"
        )
    version = subprocess.run(
        [str(pg_dump), "--version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    ).stdout.strip()
    return {
        "file": dump_path.name,
        "format": "pg_dump custom (pg_restore)",
        "database": database,
        "bytes": dump_path.stat().st_size,
        "sha256": sha256(dump_path),
        "tool": version,
        "verified_with": "pg_restore --list",
        "encrypted": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, help="backup base directory, outside the repo")
    parser.add_argument("--label", default=None, help="snapshot label (default: UTC timestamp)")
    parser.add_argument(
        "--with-db",
        action="store_true",
        help="also dump the local PostgreSQL database with pg_dump (custom format)",
    )
    args = parser.parse_args()

    target = Path(args.target).expanduser().resolve()
    source = ROOT.resolve()
    try:
        target.relative_to(source)
        raise SystemExit("Target must not be inside the repository.")
    except ValueError:
        pass
    if target == source:
        raise SystemExit("Target must be outside the repository.")

    label = args.label or datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S")
    if any(part in {"", ".", ".."} for part in label.replace("\\", "/").split("/")):
        raise SystemExit("Unsafe snapshot label.")
    snapshot = target / "snapshots" / label
    destination = snapshot / "repo"
    if snapshot.exists():
        raise SystemExit(f"Snapshot already exists: {snapshot}")

    files = collect_files(source)
    destination.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, str] = {}
    total_bytes = 0

    for relative in files:
        src = source / relative
        dst = destination / relative
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        src_hash = sha256(src)
        dst_hash = sha256(dst)
        if src_hash != dst_hash:
            print(f"ERROR: hash mismatch for {relative}", file=sys.stderr)
            return 1
        manifest[relative.as_posix()] = src_hash
        total_bytes += dst.stat().st_size

    database = dump_database(snapshot) if args.with_db else None
    if database:
        print(
            f"Database dump: {database['file']} ({database['bytes']} bytes, "
            f"SHA-256 {database['sha256'][:16]}…) — verified with pg_restore --list"
        )

    (snapshot / "manifest.json").write_text(
        json.dumps(
            {
                "created_utc": datetime.now(timezone.utc).isoformat(),
                "label": label,
                "source": str(source),
                "snapshot_repo": str(destination),
                "file_count": len(files),
                "total_bytes": total_bytes,
                "encrypted": False,
                "excluded_dirs": sorted(EXCLUDED_DIRS),
                "database": database,
                "sha256": manifest,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (snapshot / "SHA256SUMS.txt").write_text(
        "".join(f"{digest}  {path}\n" for path, digest in manifest.items()),
        encoding="utf-8",
    )

    readme = target / "README.txt"
    db_note = (
        "\nЕсли в снимке есть файл human2.dump — это незашифрованный дамп PostgreSQL\n"
        "(pg_dump, custom format). Проверка: pg_restore --list human2.dump.\n"
        "Восстановление БД: pg_restore --clean --if-exists --no-owner --no-privileges "
        "-h 127.0.0.1 -p 55432 -U postgres -d human2 human2.dump\n"
    )
    base_note = (
        "Резервные копии Human2.0 — обычные незашифрованные папки.\n"
        "Открываются Проводником Windows; пароль не нужен.\n"
        "Выберите папку snapshots\\<дата>\\repo — внутри копия репозитория.\n"
        "manifest.json и SHA256SUMS.txt — список файлов и контрольные суммы.\n"
        "Восстановление: скопировать папку repo в новое место.\n"
    )
    if not readme.exists():
        readme.write_text(base_note + (db_note if args.with_db else ""), encoding="utf-8")
    elif args.with_db and "pg_restore" not in readme.read_text(encoding="utf-8", errors="ignore"):
        with readme.open("a", encoding="utf-8") as handle:
            handle.write(db_note)

    print(f"Snapshot: {snapshot}")
    print(f"Files: {len(files)}, bytes: {total_bytes}, encrypted: no")
    print("SHA-256 verified for each copied file.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
