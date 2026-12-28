#!/usr/bin/env python3
"""Import HER v1.0-alpha hypotheses and sources into project registries.

The import is deterministic and uses only the Python standard library.
Hypothesis cards are written as JSON-compatible YAML (valid YAML 1.2) so
that no YAML dependency is needed to generate or validate them.

Usage:
    python scripts/import_her_registry.py
    python scripts/import_her_registry.py --check
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HER = ROOT / "research" / "her"
HYP_DIR = ROOT / "registry" / "hypotheses"
SOURCES_PATH = ROOT / "registry" / "sources.csv"
GAPS_PATH = ROOT / "registry" / "sources_her_gaps.csv"

HYPOTHESIS_FILES = [
    ("HER-02.csv", "reports/HER-02.md"),
    ("HER-03.csv", "reports/HER-03.md"),
    ("HER-05-06.csv", "reports/HER-05-06.md"),
    ("HER-07-09.csv", "reports/HER-07-09.md"),
]

SOURCE_COLUMNS = [
    "source_id",
    "origin_pack",
    "raw_author",
    "author",
    "year",
    "title",
    "url",
    "source_type",
    "accessed",
    "key_findings",
    "limitations",
    "conflict_of_interest",
    "evidence_level",
    "pages",
    "rights_status",
    "verification_status",
    "notes",
]

# Fields the general plan requires for source cards; unknown values are explicit.
REQUIRED_SOURCE_FIELDS = [
    "year",
    "source_type",
    "accessed",
    "key_findings",
    "conflict_of_interest",
    "evidence_level",
    "pages",
    "rights_status",
]

YEAR_SUFFIX = re.compile(
    r"^(.*?),\s*((?:19|20)\d{2}(?:/(?:19|20)\d{2})?)(?:\s+(release))?$"
)


def load_hypotheses() -> list[dict]:
    cards: list[dict] = []
    for csv_name, report in HYPOTHESIS_FILES:
        path = HER / "hypotheses" / csv_name
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                hypothesis_id = (row.get("id") or "").strip()
                if not hypothesis_id:
                    raise ValueError(f"Missing id in {path}")
                falsification = (
                    row.get("falsification") or row.get("test_or_refutation") or ""
                ).strip() or None
                cards.append(
                    {
                        "id": hypothesis_id,
                        "track": "HER",
                        "version": "v1.0-alpha",
                        "statement": (row.get("hypothesis") or "").strip(),
                        "status": (row.get("status") or "").strip() or "unknown",
                        "falsification": falsification,
                        "evidence": [],
                        "source": {
                            "pack": "research/her",
                            "hypotheses_csv": f"research/her/hypotheses/{csv_name}",
                            "report": f"research/her/{report}",
                        },
                    }
                )
    return cards


def render_hypothesis(card: dict) -> str:
    return json.dumps(card, ensure_ascii=False, indent=2) + "\n"


def csv_text(header: list[str], rows: list[list[str]]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue()


def parse_author_year(raw: str) -> tuple[str, str, str]:
    text = (raw or "").strip()
    match = YEAR_SUFFIX.match(text)
    if not match:
        return text, "", ""
    author = match.group(1).strip()
    year = match.group(2)
    notes = "label includes 'release'" if match.group(3) else ""
    return author, year, notes


def load_sources() -> tuple[list[dict], list[list[str]]]:
    path = HER / "sources" / "bibliography.csv"
    rows: list[dict] = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for index, row in enumerate(csv.DictReader(handle), start=1):
            raw_author = (row.get("author") or "").strip()
            author, year, notes = parse_author_year(raw_author)
            item = {
                "source_id": f"HER-S{index:03d}",
                "origin_pack": "HER v1.0-alpha",
                "raw_author": raw_author,
                "author": author,
                "year": year,
                "title": (row.get("title") or "").strip(),
                "url": (row.get("url") or "").strip(),
                "source_type": "unknown",
                "accessed": "unknown",
                "key_findings": "",
                "limitations": (row.get("limitations") or "").strip(),
                "conflict_of_interest": "unknown",
                "evidence_level": "unknown",
                "pages": "unknown",
                "rights_status": "unknown",
                "verification_status": "not_verified",
                "notes": notes,
            }
            rows.append(item)

    gaps: list[list[str]] = []
    for item in rows:
        missing = [
            field
            for field in REQUIRED_SOURCE_FIELDS
            if not str(item[field]).strip() or str(item[field]).strip().lower() == "unknown"
        ]
        gaps.append([item["source_id"], "; ".join(missing)])
    return rows, gaps


def build_outputs() -> dict[Path, bytes]:
    cards = load_hypotheses()
    sources, gaps = load_sources()
    outputs: dict[Path, bytes] = {}

    ids = [card["id"] for card in cards]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate hypothesis ids in HER CSVs")
    for card in cards:
        outputs[HYP_DIR / f"{card['id']}.yaml"] = render_hypothesis(card).encode("utf-8")

    index_rows = [
        [
            card["id"],
            card["statement"],
            card["status"],
            card["falsification"] or "",
            card["source"]["hypotheses_csv"],
            card["source"]["report"],
        ]
        for card in cards
    ]
    outputs[HYP_DIR / "her_v1_alpha_index.csv"] = csv_text(
        ["id", "statement", "status", "falsification", "source_csv", "source_report"],
        index_rows,
    ).encode("utf-8")

    source_rows = [[str(item[column]) for column in SOURCE_COLUMNS] for item in sources]
    outputs[SOURCES_PATH] = csv_text(SOURCE_COLUMNS, source_rows).encode("utf-8")
    outputs[GAPS_PATH] = csv_text(["source_id", "missing_fields"], gaps).encode("utf-8")
    return outputs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify generated files are up to date without writing them",
    )
    args = parser.parse_args()
    outputs = build_outputs()

    if args.check:
        problems: list[str] = []
        for path, expected in sorted(outputs.items()):
            if not path.exists():
                problems.append(f"missing: {path.relative_to(ROOT)}")
            elif path.read_bytes() != expected:
                problems.append(f"out of date: {path.relative_to(ROOT)}")
        extra = sorted(
            path
            for path in HYP_DIR.glob("*.yaml")
            if path not in outputs
        )
        for path in extra:
            problems.append(f"unexpected card: {path.relative_to(ROOT)}")
        if problems:
            print("Registry import check failed:")
            for problem in problems:
                print(f"  - {problem}")
            return 1
        print(f"Registry import OK: {len(outputs)} generated files are up to date.")
        return 0

    for path, payload in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    print(f"Wrote {len(outputs)} files: 21 hypothesis cards + index + sources + gaps.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
