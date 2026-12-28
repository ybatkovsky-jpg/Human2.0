#!/usr/bin/env python3
"""Make a plain (unencrypted) local snapshot of the project on a separate disk.

The snapshot is an ordinary folder tree with a SHA-256 manifest. No passwords,
no encryption, no network. Excludes local virtual environments and caches.

Example:
    python scripts/backup_local.py --target D:\\Human2.0-backup --label 2026-12-28_stage0_initial
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_DIRS = {
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".ipynb_checkpoints",
    "node_modules",
}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, help="backup base directory, outside the repo")
    parser.add_argument("--label", default=None, help="snapshot label (default: UTC timestamp)")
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
    if not readme.exists():
        readme.write_text(
            "Резервные копии Human2.0 — обычные незашифрованные папки.\n"
            "Открываются Проводником Windows; пароль не нужен.\n"
            "Выберите папку snapshots\\<дата>\\repo — внутри копия репозитория.\n"
            "manifest.json и SHA256SUMS.txt — список файлов и контрольные суммы.\n"
            "Восстановление: скопировать папку repo в новое место.\n",
            encoding="utf-8",
        )

    print(f"Snapshot: {snapshot}")
    print(f"Files: {len(files)}, bytes: {total_bytes}, encrypted: no")
    print("SHA-256 verified for each copied file.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
