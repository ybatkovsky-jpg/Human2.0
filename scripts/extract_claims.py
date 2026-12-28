#!/usr/bin/env python3
"""Extract candidate claims with Gemma, validate exact quotes, batch/idempotent.

The model returns JSON only. Code checks that every quote is an exact
substring of the referenced chunk after whitespace/PDF-line-wrap
normalization; rejected candidates are logged in the report, never written
to the database. Accepted candidates are stored with status 'candidate' and
verified=false; model confidence is kept only as a reference.

Idempotency is enforced by the database (migration 0002_claim_dedup.sql):

* claim.text_sha256 = SHA-256 of whitespace-normalized claim text; the same
  wording reuses the existing claim row;
* evidence_span identity = (claim_id, chunk_id, quote_sha256, relation); the
  same quote for the same claim/chunk is stored once;
* the same claim may still gain new evidence spans from other chunks/quotes.

Batching: chunks are processed in deterministic order (source_key, page,
ordinal, id), ``--batch-size`` chunks per model request.  A long run commits
each completed batch separately and updates the report after every batch, so
an interrupted run keeps finished work and can simply be restarted (finished
candidates are deduplicated).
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
API = "http://127.0.0.1:8888/v1/chat/completions"
PROFILE = Path.home() / ".dsh" / "profiles" / "desktop" / "cordis.patch.yml"
MODEL = "gemma-4-26B-A4B-it-qat-UD-Q4_K_XL"
PROMPT_VERSION = "claim_extract_v0.3"
REPORT_DIR = ROOT / "benchmarks" / "stage0"
ALLOWED_TYPES = {
    "fact",
    "empirical_pattern",
    "theoretical_position",
    "hypothesis",
    "forecast",
    "value_judgment",
    "political_statement",
    "assumption",
    "other",
}
ALLOWED_CONFIDENCE = {"A", "B", "C", "D", "U"}
HYPHEN_WRAP = re.compile(r"-\s*\n\s*")


def load_key() -> str:
    match = re.search(
        r"Authorization:\s*Bearer\s+(sk-unsloth-\S+)",
        PROFILE.read_text(encoding="utf-8", errors="ignore"),
    )
    if not match:
        raise SystemExit("API key not found in DSH profile")
    return match.group(1)


def extract_json(content: str) -> Any:
    """Parse a JSON object or array, tolerating fences and short prose around it.

    Gemma usually follows the requested {"claims": [...]} object, but
    intermittently emits a top-level array of claims. Both shapes are
    accepted by validate_output; anything else is rejected there.
    """
    text = (content or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)

    def loads_or_none(candidate: str) -> Any:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            return None

    repaired = _escape_controls_in_strings(text)
    # Rare model typo: {"ref=59,"claim":...} instead of {"ref":59,"claim":...}.
    # Only applied after raw parsing failed; does not touch JSON string content.
    ref_fixed = re.sub(r'"ref\s*=\s*(\d+)\s*,', r'"ref":\1,', repaired)
    for candidate in dict.fromkeys([text, repaired, ref_fixed]):
        parsed = loads_or_none(candidate)
        if isinstance(parsed, (dict, list)):
            return parsed
    decoder = json.JSONDecoder()
    for candidate in dict.fromkeys([repaired, ref_fixed]):
        for position, char in enumerate(candidate):
            if char not in "{[":
                continue
            try:
                parsed, _ = decoder.raw_decode(candidate[position:])
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, list) or (isinstance(parsed, dict) and "claims" in parsed):
                return parsed
    raise ValueError("no JSON object or array in response")


def _escape_controls_in_strings(text: str) -> str:
    """Escape raw control characters inside JSON strings (models emit them).

    Newlines/tabs inside a JSON string are invalid JSON. Replacing them with
    their JSON escapes repairs the framing without changing the text.
    """
    output: list[str] = []
    in_string = False
    escaped = False
    for char in text:
        if not in_string:
            output.append(char)
            if char == '"':
                in_string = True
            continue
        if escaped:
            output.append(char)
            escaped = False
            continue
        if char == "\\":
            output.append(char)
            escaped = True
        elif char == '"':
            output.append(char)
            in_string = False
        elif char == "\n":
            output.append("\\n")
        elif char == "\r":
            output.append("\\r")
        elif char == "\t":
            output.append("\\t")
        elif ord(char) < 0x20:
            output.append(" ")
        else:
            output.append(char)
    return "".join(output)


def normalize_text(value: str) -> str:
    """Normalize PDF line wraps/whitespace; wording itself must remain identical."""
    value = HYPHEN_WRAP.sub("", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def normalize_claim_text(value: str) -> str:
    """Whitespace-only normalization for the model-written claim wording."""
    return re.sub(r"\s+", " ", value).strip()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def claim_text_sha256(text: str) -> str:
    return sha256_text(normalize_claim_text(text))


def normalize_with_map(value: str) -> tuple[str, list[int]]:
    """Return normalize_text(value) and the source index of every output char.

    The character map lets us store evidence offsets that point into the
    original chunk text even when the quote was matched after collapsing PDF
    whitespace or removing a line-wrap hyphen.
    """
    kept: list[tuple[str, int]] = []
    index = 0
    while index < len(value):
        if value[index] == "-":
            match = HYPHEN_WRAP.match(value, index)
            if match:
                index = match.end()
                continue
        kept.append((value[index], index))
        index += 1

    collapsed: list[tuple[str, int]] = []
    for char, position in kept:
        if char.isspace():
            if collapsed and collapsed[-1][0] == " ":
                continue
            collapsed.append((" ", position))
        else:
            collapsed.append((char, position))

    start, end = 0, len(collapsed)
    while start < end and collapsed[start][0] == " ":
        start += 1
    while end > start and collapsed[end - 1][0] == " ":
        end -= 1
    selected = collapsed[start:end]
    return "".join(char for char, _ in selected), [position for _, position in selected]


def locate_quote(chunk_text: str, normalized_quote: str) -> tuple[int, int, int] | None:
    """Find a normalized quote and return (normalized_pos, orig_start, orig_end)."""
    normalized_chunk, positions = normalize_with_map(chunk_text)
    position = normalized_chunk.find(normalized_quote)
    if position < 0 or not positions:
        return None
    end_index = position + len(normalized_quote)
    return position, positions[position], positions[end_index - 1] + 1


def build_prompt(chunks: Sequence[dict[str, Any]]) -> str:
    blocks = []
    for index, chunk in enumerate(chunks, start=1):
        blocks.append(
            f"[{index}] source={chunk['source_key']} page={chunk['page']} ordinal={chunk['ordinal']}\n"
            f"{chunk['text']}\n"
        )
    return (
        "Ты — экстрактор кандидатов утверждений для исследовательской базы. "
        "Опирайся только на фрагменты ниже; не используй внешние знания. "
        "Верни СТРОГО JSON без markdown и пояснений: ровно один объект вида "
        "{\"claims\":[…]} (не массив верхнего уровня).\n"
        "Формат: {\"claims\":[{\"ref\":<номер фрагмента>,"
        "\"claim\":\"одно проверяемое утверждение на русском\","
        "\"quote\":\"точная дословная подстрока из указанного фрагмента\","
        "\"claim_type\":\"fact|empirical_pattern|theoretical_position|hypothesis|forecast|value_judgment|political_statement|assumption|other\","
        "\"confidence\":\"A|B|C|D|U\"}]}\n"
        "Правила: верни 1–2 наиболее важных проверяемых утверждения на каждый фрагмент; "
        "quote обязан дословно встречаться в тексте указанного фрагмента "
        "(не пересказывай, не исправляй слова и знаки); claim — краткая формулировка; "
        "если подходящей дословной цитаты нет — пропусти фрагмент. "
        "Уверенность модели сохраняется только как справочная и не влияет на статус.\n\n"
        "Фрагменты:\n" + "\n".join(blocks)
    )


def validate_output(
    content: str,
    chunks: Sequence[dict[str, Any]],
    batch_index: int | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Validate one model answer against its chunks; never trust the model."""
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    try:
        parsed = extract_json(content)
    except Exception as exc:
        rejected.append(
            {
                "batch": batch_index,
                "reason": f"invalid JSON: {exc}",
                "raw": (content or "")[:1000],
            }
        )
        return accepted, rejected
    if isinstance(parsed, list):
        raw_claims = parsed
    elif isinstance(parsed, dict):
        if "claims" not in parsed:
            rejected.append(
                {"batch": batch_index, "reason": "top-level JSON object has no 'claims' key"}
            )
            return accepted, rejected
        raw_claims = parsed["claims"]
        if not isinstance(raw_claims, list):
            rejected.append({"batch": batch_index, "reason": "claims is not a list"})
            raw_claims = []
    else:
        rejected.append({"batch": batch_index, "reason": "top-level JSON value is not an object or array"})
        return accepted, rejected

    for item in raw_claims:
        if not isinstance(item, dict):
            rejected.append({"batch": batch_index, "reason": "not an object", "item": item})
            continue
        model_ref = item.get("ref")
        ref_valid = (
            not isinstance(model_ref, bool)
            and isinstance(model_ref, int)
            and 1 <= model_ref <= len(chunks)
        )
        quote = item.get("quote")
        raw_claim = item.get("claim")
        if (
            not isinstance(quote, str)
            or not quote.strip()
            or not isinstance(raw_claim, str)
            or not raw_claim.strip()
        ):
            rejected.append(
                {
                    "batch": batch_index,
                    "model_ref": model_ref,
                    "reason": "empty quote/claim",
                    "item": item,
                }
            )
            continue
        claim_text = normalize_claim_text(raw_claim)
        normalized_quote = normalize_text(quote)
        if not claim_text or not normalized_quote:
            rejected.append(
                {
                    "batch": batch_index,
                    "model_ref": model_ref,
                    "reason": "quote/claim empty after normalization",
                    "item": item,
                }
            )
            continue

        # The model's ref is a hint. If it points at a chunk containing the
        # exact quote, use it. Otherwise accept only when the same normalized
        # quote occurs verbatim in exactly one chunk of this batch; an
        # ambiguous or absent quote is rejected.
        chunk: dict[str, Any] | None = None
        located: tuple[int, int, int] | None = None
        actual_ref: int | None = None
        ref_match = "model_ref"
        if ref_valid:
            candidate_chunk = chunks[model_ref - 1]
            candidate_located = locate_quote(candidate_chunk["text"], normalized_quote)
            if candidate_located is not None:
                chunk = candidate_chunk
                located = candidate_located
                actual_ref = model_ref
        if located is None:
            hits = []
            for index, candidate_chunk in enumerate(chunks, start=1):
                candidate_located = locate_quote(candidate_chunk["text"], normalized_quote)
                if candidate_located is not None:
                    hits.append((index, candidate_chunk, candidate_located))
            if len(hits) == 1:
                actual_ref, chunk, located = hits[0]
                ref_match = "quote_unique"
            elif len(hits) > 1:
                rejected.append(
                    {
                        "batch": batch_index,
                        "model_ref": model_ref,
                        "reason": "quote ambiguous across chunks",
                        "matching_refs": [hit[0] for hit in hits],
                        "claim": claim_text[:300],
                        "quote": quote[:500],
                    }
                )
                continue
            else:
                reason = (
                    "quote not found verbatim in referenced chunk"
                    if ref_valid
                    else "invalid ref"
                )
                rejected.append(
                    {
                        "batch": batch_index,
                        "model_ref": model_ref,
                        "reason": reason,
                        "claim": claim_text[:300],
                        "quote": quote[:500],
                    }
                )
                continue
        assert chunk is not None and located is not None and actual_ref is not None
        base = {
            "batch": batch_index,
            "ref": actual_ref,
            "model_ref": model_ref,
            "ref_match": ref_match,
            "source_key": chunk["source_key"],
            "chunk_id": chunk["chunk_id"],
            "page": chunk["page"],
            "ordinal": chunk["ordinal"],
        }
        normalized_position, char_start, char_end = located
        claim_type = item.get("claim_type") if item.get("claim_type") in ALLOWED_TYPES else "other"
        model_confidence = (
            item.get("confidence") if item.get("confidence") in ALLOWED_CONFIDENCE else "U"
        )
        accepted.append(
            {
                **base,
                "claim": claim_text,
                "quote": normalized_quote,
                "claim_type": claim_type,
                "confidence": "U",
                "model_confidence": model_confidence,
                "quote_sha256": sha256_text(normalized_quote),
                "claim_text_sha256": sha256_text(claim_text),
                # Offsets point into the original chunk.text; the stored quote
                # is the whitespace-normalized form of that slice.
                "char_start": char_start,
                "char_end": char_end,
                "normalized_char_start": normalized_position,
            }
        )
    return accepted, rejected


def load_chunks(
    con: psycopg.Connection,
    source_keys: Sequence[str] | None,
    max_pages: int | None,
    limit_chunks: int | None,
    chunk_ids: Sequence[str] | None = None,
) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        SELECT c.id, s.source_key, c.page_start, c.ordinal, c.text, c.sha256
        FROM chunk c
        JOIN source_file f ON f.id = c.file_id
        JOIN source s ON s.id = f.source_id
        WHERE (%s::text[] IS NULL OR s.source_key = ANY(%s))
          AND (%s::int IS NULL OR c.page_start <= %s)
          AND (%s::text[] IS NULL OR c.id::text = ANY(%s))
        ORDER BY s.source_key, c.page_start NULLS LAST, c.ordinal, c.id
        LIMIT %s
        """,
        (
            list(source_keys) if source_keys else None,
            list(source_keys) if source_keys else None,
            max_pages,
            max_pages,
            list(chunk_ids) if chunk_ids else None,
            list(chunk_ids) if chunk_ids else None,
            limit_chunks,
        ),
    ).fetchall()
    return [
        {
            "chunk_id": str(row[0]),
            "source_key": row[1],
            "page": row[2],
            "ordinal": row[3],
            "text": row[4],
            "sha256": row[5],
        }
        for row in rows
    ]


def _inputs_hash(chunks: Sequence[dict[str, Any]]) -> str:
    payload = json.dumps(
        [{"chunk_id": chunk["chunk_id"], "sha256": chunk.get("sha256")} for chunk in chunks],
        ensure_ascii=False,
        sort_keys=True,
    )
    return sha256_text(payload)


def create_run(
    con: psycopg.Connection,
    args: argparse.Namespace,
    chunks: Sequence[dict[str, Any]],
    batches_total: int,
) -> str:
    params = {
        "source_keys": args.source_keys,
        "max_pages": args.max_pages,
        "limit_chunks": args.limit_chunks,
        "batch_size": args.batch_size,
        "max_tokens": args.max_tokens,
        "chunk_ids": args.chunk_ids,
    }
    metrics = {"chunks": len(chunks), "batches_total": batches_total}
    with con.transaction():
        row = con.execute(
            """
            INSERT INTO run
                (kind, status, model_id, prompt_version, params, inputs_hash, metrics)
            VALUES ('claim_extraction', 'running', %s, %s, %s, %s, %s::jsonb)
            RETURNING id
            """,
            (
                MODEL,
                PROMPT_VERSION,
                json.dumps(params, ensure_ascii=False),
                _inputs_hash(chunks),
                json.dumps(metrics, ensure_ascii=False),
            ),
        ).fetchone()
    return str(row[0])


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


def run_metrics(
    counts: dict[str, int],
    chunks_count: int,
    batches_total: int,
    batches_done: int,
) -> dict[str, Any]:
    return {
        "chunks": chunks_count,
        "batches_total": batches_total,
        "batches_done": batches_done,
        "accepted": counts.get("accepted", 0),
        "rejected": counts.get("rejected", 0),
        "inserted_claims": counts.get("inserted_claims", 0),
        "reused_claims": counts.get("reused_claims", 0),
        "inserted_evidence": counts.get("inserted_evidence", 0),
        "duplicate_evidence": counts.get("duplicate_evidence", 0),
    }


def insert_candidates(
    con: psycopg.Connection,
    candidates: Sequence[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Insert accepted candidates with database-enforced deduplication.

    Caller owns the transaction. Returns per-candidate outcomes and counts.
    """
    outcomes: list[dict[str, Any]] = []
    counts = {
        "inserted_claims": 0,
        "reused_claims": 0,
        "inserted_evidence": 0,
        "duplicate_evidence": 0,
    }
    for candidate in candidates:
        text_hash = candidate["claim_text_sha256"]
        row = con.execute(
            """
            INSERT INTO claim
                (text, text_sha256, claim_type, confidence, status, created_by)
            VALUES (%s, %s, %s, %s, 'candidate', %s)
            ON CONFLICT (text_sha256) DO NOTHING
            RETURNING id
            """,
            (
                candidate["claim"],
                text_hash,
                candidate["claim_type"],
                candidate["confidence"],
                MODEL,
            ),
        ).fetchone()
        if row is not None:
            claim_id = str(row[0])
            claim_status = "inserted"
            counts["inserted_claims"] += 1
        else:
            row = con.execute(
                "SELECT id FROM claim WHERE text_sha256 = %s",
                (text_hash,),
            ).fetchone()
            if row is None:
                raise RuntimeError("claim insert conflicted but existing claim was not found")
            claim_id = str(row[0])
            claim_status = "reused"
            counts["reused_claims"] += 1

        evidence_row = con.execute(
            """
            INSERT INTO evidence_span
                (claim_id, chunk_id, relation, quote, quote_sha256, page,
                 char_start, char_end, verified)
            VALUES (%s, %s, 'support', %s, %s, %s, %s, %s, false)
            ON CONFLICT (claim_id, chunk_id, quote_sha256, relation) DO NOTHING
            RETURNING id
            """,
            (
                claim_id,
                candidate["chunk_id"],
                candidate["quote"],
                candidate["quote_sha256"],
                candidate["page"],
                candidate["char_start"],
                candidate["char_end"],
            ),
        ).fetchone()
        if evidence_row is not None:
            evidence_status = "inserted"
            counts["inserted_evidence"] += 1
        else:
            evidence_status = "duplicate"
            counts["duplicate_evidence"] += 1
        outcomes.append(
            {
                "claim_id": claim_id,
                "claim_status": claim_status,
                "evidence_status": evidence_status,
            }
        )
    return outcomes, counts


def call_model(
    client: httpx.Client,
    key: str,
    prompt: str,
    max_tokens: int,
    retries: int = 2,
) -> tuple[str, dict[str, Any] | None, str | None]:
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    last_error = ""
    for attempt in range(retries + 1):
        try:
            response = client.post(API, headers=headers, json=payload)
            if response.status_code == 200:
                data = response.json()
                choice = data["choices"][0]
                content = (choice.get("message") or {}).get("content") or ""
                if not isinstance(content, str):
                    content = json.dumps(content, ensure_ascii=False)
                return content, data.get("usage"), choice.get("finish_reason")
            body = response.text[:500]
            if response.status_code in {429, 500, 502, 503, 504} and attempt < retries:
                last_error = f"HTTP {response.status_code}: {body}"
            else:
                raise RuntimeError(f"model HTTP {response.status_code}: {body}")
        except httpx.HTTPError as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt >= retries:
                raise RuntimeError(
                    f"model request failed after {retries + 1} attempts: {last_error}"
                ) from exc
        time.sleep(min(2**attempt, 10))
    raise RuntimeError(f"model request failed after {retries + 1} attempts: {last_error}")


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
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--source-key",
        action="append",
        dest="source_keys",
        metavar="KEY",
        help="restrict to a source_key; repeatable; default: all sources",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="only chunks with page_start <= N",
    )
    parser.add_argument(
        "--limit-chunks",
        type=int,
        default=None,
        help="maximum number of selected chunks",
    )
    parser.add_argument(
        "--chunk-id",
        action="append",
        dest="chunk_ids",
        metavar="UUID",
        help="exact chunk id to retry/select; repeatable",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=8,
        help="chunks per model request (default: 8)",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=4096,
        help="max output tokens per model request (default: 4096)",
    )
    parser.add_argument(
        "--commit",
        action="store_true",
        help="write accepted candidates to PostgreSQL",
    )
    parser.add_argument(
        "--label",
        default="claim_extraction",
        help="report file stem in benchmarks/stage0",
    )
    args = parser.parse_args(argv)
    if args.batch_size < 1:
        parser.error("--batch-size must be >= 1")
    if args.limit_chunks is not None and args.limit_chunks < 1:
        parser.error("--limit-chunks must be >= 1")
    if args.max_pages is not None and args.max_pages < 1:
        parser.error("--max-pages must be >= 1")
    if not args.label or Path(args.label).name != args.label:
        parser.error("--label must be a file name without directories")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    output = REPORT_DIR / f"{args.label}.json"
    counts = {
        "accepted": 0,
        "rejected": 0,
        "inserted_claims": 0,
        "reused_claims": 0,
        "inserted_evidence": 0,
        "duplicate_evidence": 0,
        "batches_done": 0,
    }
    reject_reasons: Counter[str] = Counter()
    report: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "model": MODEL,
        "prompt_version": PROMPT_VERSION,
        "params": {
            "source_keys": args.source_keys,
            "max_pages": args.max_pages,
            "limit_chunks": args.limit_chunks,
            "chunk_ids": args.chunk_ids,
            "batch_size": args.batch_size,
            "max_tokens": args.max_tokens,
        },
        "status": "running",
        "committed": bool(args.commit),
        "run_id": None,
        "chunks": 0,
        "batches_total": 0,
        "counts": counts,
        "reject_reasons": {},
        "accepted": [],
        "rejected": [],
        "batches": [],
    }
    con = psycopg.connect(DSN, autocommit=True)
    run_id: str | None = None
    try:
        chunks = load_chunks(
            con,
            args.source_keys,
            args.max_pages,
            args.limit_chunks,
            args.chunk_ids,
        )
        if not chunks:
            raise SystemExit("No chunks selected")
        batches = [
            chunks[start : start + args.batch_size]
            for start in range(0, len(chunks), args.batch_size)
        ]
        report["chunks"] = len(chunks)
        report["batches_total"] = len(batches)
        if args.commit:
            run_id = create_run(con, args, chunks, len(batches))
            report["run_id"] = run_id
        write_report(output, report)
        key = load_key()

        with httpx.Client(timeout=600.0) as client:
            for batch_index, batch in enumerate(batches, start=1):
                started = time.monotonic()
                content, usage, finish_reason = call_model(
                    client,
                    key,
                    build_prompt(batch),
                    args.max_tokens,
                )
                accepted, rejected = validate_output(content, batch, batch_index)
                batch_counts = {
                    "inserted_claims": 0,
                    "reused_claims": 0,
                    "inserted_evidence": 0,
                    "duplicate_evidence": 0,
                }
                if args.commit and accepted:
                    with con.transaction():
                        outcomes, batch_counts = insert_candidates(con, accepted)
                        for candidate, outcome in zip(accepted, outcomes):
                            candidate.update(outcome)
                        for name, value in batch_counts.items():
                            counts[name] += value
                        update_run(
                            con,
                            run_id,
                            run_metrics(
                                {
                                    **counts,
                                    "accepted": counts["accepted"] + len(accepted),
                                    "rejected": counts["rejected"] + len(rejected),
                                },
                                len(chunks),
                                len(batches),
                                batch_index,
                            ),
                        )
                counts["accepted"] += len(accepted)
                counts["rejected"] += len(rejected)
                counts["batches_done"] = batch_index
                for candidate in rejected:
                    reject_reasons[str(candidate.get("reason", "unknown"))] += 1

                elapsed = time.monotonic() - started
                report["accepted"].extend(accepted)
                report["rejected"].extend(rejected)
                report["reject_reasons"] = dict(reject_reasons)
                report["counts"] = counts
                report["batches"].append(
                    {
                        "index": batch_index,
                        "chunk_ids": [chunk["chunk_id"] for chunk in batch],
                        "usage": usage,
                        "finish_reason": finish_reason,
                        "accepted": len(accepted),
                        "rejected": len(rejected),
                        "elapsed_s": round(elapsed, 2),
                        "raw_response": content,
                    }
                )
                write_report(output, report)
                print(
                    f"[{batch_index}/{len(batches)}] chunks={len(batch)} "
                    f"accepted={len(accepted)} rejected={len(rejected)} "
                    f"new_claims={batch_counts['inserted_claims']} "
                    f"new_evidence={batch_counts['inserted_evidence']} "
                    f"{elapsed:.1f}s",
                    flush=True,
                )

        if run_id:
            with con.transaction():
                update_run(
                    con,
                    run_id,
                    run_metrics(counts, len(chunks), len(batches), len(batches)),
                    status="completed",
                )
        report["status"] = "completed"
        report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        report["counts"] = counts
        write_report(output, report)
        print(
            f"done: chunks={len(chunks)}, batches={len(batches)}, "
            f"accepted={counts['accepted']}, rejected={counts['rejected']}, "
            f"committed={args.commit}, output={output}"
        )
        print(
            f"claims inserted={counts['inserted_claims']} reused={counts['reused_claims']} "
            f"evidence inserted={counts['inserted_evidence']} "
            f"duplicate={counts['duplicate_evidence']}"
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
                    update_run(
                        con,
                        run_id,
                        run_metrics(
                            counts,
                            report["chunks"],
                            report["batches_total"],
                            counts.get("batches_done", 0),
                        ),
                        status="failed",
                    )
            except Exception as metadata_exc:  # pragma: no cover - best effort audit
                print(f"warning: failed to update run metadata: {metadata_exc}", file=sys.stderr)
        try:
            write_report(output, report)
        except Exception as report_exc:  # pragma: no cover - best effort audit
            print(f"warning: failed to write failure report: {report_exc}", file=sys.stderr)
        raise
    finally:
        con.close()


if __name__ == "__main__":
    raise SystemExit(main())
