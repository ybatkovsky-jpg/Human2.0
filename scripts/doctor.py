#!/usr/bin/env python3
"""Stage 0 environment check for Human2.0.

Standard library only. Prints OK / WARN / FAIL lines and a JSON report with
--json. Use --strict to exit non-zero when any FAIL is present.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS: list[dict[str, str]] = []


def add(name: str, status: str, detail: str) -> None:
    RESULTS.append({"check": name, "status": status, "detail": detail})


def run(args: list[str], timeout: int = 20) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        capture_output=True,
        timeout=timeout,
        cwd=str(ROOT),
    )


def output_text(process: subprocess.CompletedProcess) -> str:
    raw = (process.stdout or b"") + (process.stderr or b"")
    if b"\x00" in raw:
        return raw.decode("utf-16-le", errors="ignore").replace("\x00", "")
    return raw.decode("utf-8", errors="ignore")


def check_windows() -> None:
    try:
        is_admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
        add("admin_rights", "OK" if is_admin else "WARN", f"is_admin={is_admin}")
    except Exception as exc:  # pragma: no cover - Windows only
        add("admin_rights", "WARN", f"cannot determine: {exc}")

    try:
        process = run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-CimInstance Win32_Processor | Select-Object -First 1).VirtualizationFirmwareEnabled",
            ],
            timeout=30,
        )
        value = output_text(process).strip().splitlines()
        flag = value[0].strip() if value else ""
        if flag.lower() == "true":
            add("virtualization_firmware", "OK", "VirtualizationFirmwareEnabled=True")
        elif flag.lower() == "false":
            add(
                "virtualization_firmware",
                "INFO",
                "VirtualizationFirmwareEnabled=False — нужно только для WSL2/Docker, не для выбранного нативного пути",
            )
        else:
            add("virtualization_firmware", "WARN", f"unexpected output: {value!r}")
    except Exception as exc:
        add("virtualization_firmware", "WARN", f"cannot determine: {exc}")

    try:
        process = run(["wsl.exe", "--list", "--quiet"], timeout=30)
        text = output_text(process).strip()
        lines = [
            line.strip()
            for line in text.splitlines()
            if line.strip() and "windows subsystem" not in line.lower()
        ]
        if lines:
            add("wsl_distro", "OK", f"distros: {', '.join(lines)}")
        else:
            add("wsl_distro", "INFO", "WSL distro not found (WSL не используется на выбранном пути)")
    except Exception as exc:
        add("wsl_distro", "WARN", f"WSL check failed: {exc}")

    try:
        process = run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-Disk | ForEach-Object { \"{0}|{1}|{2}\" -f $_.Number,$_.FriendlyName,$_.Size }",
            ],
            timeout=30,
        )
        disks = [line for line in output_text(process).splitlines() if line.count("|") >= 2]
        add("physical_disks", "OK" if len(disks) >= 2 else "WARN", f"{len(disks)} disk(s): {disks}")
    except Exception as exc:
        add("physical_disks", "WARN", f"disk check failed: {exc}")


def check_posix() -> None:
    is_root = hasattr(os, "geteuid") and os.geteuid() == 0
    add("root_rights", "OK" if is_root else "INFO", f"uid={getattr(os, 'geteuid', lambda: '?')()}")
    try:
        version = Path("/proc/version").read_text(encoding="utf-8").strip()
        add("wsl_kernel", "OK" if "microsoft" in version.lower() else "INFO", version[:120])
    except OSError:
        add("wsl_kernel", "INFO", "/proc/version unavailable")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="write JSON report to stdout")
    parser.add_argument("--strict", action="store_true", help="exit 1 if any FAIL")
    args = parser.parse_args()

    add("platform", "OK", f"{platform.system()} {platform.release()} ({platform.machine()})")
    add("python", "OK" if sys.version_info >= (3, 13) else "WARN", sys.version.split()[0])
    add("repo_root", "OK" if (ROOT / ".git").exists() else "WARN", str(ROOT))

    if os.name == "nt":
        check_windows()
    else:
        check_posix()

    free_gb = shutil.disk_usage(ROOT).free / 1024**3
    add("disk_free", "OK" if free_gb >= 100 else "WARN", f"{free_gb:.1f} GB free on {ROOT.anchor}")

    nvidia = shutil.which("nvidia-smi")
    if nvidia:
        try:
            process = run(
                [
                    nvidia,
                    "--query-gpu=name,memory.total,driver_version",
                    "--format=csv,noheader",
                ]
            )
            detail = output_text(process).strip() or f"exit={process.returncode}"
            add("gpu", "OK" if process.returncode == 0 else "WARN", detail)
        except Exception as exc:
            add("gpu", "WARN", f"nvidia-smi failed: {exc}")
    else:
        add("gpu", "WARN", "nvidia-smi not found")

    pg_bin = None
    if os.name == "nt":
        pg_bin = (
            Path(os.environ.get("LOCALAPPDATA", ""))
            / "Human2.0"
            / "runtime"
            / "pg"
            / "Library"
            / "bin"
        )
    if pg_bin and (pg_bin / "pg_isready.exe").exists():
        try:
            process = run(
                [str(pg_bin / "pg_isready.exe"), "-h", "127.0.0.1", "-p", "55432", "-U", "postgres"]
            )
            add(
                "postgres_portable",
                "OK" if process.returncode == 0 else "WARN",
                f"127.0.0.1:55432 (rc={process.returncode})",
            )
        except Exception as exc:
            add("postgres_portable", "WARN", str(exc))
    else:
        add("postgres_portable", "INFO", "portable PostgreSQL not found; see docs/stage0-setup.md")

    unsloth_dir = None
    if os.name == "nt":
        unsloth_dir = Path(os.environ.get("LOCALAPPDATA", "")) / "Unsloth Studio"
    if unsloth_dir and unsloth_dir.exists():
        try:
            with urllib.request.urlopen("http://127.0.0.1:8888/api/health", timeout=2) as response:
                healthy = response.status == 200
            add("unsloth_studio", "OK" if healthy else "WARN", f"installed; local model API on 8888: {healthy}")
        except Exception as exc:
            add("unsloth_studio", "INFO", f"installed; local model API on 8888 not responding ({exc})")
    else:
        add("unsloth_studio", "INFO", "Unsloth Studio not found")

    for tool, importance in [
        ("git", "WARN"),
        ("ollama", "INFO"),
        ("psql", "WARN"),
        ("docker", "INFO"),
        ("uv", "WARN"),
    ]:
        path = shutil.which(tool)
        add(f"tool_{tool}", "OK" if path else importance, path or "not found")

    try:
        import importlib.util

        for module in ("numpy", "scipy"):
            add(
                f"python_{module}",
                "OK" if importlib.util.find_spec(module) else "WARN",
                "installed" if importlib.util.find_spec(module) else "not installed in this interpreter",
            )
    except Exception as exc:
        add("python_deps", "WARN", str(exc))

    if shutil.which("git") and (ROOT / ".git").exists():
        try:
            branch = output_text(run(["git", "rev-parse", "--abbrev-ref", "HEAD"])).strip()
            status_text = output_text(run(["git", "status", "--porcelain"]))
            add(
                "git_status",
                "OK" if not status_text.strip() else "INFO",
                f"branch={branch}; dirty={bool(status_text.strip())}",
            )
        except Exception as exc:
            add("git_status", "WARN", str(exc))

    if args.json:
        print(json.dumps(RESULTS, ensure_ascii=False, indent=2))
    else:
        for item in RESULTS:
            print(f"{item['status']:4} {item['check']:24} {item['detail']}")
        counts: dict[str, int] = {}
        for item in RESULTS:
            counts[item["status"]] = counts.get(item["status"], 0) + 1
        print("\nSummary: " + ", ".join(f"{key}={value}" for key, value in sorted(counts.items())))

    if args.strict and any(item["status"] == "FAIL" for item in RESULTS):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
