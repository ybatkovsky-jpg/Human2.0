#!/usr/bin/env python3
"""Multi-stage AUTOMATED verification of candidate claims (not human review).

Stages
------
1. ``deterministic`` — code checks: quote slice/hash, claim fingerprint,
   page/source binding, expected candidate state. No model.
2. ``entailment`` — local Gemma judges whether the claim is a faithful
   compression of the quote/chunk (entails / contradicts / unclear), with flags.
3. ``adversarial`` — a second, independent Gemma pass tries to refute the
   claim using only the fragment (not_refuted / refuted / insufficient).
4. Final ``auto_*`` status aggregates the stages. It is written to the
   separate ``automated_check`` table (migration 0003) and a JSON report.

IMPORTANT: this script NEVER changes claim.status, evidence_span.verified or
the human ``review`` table. Automated checks are triage/provenance only; a
human reviewer remains the only authority for ``supported`` and
``verified=true``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import httpx
import psycopg

ROOT = Path(__file__).resolve().parents[1]
DSN = os.environ.get("H2_DSN", "postgresql://postgres@127.0.0.1:55432/human2")
REPORT_DIR = ROOT / "benchmarks" / "stage0"
DET_VERSION = "verify_deterministic_v1"
ENTAIL_VERSION = "verify_entailment_v0.1"
ADV_VERSION = "verify_adversarial_v0.1"
VERIFY_RUN_VERSION = "claim_verification_v1"
STAGES = ("deterministic", "entailment", "adversarial")
STAGE_VERSIONS = {
    "deterministic": DET_VERSION,
    "entailment": ENTAIL_VERSION,
    "adversarial": ADV_VERSION,
}
STAGE_MODELS = {
    "deterministic": None,
    "entailment": "gemma-4-26B-A4B-it-qat-UD-Q4_K_XL",
    "adversarial": "gemma-4-26B-A4B-it-qat-UD-Q4_K_XL",
}
ENTAIL_VERDICTS = {"entails", "contradicts", "unclear"}
ADV_VERDICTS = {"not_refuted", "refuted", "insufficient"}
CONFIDENCE = {"high", "medium", "low"}
ALLOWED_FLAGS = {
    "overgeneralization",
    "scope_shift",
    "missing_context",
    "not_checkable",
    "other",
}
UNIVERSAL_WORDS = {
    "все",
    "всех",
    "всему",
    "всей",
    "всего",
    "каждый",
    "каждого",
    "каждая",
    "каждое",
    "каждые",
    "любой",
    "любого",
    "любая",
    "любое",
    "любые",
    "всегда",
    "никогда",
    "никто",
    "ничто",
}
SEVERE_AUTO_FLAGS = {
    "possible_overgeneralization",
    "number_not_in_quote",
    "overgeneralization",
    "scope_shift",
    "missing_context",
    "not_checkable",
}

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_claims as ec  # noqa: E402


def load_items(
    con: psycopg.Connection,
    claim_ids: Sequence[str] | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        SELECT c.id::text, c.text, c.claim_type, c.status, c.confidence,
               e.id::text, e.quote, e.page, e.char_start, e.char_end, e.verified,
               ch.id::text, ch.text, ch.page_start, ch.ordinal, s.source_key,
               e.quote_sha256, c.text_sha256
        FROM claim c
        JOIN evidence_span e ON e.claim_id = c.id
        JOIN chunk ch ON ch.id = e.chunk_id
        JOIN source_file f ON f.id = ch.file_id
        JOIN source s ON s.id = f.source_id
        WHERE (%s::text[] IS NULL OR c.id::text = ANY(%s))
        ORDER BY s.source_key, ch.page_start, ch.ordinal, c.id, e.id
        LIMIT %s
        """,
        (
            list(claim_ids) if claim_ids else None,
            list(claim_ids) if claim_ids else None,
            limit,
        ),
    ).fetchall()
    return [
        {
            "claim_id": row[0],
            "claim_text": row[1],
            "claim_type": row[2],
            "claim_status": row[3],
            "claim_confidence": row[4],
            "evidence_id": row[5],
            "quote": row[6],
            "evidence_page": row[7],
            "char_start": row[8],
            "char_end": row[9],
            "evidence_verified": row[10],
            "chunk_id": row[11],
            "chunk_text": row[12],
            "chunk_page": row[13],
            "ordinal": row[14],
            "source_key": row[15],
            "quote_sha256": row[16],
            "claim_text_sha256": row[17],
        }
        for row in rows
    ]


def deterministic_check(item: dict[str, Any]) -> dict[str, Any]:
    """Repeat citation/identity checks in code; never infer truth of the claim."""
    quote = item["quote"]
    chunk_text = item["chunk_text"]
    start, end = item["char_start"], item["char_end"]
    slice_text = chunk_text[start:end] if start is not None and end is not None else ""
    checks = {
        "quote_slice_matches": bool(
            start is not None and end is not None and ec.normalize_text(slice_text) == quote
        ),
        "quote_sha256_matches": ec.sha256_text(quote) == item["quote_sha256"],
        "claim_text_sha256_present": item["claim_text_sha256"] is not None,
        "claim_text_sha256_matches": (
            item["claim_text_sha256"] is not None
            and ec.claim_text_sha256(item["claim_text"]) == item["claim_text_sha256"]
        ),
        "page_matches": item["evidence_page"] == item["chunk_page"],
    }
    flags: list[str] = []
    for name, ok in checks.items():
        if not ok:
            flags.append(name)
    if len(quote) < 40:
        flags.append("short_quote")
    quote_words = set(re.findall(r"[0-9A-Za-zА-Яа-яЁё]+", quote.lower()))
    claim_words = set(re.findall(r"[0-9A-Za-zА-Яа-яЁё]+", item["claim_text"].lower()))
    added_universal = sorted(
        word for word in UNIVERSAL_WORDS if word in claim_words and word not in quote_words
    )
    if added_universal:
        flags.append("possible_overgeneralization")
    quote_numbers = set(re.findall(r"\d+", quote))
    claim_numbers = set(re.findall(r"\d+", item["claim_text"]))
    numbers_not_in_quote = sorted(claim_numbers - quote_numbers)
    if numbers_not_in_quote:
        flags.append("number_not_in_quote")
    if (
        item["claim_status"] != "candidate"
        or item["claim_confidence"] != "U"
        or item["evidence_verified"]
    ):
        flags.append("human_state_already_changed")
    verdict = "ok" if all(checks.values()) else "failed"
    if verdict == "ok":
        reason = "deterministic citation checks passed"
    else:
        reason = "failed checks: " + ", ".join(name for name, ok in checks.items() if not ok)
    return {
        "verdict": verdict,
        "confidence": None,
        "flags": flags,
        "reason": reason,
        "details": {
            "checks": checks,
            "quote_length": len(quote),
            "claim_length": len(item["claim_text"]),
            "added_universal_words": added_universal,
            "numbers_not_in_quote": numbers_not_in_quote,
            "human_state": {
                "claim_status": item["claim_status"],
                "claim_confidence": item["claim_confidence"],
                "evidence_verified": item["evidence_verified"],
            },
        },
    }


def _item_blocks(items: Sequence[dict[str, Any]]) -> str:
    blocks = []
    for index, item in enumerate(items, start=1):
        blocks.append(
            f"[C{index}] source={item['source_key']} page={item['evidence_page']} "
            f"ordinal={item['ordinal']}\n"
            f"claim: {item['claim_text']}\n"
            f"quote: {item['quote']}\n"
            f"chunk:\n{item['chunk_text']}\n"
        )
    return "\n".join(blocks)


def build_entailment_prompt(items: Sequence[dict[str, Any]]) -> str:
    return (
        "Ты — строгий верификатор утверждений в исследовательской базе. Для каждого пункта ниже есть "
        "claim (проверяемое утверждение), quote (дословная цитата) и chunk (полный фрагмент, из которого "
        "взята цитата). Оценивай ТОЛЬКО по этому фрагменту и не используй внешние знания.\n"
        "Определи, следует ли claim из цитаты/фрагмента без добавления новых существенных условий, "
        "обобщений или искажений смысла.\n"
        "Вердикты: entails — claim является верным сжатием или пересказом фрагмента; contradicts — "
        "фрагмент прямо противоречит claim; unclear — фрагмент не подтверждает claim полностью, claim "
        "обобщает/искажает/добавляет условия, либо судить нельзя.\n"
        "Флаги (массив, можно пустой): overgeneralization, scope_shift, missing_context, not_checkable, other.\n"
        "Верни строго один JSON-объект без markdown: "
        "{\"verdicts\":[{\"id\":\"C1\",\"verdict\":\"entails\",\"confidence\":\"high\",\"flags\":[],"
        "\"reason\":\"кратко по-русски\"}]}. confidence: high|medium|low. "
        "Нужно ровно по одному элементу для каждого id.\n\n"
        "Пункты:\n" + _item_blocks(items)
    )


def build_adversarial_prompt(items: Sequence[dict[str, Any]]) -> str:
    return (
        "Ты — скептический рецензент. Для каждого пункта ниже есть claim, дословная quote и фрагмент chunk. "
        "Попытайся опровергнуть claim, опираясь ТОЛЬКО на этот фрагмент и не используя внешние знания.\n"
        "Вердикты: not_refuted — фрагмент не даёт оснований опровергать claim, claim согласуется с текстом; "
        "refuted — фрагмент прямо противоречит claim или показывает, что claim искажает смысл; "
        "insufficient — во фрагменте нет нужных сведений, чтобы судить. Отсутствие доказательств не равно "
        "опровержению; not_refuted не означает, что claim истинно вне текста.\n"
        "Флаги (массив, можно пустой): overgeneralization, scope_shift, missing_context, not_checkable, other.\n"
        "Верни строго один JSON-объект без markdown: "
        "{\"verdicts\":[{\"id\":\"C1\",\"verdict\":\"not_refuted\",\"confidence\":\"high\","
        "\"flags\":[],\"reason\":\"кратко по-русски\"}]}. confidence: high|medium|low. "
        "Нужно ровно по одному элементу для каждого id.\n\n"
        "Пункты:\n" + _item_blocks(items)
    )


def parse_stage_verdicts(
    content: str,
    items: Sequence[dict[str, Any]],
    allowed_verdicts: set[str],
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    parsed = ec.extract_json(content)
    if isinstance(parsed, dict):
        raw = parsed.get("verdicts")
        if raw is None:
            raw = parsed.get("results")
    else:
        raw = parsed
    if not isinstance(raw, list):
        raise ValueError("no verdicts list in response")
    allowed_ids = {f"C{index}" for index in range(1, len(items) + 1)}
    by_id: dict[str, dict[str, Any]] = {}
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        identifier = entry.get("id")
        verdict = entry.get("verdict")
        if identifier not in allowed_ids or verdict not in allowed_verdicts:
            continue
        confidence = entry.get("confidence")
        confidence = confidence if confidence in CONFIDENCE else "low"
        raw_flags = entry.get("flags")
        flags: list[str] = []
        if isinstance(raw_flags, list):
            for flag in raw_flags:
                if isinstance(flag, str):
                    flags.append(flag if flag in ALLOWED_FLAGS else "other")
        by_id[identifier] = {
            "verdict": verdict,
            "confidence": confidence,
            "flags": sorted(set(flags)),
            "reason": str(entry.get("reason") or "")[:500],
        }
    missing = [identifier for identifier in sorted(allowed_ids) if identifier not in by_id]
    return by_id, missing


def add_usage(total: dict[str, int], usage: Any) -> None:
    if not isinstance(usage, dict):
        return
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        value = usage.get(key)
        if isinstance(value, (int, float)):
            total[key] = total.get(key, 0) + int(value)


def evaluate_llm_stage(
    client: httpx.Client,
    key: str,
    stage: str,
    items: Sequence[dict[str, Any]],
    batch_size: int,
    max_tokens: int,
    usage_totals: dict[str, int],
    retries: int = 1,
) -> dict[str, dict[str, Any]]:
    prompt_builder = (
        build_entailment_prompt if stage == "entailment" else build_adversarial_prompt
    )
    allowed = ENTAIL_VERDICTS if stage == "entailment" else ADV_VERDICTS
    version = STAGE_VERSIONS[stage]
    results: dict[str, dict[str, Any]] = {}
    for start in range(0, len(items), batch_size):
        original_batch = list(items[start : start + batch_size])
        pending = list(original_batch)
        last_error = ""
        for attempt in range(retries + 1):
            if not pending:
                break
            try:
                content, usage, _finish = ec.call_model(
                    client,
                    key,
                    prompt_builder(pending),
                    max_tokens=max_tokens,
                )
                add_usage(usage_totals, usage)
                parsed, missing = parse_stage_verdicts(content, pending, allowed)
            except Exception as exc:  # noqa: BLE001
                last_error = f"{type(exc).__name__}: {str(exc)[:300]}"
                continue
            mapped = {f"C{index}": item for index, item in enumerate(pending, start=1)}
            for identifier, verdict in parsed.items():
                item = mapped[identifier]
                results[item["evidence_id"]] = {
                    **verdict,
                    "model_id": STAGE_MODELS[stage],
                    "prompt_version": version,
                    "attempts": attempt + 1,
                }
            pending = [item for identifier, item in mapped.items() if identifier in missing]
            if not pending:
                break
        for item in pending:
            results[item["evidence_id"]] = {
                "verdict": "error",
                "confidence": None,
                "flags": ["verdict_unavailable"],
                "reason": last_error or "missing verdict for item",
                "model_id": STAGE_MODELS[stage],
                "prompt_version": version,
                "attempts": retries + 1,
            }
    return results


def final_auto_status(
    deterministic: dict[str, Any] | None,
    entailment: dict[str, Any] | None,
    adversarial: dict[str, Any] | None,
) -> str:
    if deterministic is None or entailment is None or adversarial is None:
        return "incomplete"
    if deterministic.get("verdict") != "ok":
        return "auto_tech_failed"
    ent = entailment.get("verdict")
    adv = adversarial.get("verdict")
    if ent == "error" or adv == "error":
        return "auto_error"
    if ent == "entails" and adv == "not_refuted":
        flags = (
            set(deterministic.get("flags") or [])
            | set(entailment.get("flags") or [])
            | set(adversarial.get("flags") or [])
        )
        severe = flags & SEVERE_AUTO_FLAGS
        return "auto_supported_flagged" if severe else "auto_supported"
    if ent == "contradicts" or adv == "refuted":
        return "auto_contradicted"
    return "auto_unclear"


def summarize(results: Sequence[dict[str, Any]]) -> dict[str, Any]:
    by_stage: dict[str, dict[str, int]] = {}
    for stage in STAGES:
        counter = Counter(
            result[stage]["verdict"]
            for result in results
            if isinstance(result.get(stage), dict)
        )
        by_stage[stage] = dict(counter)
    final_counter = Counter(result.get("final_auto", "incomplete") for result in results)
    flags = Counter()
    for result in results:
        for stage in ("entailment", "adversarial"):
            payload = result.get(stage)
            if isinstance(payload, dict):
                for flag in payload.get("flags") or []:
                    flags[f"{stage}:{flag}"] += 1
    return {
        "n": len(results),
        "by_stage": by_stage,
        "final_auto": dict(final_counter),
        "flags": dict(flags),
    }


def existing_evidence_ids(con: psycopg.Connection, stages: Sequence[str]) -> set[str]:
    sets = []
    for stage in stages:
        model = STAGE_MODELS[stage]
        if model is None:
            rows = con.execute(
                """
                SELECT DISTINCT evidence_id::text FROM automated_check
                WHERE stage = %s AND prompt_version = %s AND model_id IS NULL
                """,
                (stage, STAGE_VERSIONS[stage]),
            ).fetchall()
        else:
            rows = con.execute(
                """
                SELECT DISTINCT evidence_id::text FROM automated_check
                WHERE stage = %s AND prompt_version = %s AND model_id = %s
                """,
                (stage, STAGE_VERSIONS[stage], model),
            ).fetchall()
        sets.append({row[0] for row in rows})
    return set.intersection(*sets) if sets else set()


def create_run(
    con: psycopg.Connection,
    args: argparse.Namespace,
    items: Sequence[dict[str, Any]],
) -> str:
    params = {
        "stages": list(args.stages),
        "batch_size": args.batch_size,
        "max_tokens": args.max_tokens,
        "limit": args.limit,
        "claim_ids": args.claim_ids,
        "reuse_existing": args.reuse_existing,
    }
    metrics = {"evidence_items": len(items), "batches_total": 0, "batches_done": 0}
    with con.transaction():
        row = con.execute(
            """
            INSERT INTO run
                (kind, status, model_id, prompt_version, params, inputs_hash, metrics)
            VALUES ('automated_claim_verification', 'running', %s, %s, %s, %s, %s::jsonb)
            RETURNING id::text
            """,
            (
                STAGE_MODELS["entailment"],
                VERIFY_RUN_VERSION,
                json.dumps(params, ensure_ascii=False),
                hashlib.sha256(
                    "\n".join(sorted(item["evidence_id"] for item in items)).encode("utf-8")
                ).hexdigest(),
                json.dumps(metrics, ensure_ascii=False),
            ),
        ).fetchone()
    return row[0]


def run_metrics(
    summary: dict[str, Any],
    batches_total: int,
    batches_done: int,
) -> dict[str, Any]:
    return {
        "evidence_items": summary["n"],
        "batches_total": batches_total,
        "batches_done": batches_done,
        "final_auto": summary["final_auto"],
        "stage_verdicts": summary["by_stage"],
        "flags": summary["flags"],
    }


def update_run(
    con: psycopg.Connection,
    run_id: str,
    metrics: dict[str, Any],
    status: str | None = None,
) -> None:
    assignments = ["metrics = %s::jsonb"]
    params: list[Any] = [json.dumps(metrics, ensure_ascii=False)]
    if status is not None:
        assignments.append("status = %s")
        params.append(status)
    if status in {"completed", "failed"}:
        assignments.append("finished_at = now()")
    params.append(run_id)
    con.execute(f"UPDATE run SET {', '.join(assignments)} WHERE id = %s", params)


def insert_checks(
    con: psycopg.Connection,
    run_id: str | None,
    results: Sequence[dict[str, Any]],
) -> None:
    rows = []
    for result in results:
        det = result.get("deterministic")
        if isinstance(det, dict):
            rows.append(
                (
                    run_id,
                    result["claim_id"],
                    result["evidence_id"],
                    "deterministic",
                    det["verdict"],
                    None,
                    det.get("flags") or [],
                    det.get("reason"),
                    json.dumps(det.get("details") or {}, ensure_ascii=False),
                    None,
                    DET_VERSION,
                )
            )
        for stage in ("entailment", "adversarial"):
            payload = result.get(stage)
            if not isinstance(payload, dict):
                continue
            rows.append(
                (
                    run_id,
                    result["claim_id"],
                    result["evidence_id"],
                    stage,
                    payload.get("verdict", "error"),
                    payload.get("confidence"),
                    payload.get("flags") or [],
                    payload.get("reason"),
                    json.dumps(
                        {"attempts": payload.get("attempts")},
                        ensure_ascii=False,
                    ),
                    payload.get("model_id", STAGE_MODELS[stage]),
                    payload.get("prompt_version", STAGE_VERSIONS[stage]),
                )
            )
    if rows:
        with con.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO automated_check
                    (run_id, claim_id, evidence_id, stage, verdict, confidence,
                     flags, reason, details, model_id, prompt_version)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)
                """,
                rows,
            )


def write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )
    temp.replace(path)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--stages",
        nargs="+",
        choices=list(STAGES),
        default=list(STAGES),
        help="stages to run (default: all three)",
    )
    parser.add_argument("--batch-size", type=int, default=12)
    parser.add_argument("--max-tokens", type=int, default=3000)
    parser.add_argument("--limit", type=int, default=None, help="max evidence items (for smoke tests)")
    parser.add_argument(
        "--claim-id",
        action="append",
        dest="claim_ids",
        metavar="UUID",
        help="restrict to claim UUID(s); repeatable",
    )
    parser.add_argument("--commit", action="store_true", help="write automated_check + run")
    parser.add_argument(
        "--reuse-existing",
        action="store_true",
        help="with --commit: skip items that already have all requested stages for this prompt version",
    )
    parser.add_argument("--label", default="claim_verification_v1")
    args = parser.parse_args(argv)
    if args.batch_size < 1:
        parser.error("--batch-size must be >= 1")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be >= 1")
    if not args.label or Path(args.label).name != args.label:
        parser.error("--label must be a file name without directories")
    # stable order, no duplicate stages
    args.stages = [stage for stage in STAGES if stage in set(args.stages)]
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    output = REPORT_DIR / f"{args.label}.json"
    started = time.monotonic()
    report: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "status": "running",
        "committed": bool(args.commit),
        "stages": args.stages,
        "prompt_versions": {stage: STAGE_VERSIONS[stage] for stage in args.stages},
        "model": STAGE_MODELS["entailment"] if any(
            stage in args.stages for stage in ("entailment", "adversarial")
        ) else None,
        "params": {
            "batch_size": args.batch_size,
            "max_tokens": args.max_tokens,
            "limit": args.limit,
            "claim_ids": args.claim_ids,
            "reuse_existing": args.reuse_existing,
        },
        "run_id": None,
        "summary": {},
        "usage_totals": {},
        "results": [],
    }
    con = psycopg.connect(DSN, autocommit=True)
    client: httpx.Client | None = None
    run_id: str | None = None
    exit_code = 0
    try:
        items = load_items(con, args.claim_ids, args.limit)
        if args.commit and args.reuse_existing:
            done = existing_evidence_ids(con, args.stages)
            items = [item for item in items if item["evidence_id"] not in done]
        if not items:
            report["status"] = "completed"
            report["summary"] = summarize([])
            report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
            if args.commit:
                write_report(output, report)
            print(f"no evidence items to verify; report={output}")
            return 0
        batches_total = (len(items) + args.batch_size - 1) // args.batch_size
        if args.commit:
            run_id = create_run(con, args, items)
            report["run_id"] = run_id
        write_report(output, report)

        needs_llm = any(stage in args.stages for stage in ("entailment", "adversarial"))
        key = ec.load_key() if needs_llm else None
        client = httpx.Client(timeout=600.0) if needs_llm else None
        usage_totals: dict[str, int] = {}
        results_all: list[dict[str, Any]] = []
        batches_done = 0
        for batch_start in range(0, len(items), args.batch_size):
            batch = items[batch_start : batch_start + args.batch_size]
            det_results: dict[str, dict[str, Any]] = {}
            if "deterministic" in args.stages:
                det_results = {
                    item["evidence_id"]: deterministic_check(item) for item in batch
                }
            ent_results: dict[str, dict[str, Any]] = {}
            if "entailment" in args.stages:
                assert client is not None and key is not None
                ent_results = evaluate_llm_stage(
                    client,
                    key,
                    "entailment",
                    batch,
                    args.batch_size,
                    args.max_tokens,
                    usage_totals,
                )
            adv_results: dict[str, dict[str, Any]] = {}
            if "adversarial" in args.stages:
                assert client is not None and key is not None
                adv_results = evaluate_llm_stage(
                    client,
                    key,
                    "adversarial",
                    batch,
                    args.batch_size,
                    args.max_tokens,
                    usage_totals,
                )
            batch_records: list[dict[str, Any]] = []
            for item in batch:
                evidence_id = item["evidence_id"]
                det = det_results.get(evidence_id)
                ent = ent_results.get(evidence_id)
                adv = adv_results.get(evidence_id)
                record = {
                    "claim_id": item["claim_id"],
                    "evidence_id": evidence_id,
                    "source_key": item["source_key"],
                    "page": item["evidence_page"],
                    "ordinal": item["ordinal"],
                    "chunk_id": item["chunk_id"],
                    "claim": item["claim_text"],
                    "claim_type": item["claim_type"],
                    "quote": item["quote"],
                    "deterministic": det,
                    "entailment": ent,
                    "adversarial": adv,
                    "final_auto": final_auto_status(det, ent, adv),
                }
                batch_records.append(record)
            results_all.extend(batch_records)
            batches_done += 1
            summary = summarize(results_all)
            report["results"] = results_all
            report["summary"] = summary
            report["usage_totals"] = usage_totals
            if args.commit:
                with con.transaction():
                    insert_checks(con, run_id, batch_records)
                    update_run(
                        con,
                        run_id,
                        run_metrics(summary, batches_total, batches_done),
                    )
            write_report(output, report)
            print(
                f"[{batches_done}/{batches_total}] items={len(batch)} "
                f"final={summary['final_auto']} elapsed={time.monotonic() - started:.1f}s",
                flush=True,
            )

        summary = summarize(results_all)
        if args.commit:
            with con.transaction():
                update_run(
                    con,
                    run_id,
                    run_metrics(summary, batches_total, batches_done),
                    status="completed",
                )
        report["status"] = "completed"
        report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        report["summary"] = summary
        report["usage_totals"] = usage_totals
        write_report(output, report)
        print(
            f"done: items={len(results_all)} summary={json.dumps(summary['final_auto'], ensure_ascii=False)} "
            f"committed={args.commit} output={output}"
        )
    except BaseException as exc:
        report["status"] = "failed"
        report["error"] = f"{type(exc).__name__}: {exc}"
        report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        report["summary"] = summarize(report.get("results", []))
        if run_id:
            try:
                with con.transaction():
                    update_run(
                        con,
                        run_id,
                        run_metrics(report["summary"], 0, 0),
                        status="failed",
                    )
            except Exception as metadata_exc:  # pragma: no cover
                print(f"warning: failed to update run metadata: {metadata_exc}", file=sys.stderr)
        try:
            write_report(output, report)
        except Exception as report_exc:  # pragma: no cover
            print(f"warning: failed to write failure report: {report_exc}", file=sys.stderr)
        raise
    finally:
        if client is not None:
            client.close()
        con.close()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
