#!/usr/bin/env python3
"""Human review queue for candidate claims (no model calls).

Only a human reviewer should run ``record``.  The tool records the reviewer's
name, verdict and notes in ``review``; it sets the claim status accordingly.
An evidence span is marked verified only when its id is explicitly passed via
``--verify-evidence``.  A ``supported`` verdict requires at least one verified
evidence span.

Examples:
    python scripts/review_claims.py list --limit 20
    python scripts/review_claims.py show <claim-uuid>
    python scripts/review_claims.py record <claim-uuid> --reviewer "Имя" \
        --verdict supported --notes "..." --verify-evidence <evidence-uuid>
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from typing import Any, Sequence

import psycopg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract_claims import normalize_text  # noqa: E402

DSN = os.environ.get("H2_DSN", "postgresql://postgres@127.0.0.1:55432/human2")
STATUSES = ("candidate", "supported", "contradicted", "unclear", "rejected")
VERDICTS = ("supported", "contradicted", "unclear", "rejected")


def parse_uuid(value: str, label: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError as exc:
        raise ValueError(f"{label} must be a full UUID: {value}") from exc


def resolve_claim_id(con: psycopg.Connection, value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError:
        pass
    rows = con.execute(
        "SELECT id::text FROM claim WHERE id::text LIKE %s ORDER BY id LIMIT 2",
        (value.replace("%", "").replace("_", "") + "%",),
    ).fetchall()
    if not rows:
        raise ValueError(f"claim not found: {value}")
    if len(rows) > 1:
        raise ValueError(f"ambiguous claim id prefix: {value}")
    return rows[0][0]


def claim_row(con: psycopg.Connection, claim_id: str) -> dict[str, Any]:
    row = con.execute(
        """
        SELECT id::text, text, claim_type, confidence, status, scope, conditions,
               hypothesis_ids, created_by, created_at
        FROM claim WHERE id = %s
        """,
        (claim_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"claim not found: {claim_id}")
    return {
        "id": row[0],
        "text": row[1],
        "claim_type": row[2],
        "confidence": row[3],
        "status": row[4],
        "scope": row[5],
        "conditions": row[6],
        "hypothesis_ids": row[7],
        "created_by": row[8],
        "created_at": row[9].isoformat() if row[9] else None,
    }


def evidence_rows(con: psycopg.Connection, claim_id: str) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        SELECT e.id::text, e.relation, e.verified, e.verifier,
               s.source_key, e.page, c.ordinal, e.char_start, e.char_end,
               e.quote, e.quote_sha256, c.id::text, c.text
        FROM evidence_span e
        LEFT JOIN chunk c ON c.id = e.chunk_id
        LEFT JOIN source_file f ON f.id = c.file_id
        LEFT JOIN source s ON s.id = f.source_id
        WHERE e.claim_id = %s
        ORDER BY e.created_at, e.id
        """,
        (claim_id,),
    ).fetchall()
    result = []
    for row in rows:
        char_start, char_end, chunk_text = row[7], row[8], row[12]
        slice_ok: bool | None = None
        if chunk_text is not None and char_start is not None and char_end is not None:
            slice_text = chunk_text[char_start:char_end]
            slice_ok = normalize_text(slice_text) == row[9]
        result.append(
            {
                "id": row[0],
                "relation": row[1],
                "verified": row[2],
                "verifier": row[3],
                "source_key": row[4],
                "page": row[5],
                "ordinal": row[6],
                "char_start": char_start,
                "char_end": char_end,
                "quote": row[9],
                "quote_sha256": row[10],
                "chunk_id": row[11],
                "slice_matches_quote": slice_ok,
            }
        )
    return result


def review_rows(con: psycopg.Connection, claim_id: str) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        SELECT id::text, reviewer, verdict, notes, reviewed_at
        FROM review WHERE claim_id = %s ORDER BY reviewed_at, id
        """,
        (claim_id,),
    ).fetchall()
    return [
        {
            "id": row[0],
            "reviewer": row[1],
            "verdict": row[2],
            "notes": row[3],
            "reviewed_at": row[4].isoformat() if row[4] else None,
        }
        for row in rows
    ]


def cmd_list(con: psycopg.Connection, args: argparse.Namespace) -> int:
    where = ["cl.status = %s"]
    params: list[Any] = [args.status]
    if args.source_key:
        where.append(
            """
            EXISTS (
                SELECT 1 FROM evidence_span e
                JOIN chunk c ON c.id = e.chunk_id
                JOIN source_file f ON f.id = c.file_id
                JOIN source s ON s.id = f.source_id
                WHERE e.claim_id = cl.id AND s.source_key = %s
            )
            """
        )
        params.append(args.source_key)
    order = "random()" if args.random else "cl.created_at, cl.id"
    rows = con.execute(
        f"""
        SELECT cl.id::text, cl.status, cl.confidence, cl.claim_type, cl.text,
               count(DISTINCT e.id) AS evidence_count,
               count(DISTINCT e.id) FILTER (WHERE e.verified) AS verified_count,
               min(s.source_key || ':' || coalesce(e.page::text, '?')) AS first_ref
        FROM claim cl
        LEFT JOIN evidence_span e ON e.claim_id = cl.id
        LEFT JOIN chunk c ON c.id = e.chunk_id
        LEFT JOIN source_file f ON f.id = c.file_id
        LEFT JOIN source s ON s.id = f.source_id
        WHERE {' AND '.join(where)}
        GROUP BY cl.id
        ORDER BY {order}
        LIMIT %s OFFSET %s
        """,
        [*params, args.limit, args.offset],
    ).fetchall()
    if args.json:
        print(
            json.dumps(
                [
                    {
                        "id": row[0],
                        "status": row[1],
                        "confidence": row[2],
                        "claim_type": row[3],
                        "text": row[4],
                        "evidence_count": row[5],
                        "verified_count": row[6],
                        "first_ref": row[7],
                    }
                    for row in rows
                ],
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    if not rows:
        print("no claims match the filter")
        return 0
    for row in rows:
        print(
            f"{row[0]} | {row[1]} | confidence={row[2]} | evidence={row[6]}/{row[5]} verified"
            f" | {row[7] or '-'} | {row[3]}"
        )
        print(f"  {row[4]}")
    print(f"\nshown={len(rows)}; use 'show <claim-uuid>' for quotes and 'record ...' after manual review")
    return 0


def cmd_show(con: psycopg.Connection, args: argparse.Namespace) -> int:
    claim_id = resolve_claim_id(con, args.claim_id)
    claim = claim_row(con, claim_id)
    evidence = evidence_rows(con, claim_id)
    reviews = review_rows(con, claim_id)
    if args.json:
        print(
            json.dumps(
                {"claim": claim, "evidence": evidence, "reviews": reviews},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    print(f"claim {claim['id']}")
    print(f"  status={claim['status']} confidence={claim['confidence']} type={claim['claim_type']}")
    print(f"  created_by={claim['created_by']} created_at={claim['created_at']}")
    print(f"  text: {claim['text']}")
    print(f"evidence ({len(evidence)}):")
    for item in evidence:
        checked = {True: "slice OK", False: "SLICE MISMATCH", None: "slice n/a"}[
            item["slice_matches_quote"]
        ]
        print(
            f"  - {item['id']} | {item['source_key']}:{item['page']} ordinal={item['ordinal']}"
            f" | verified={item['verified']} verifier={item['verifier']} | {checked}"
        )
        print(f"    quote: {item['quote']}")
    print(f"reviews ({len(reviews)}):")
    for item in reviews:
        print(f"  - {item['reviewed_at']} | {item['reviewer']} | {item['verdict']} | {item['notes']}")
    return 0


def cmd_record(con: psycopg.Connection, args: argparse.Namespace) -> int:
    claim_id = parse_uuid(args.claim_id, "claim id")
    reviewer = args.reviewer.strip()
    if not reviewer:
        raise ValueError("--reviewer must not be empty")
    evidence_ids = [parse_uuid(value, "evidence id") for value in args.verify_evidence or []]
    with con.transaction():
        claim_row(con, claim_id)
        review_id = con.execute(
            """
            INSERT INTO review (claim_id, reviewer, verdict, notes)
            VALUES (%s, %s, %s, %s)
            RETURNING id::text
            """,
            (claim_id, reviewer, args.verdict, args.notes),
        ).fetchone()[0]
        con.execute("UPDATE claim SET status = %s WHERE id = %s", (args.verdict, claim_id))
        for evidence_id in evidence_ids:
            row = con.execute(
                """
                UPDATE evidence_span
                SET verified = true, verifier = %s
                WHERE id = %s AND claim_id = %s
                RETURNING id::text
                """,
                (reviewer, evidence_id, claim_id),
            ).fetchone()
            if row is None:
                raise ValueError(
                    f"evidence {evidence_id} does not belong to claim {claim_id}"
                )
        verified = con.execute(
            "SELECT count(*) FROM evidence_span WHERE claim_id = %s AND verified",
            (claim_id,),
        ).fetchone()[0]
        if args.verdict == "supported" and not verified:
            raise ValueError(
                "verdict 'supported' requires at least one verified evidence span "
                "(--verify-evidence <uuid>)"
            )
    print(
        f"recorded review {review_id}: claim={claim_id} verdict={args.verdict} "
        f"reviewer={reviewer} verified_evidence={verified}"
    )
    return 0


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    listing = sub.add_parser("list", help="list claims in a status")
    listing.add_argument("--status", choices=STATUSES, default="candidate")
    listing.add_argument("--limit", type=int, default=20)
    listing.add_argument("--offset", type=int, default=0)
    listing.add_argument("--source-key", default=None)
    listing.add_argument("--random", action="store_true", help="random order for spot checks")
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(func=cmd_list)

    showing = sub.add_parser("show", help="show one claim with evidence and reviews")
    showing.add_argument("claim_id")
    showing.add_argument("--json", action="store_true")
    showing.set_defaults(func=cmd_show)

    recording = sub.add_parser("record", help="record a HUMAN review verdict")
    recording.add_argument("claim_id")
    recording.add_argument("--reviewer", required=True)
    recording.add_argument("--verdict", choices=VERDICTS, required=True)
    recording.add_argument("--notes", default="")
    recording.add_argument(
        "--verify-evidence",
        action="append",
        dest="verify_evidence",
        metavar="UUID",
        help="evidence span whose quote you verified against the source; repeatable",
    )
    recording.set_defaults(func=cmd_record)

    args = parser.parse_args(argv)
    if getattr(args, "limit", 1) < 1:
        parser.error("--limit must be >= 1")
    if getattr(args, "offset", 0) < 0:
        parser.error("--offset must be >= 0")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    con = psycopg.connect(DSN, autocommit=True)
    try:
        return args.func(con, args)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        con.close()


if __name__ == "__main__":
    raise SystemExit(main())
