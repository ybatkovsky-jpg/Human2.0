#!/usr/bin/env python3
"""Validate the project registry (hypotheses, sources, claim template).

Uses only the Python standard library. Hypothesis cards are read as JSON
because the project stores them in JSON-compatible YAML (YAML 1.2 subset).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "registry"

REQUIRED_CARD_KEYS = {
    "id",
    "track",
    "version",
    "statement",
    "status",
    "falsification",
    "evidence",
    "source",
}


def fail(message: str) -> None:
    raise SystemExit(f"Registry validation failed: {message}")


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def main() -> int:
    cards = sorted(REGISTRY.glob("hypotheses/*.yaml"))
    if len(cards) != 21:
        fail(f"expected 21 hypothesis cards, found {len(cards)}")
    seen_ids: set[str] = set()
    for path in cards:
        try:
            card = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            fail(f"{path.name}: invalid JSON-compatible YAML: {exc}")
        missing = REQUIRED_CARD_KEYS - set(card)
        if missing:
            fail(f"{path.name}: missing keys {sorted(missing)}")
        if path.stem != card["id"]:
            fail(f"{path.name}: file name does not match id {card['id']}")
        if card["id"] in seen_ids:
            fail(f"duplicate hypothesis id {card['id']}")
        seen_ids.add(card["id"])
        if card["track"] != "HER" or card["version"] != "v1.0-alpha":
            fail(f"{path.name}: unexpected track/version")
        if not isinstance(card["evidence"], list):
            fail(f"{path.name}: evidence must be a list")
        if not card["statement"]:
            fail(f"{path.name}: empty statement")

    _, index_rows = read_csv(REGISTRY / "hypotheses" / "her_v1_alpha_index.csv")
    if len(index_rows) != 21:
        fail("hypothesis index must contain 21 rows")
    if {row["id"] for row in index_rows} != seen_ids:
        fail("hypothesis index ids do not match cards")

    source_columns, sources = read_csv(REGISTRY / "sources.csv")
    required_source_columns = {
        "source_id",
        "title",
        "url",
        "limitations",
        "rights_status",
        "verification_status",
    }
    missing_columns = required_source_columns - set(source_columns)
    if missing_columns:
        fail(f"sources.csv missing columns {sorted(missing_columns)}")
    if len(sources) != 30:
        fail(f"expected 30 sources, found {len(sources)}")
    source_ids = [row["source_id"] for row in sources]
    if len(source_ids) != len(set(source_ids)):
        fail("duplicate source_id in sources.csv")
    for row in sources:
        if not row["url"].startswith(("http://", "https://")):
            fail(f"{row['source_id']}: URL does not start with http(s)")
        if not row["title"]:
            fail(f"{row['source_id']}: empty title")

    _, gaps = read_csv(REGISTRY / "sources_her_gaps.csv")
    if len(gaps) != 30:
        fail("sources_her_gaps.csv must contain 30 rows")

    template_path = REGISTRY / "claims" / "TEMPLATE.yaml"
    try:
        template = json.loads(template_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        fail(f"claims template is not JSON-compatible YAML: {exc}")
    for key in ("claim_id", "text", "claim_type", "confidence", "evidence", "verification"):
        if key not in template:
            fail(f"claims template missing key {key}")

    print(
        "Registry OK: "
        f"{len(cards)} hypothesis cards, {len(sources)} sources, claim template valid."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
