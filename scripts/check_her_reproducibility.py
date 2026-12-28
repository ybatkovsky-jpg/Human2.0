#!/usr/bin/env python3
"""Re-run HER simulations in a temporary copy and compare CSV outputs.

The committed CSV files may differ from a fresh run only by floating-point
rounding (known to be small across environments). Non-numeric values, headers,
row counts and schema must match exactly.
"""

from __future__ import annotations

import csv
import io
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_SIMULATIONS = ROOT / "research" / "her" / "simulations"

SCRIPTS = [
    "simulations/dynamic.py",
    "simulations/io_model.py",
    "simulations/institutions.py",
    "simulations/institution_grid.py",
    "simulations/sensitivity.py",
    "simulations/community.py",
    "simulations/budget.py",
]

ABS_TOL = 1e-6
REL_TOL = 1e-9


def read_csv(path: Path) -> list[list[str]]:
    return list(csv.reader(io.StringIO(path.read_text(encoding="utf-8"))))


def cells_equal(left: str, right: str) -> tuple[bool, float, float]:
    if left == right:
        return True, 0.0, 0.0
    try:
        a = float(left)
        b = float(right)
    except ValueError:
        return False, math.inf, math.inf
    if not (math.isfinite(a) and math.isfinite(b)):
        return (a == b), 0.0, 0.0
    absolute = abs(a - b)
    relative = absolute / max(1.0, abs(a), abs(b))
    return (absolute <= ABS_TOL or relative <= REL_TOL), absolute, relative


def main() -> int:
    failures: list[str] = []
    max_abs = 0.0
    max_rel = 0.0
    numeric_differences = 0

    with tempfile.TemporaryDirectory(prefix="her-repro-") as temp:
        work = Path(temp)
        shutil.copytree(SOURCE_SIMULATIONS, work / "simulations")
        for script in SCRIPTS:
            result = subprocess.run(
                [sys.executable, script],
                cwd=work,
                capture_output=True,
                text=True,
                timeout=600,
            )
            if result.returncode != 0:
                failures.append(
                    f"{script} exited with {result.returncode}: {result.stderr[-1000:]}"
                )
            else:
                print(f"ran {script}")

        if failures:
            for failure in failures:
                print(f"ERROR: {failure}")
            return 1

        source_files = sorted(SOURCE_SIMULATIONS.glob("*.csv"))
        for source in source_files:
            regenerated = work / "simulations" / source.name
            old = read_csv(source)
            new = read_csv(regenerated)
            if len(old) != len(new):
                failures.append(f"{source.name}: row count {len(old)} != {len(new)}")
                continue
            for row_index, (old_row, new_row) in enumerate(zip(old, new), start=1):
                if len(old_row) != len(new_row):
                    failures.append(f"{source.name}:{row_index}: column count differs")
                    continue
                for column_index, (a, b) in enumerate(zip(old_row, new_row), start=1):
                    equal, absolute, relative = cells_equal(a, b)
                    if not equal:
                        failures.append(
                            f"{source.name}:{row_index}:{column_index}: {a!r} != {b!r}"
                        )
                    elif a != b:
                        numeric_differences += 1
                        max_abs = max(max_abs, absolute)
                        max_rel = max(max_rel, relative)

    if failures:
        print("HER reproducibility check failed:")
        for failure in failures[:50]:
            print(f"  - {failure}")
        return 1

    print(
        "HER reproducibility OK: "
        f"{len(list(SOURCE_SIMULATIONS.glob('*.csv')))} CSV files match; "
        f"numeric last-digit differences: {numeric_differences}, "
        f"max abs={max_abs:.3e}, max rel={max_rel:.3e}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
