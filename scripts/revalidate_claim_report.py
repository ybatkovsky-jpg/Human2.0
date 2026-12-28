#!/usr/bin/env python3
"""Re-validate a saved claim-extraction report without calling the model.

The script reads ``raw_response`` of every batch from an existing report,
re-runs the current quote validator against the same chunks, and writes a new
report.  With ``--commit`` newly accepted candidates are inserted with the
same database deduplication as ``extract_claims.py``; already stored
claims/evidence are reused/skipped and counted.

Use this after parser/validator improvements (top-level arrays, raw control
characters in JSON strings, unique-quote ref reconciliation) instead of
re-sending prompts to the LLM.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import psycopg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extract_claims as ec  # noqa: E402

DSN = ec.DSN
REPORT_DIR = ec.REPORT_DIR
VALIDATOR_VERSION = "revalidate_claim_report_v1"

COUNTER_TEMPLATE = {
    "accepted": 0,
    "rejected": 0,
    "inserted_claims": 0,
    "reused_claims": 0,
    "inserted_evidence": 0,
    "duplicate_evidence": 0,
    "batches_done": 0,
}


def load_chunks_by_ids(con: psycopg.Connection, chunk_ids: Sequence[str]) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        SELECT c.id::text, s.source_key, c.page_start, c.ordinal, c.text, c.sha256
        FROM chunk c
        JOIN source_file f ON f.id = c.file_id
        JOIN source s ON s.id = f.source_id
        WHERE c.id::text = ANY(%s)
        """,
        (list(chunk_ids),),
    ).fetchall()
    by_id = {
        row[0]: {
            "chunk_id": row[0],
            "source_key": row[1],
            "page": row[2],
            "ordinal": row[3],
            "text": row[4],
            "sha256": row[5],
        }
        for row in rows
    }
    missing = [chunk_id for chunk_id in chunk_ids if chunk_id not in by_id]
    if missing:
        raise ValueError(f"chunks missing from database: {missing}")
    return [by_id[chunk_id] for chunk_id in chunk_ids]


def run_metrics(counts: dict[str, int], chunks_total: int, batches_total: int) -> dict[str, Any]:
    return {
        "chunks": chunks_total,
        "batches_total": batches_total,
        "batches_done": counts["batches_done"],
        "accepted": counts["accepted"],
        "rejected": counts["rejected"],
        "inserted_claims": counts["inserted_claims"],
        "reused_claims": counts["reused_claims"],
        "inserted_evidence": counts["inserted_evidence"],
        "duplicate_evidence": counts["duplicate_evidence"],
    }


def create_run(
    con: psycopg.Connection,
    source_report: dict[str, Any],
    source_path: Path,
    batches: Sequence[dict[str, Any]],
) -> str:
    params = {
        "source_report": source_path.name,
        "validator": VALIDATOR_VERSION,
        "source_model": source_report.get("model"),
        "source_prompt_version": source_report.get("prompt_version"),
    }
    metrics = {
        "chunks": sum(len(batch.get("chunk_ids") or []) for batch in batches),
        "batches_total": len(batches),
        "batches_done": 0,
        "accepted": 0,
        "rejected": 0,
        "inserted_claims": 0,
        "reused_claims": 0,
        "inserted_evidence": 0,
        "duplicate_evidence": 0,
    }
    with con.transaction():
        row = con.execute(
            """
            INSERT INTO run
                (kind, status, model_id, prompt_version, params, inputs_hash, metrics)
            VALUES ('claim_extraction_revalidation', 'running', %s, %s, %s, %s, %s::jsonb)
            RETURNING id::text
            """,
            (
                source_report.get("model"),
                source_report.get("prompt_version"),
                json.dumps(params, ensure_ascii=False),
                hashlib.sha256(source_path.read_bytes()).hexdigest(),
                json.dumps(metrics, ensure_ascii=False),
            ),
        ).fetchone()
    return row[0]


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", help="path to an existing extraction report JSON")
    parser.add_argument(
        "--commit",
        action="store_true",
        help="insert accepted candidates into PostgreSQL (with dedupe)",
    )
    parser.add_argument(
        "--label",
        default=None,
        help="output report stem in benchmarks/stage0 (default: <report-stem>_revalidated)",
    )
    args = parser.parse_args(argv)
    source = Path(args.report)
    if not source.exists():
        parser.error(f"report not found: {source}")
    if args.label is None:
        args.label = source.stem + "_revalidated"
    if not args.label or Path(args.label).name != args.label:
        parser.error("--label must be a file name without directories")
    output = REPORT_DIR / f"{args.label}.json"
    if output.resolve() == source.resolve():
        parser.error("output must not overwrite the source report; use another --label")
    args.source = source
    args.output = output
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    source = args.source.resolve()
    try:
        source_label = source.relative_to(ec.ROOT.resolve()).as_posix()
    except ValueError:
        source_label = source.name
    source_report = json.loads(source.read_text(encoding="utf-8"))
    source_batches = source_report.get("batches")
    if not isinstance(source_batches, list) or not source_batches:
        raise SystemExit("source report has no batches with raw_response")
    counts = dict(COUNTER_TEMPLATE)
    reject_reasons: Counter[str] = Counter()
    accepted_all: list[dict[str, Any]] = []
    rejected_all: list[dict[str, Any]] = []
    batch_summaries: list[dict[str, Any]] = []
    chunks_total = sum(len(batch.get("chunk_ids") or []) for batch in source_batches)
    report: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "validator_version": VALIDATOR_VERSION,
        "source_report": source_label,
        "source_report_timestamp_utc": source_report.get("timestamp_utc"),
        "model": source_report.get("model"),
        "prompt_version": source_report.get("prompt_version"),
        "status": "running",
        "committed": bool(args.commit),
        "run_id": None,
        "chunks": chunks_total,
        "batches_total": len(source_batches),
        "counts": counts,
        "reject_reasons": {},
        "accepted": accepted_all,
        "rejected": rejected_all,
        "batches": batch_summaries,
    }
    con = psycopg.connect(DSN, autocommit=True)
    run_id: str | None = None
    try:
        if args.commit:
            run_id = create_run(con, source_report, source, source_batches)
            report["run_id"] = run_id
        for batch in source_batches:
            index = batch.get("index")
            chunk_ids = batch.get("chunk_ids") or []
            raw_response = batch.get("raw_response") or ""
            chunks = load_chunks_by_ids(con, chunk_ids)
            accepted, rejected = ec.validate_output(raw_response, chunks, index)
            batch_counts = {
                "inserted_claims": 0,
                "reused_claims": 0,
                "inserted_evidence": 0,
                "duplicate_evidence": 0,
            }
            if args.commit and accepted:
                with con.transaction():
                    outcomes, batch_counts = ec.insert_candidates(con, accepted)
                    for candidate, outcome in zip(accepted, outcomes):
                        candidate.update(outcome)
                    for name, value in batch_counts.items():
                        counts[name] += value
                    ec.update_run(
                        con,
                        run_id,
                        run_metrics(
                            {
                                **counts,
                                "accepted": counts["accepted"] + len(accepted),
                                "rejected": counts["rejected"] + len(rejected),
                                "batches_done": counts["batches_done"] + 1,
                            },
                            chunks_total,
                            len(source_batches),
                        ),
                    )
            counts["accepted"] += len(accepted)
            counts["rejected"] += len(rejected)
            counts["batches_done"] += 1
            for candidate in rejected:
                reject_reasons[str(candidate.get("reason", "unknown"))] += 1
            accepted_all.extend(accepted)
            rejected_all.extend(rejected)
            batch_summaries.append(
                {
                    "index": index,
                    "chunk_ids": chunk_ids,
                    "accepted": len(accepted),
                    "rejected": len(rejected),
                    "new_claims": batch_counts["inserted_claims"],
                    "new_evidence": batch_counts["inserted_evidence"],
                }
            )
            report["counts"] = counts
            report["reject_reasons"] = dict(reject_reasons)
            ec.write_report(args.output, report)

        if args.commit:
            with con.transaction():
                ec.update_run(
                    con,
                    run_id,
                    run_metrics(counts, chunks_total, len(source_batches)),
                    status="completed",
                )
        report["status"] = "completed"
        report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        report["counts"] = counts
        report["reject_reasons"] = dict(reject_reasons)
        ec.write_report(args.output, report)
        print(
            f"revalidated batches={counts['batches_done']} accepted={counts['accepted']} "
            f"rejected={counts['rejected']} new_claims={counts['inserted_claims']} "
            f"new_evidence={counts['inserted_evidence']} duplicate_evidence="
            f"{counts['duplicate_evidence']} committed={args.commit} output={args.output}"
        )
        return 0
    except BaseException as exc:
        report["status"] = "failed"
        report["error"] = f"{type(exc).__name__}: {exc}"
        report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        report["counts"] = counts
        report["reject_reasons"] = dict(reject_reasons)
        if run_id:
            try:
                with con.transaction():
                    ec.update_run(
                        con,
                        run_id,
                        run_metrics(counts, chunks_total, len(source_batches)),
                        status="failed",
                    )
            except Exception as metadata_exc:  # pragma: no cover - best effort
                print(f"warning: failed to update run metadata: {metadata_exc}", file=sys.stderr)
        try:
            ec.write_report(args.output, report)
        except Exception as report_exc:  # pragma: no cover - best effort
            print(f"warning: failed to write failure report: {report_exc}", file=sys.stderr)
        raise
    finally:
        con.close()


if __name__ == "__main__":
    raise SystemExit(main())
