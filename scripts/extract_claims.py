#!/usr/bin/env python3
"""Extract candidate claims with Gemma and validate exact quotes.

The model returns JSON only. Code checks that every quote is an exact
substring of the referenced chunk; rejected candidates are logged, never
written to the database. Accepted candidates are stored with status
'candidate' and verified=false.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import httpx
import psycopg

ROOT = Path(__file__).resolve().parents[1]
DSN = os.environ.get("H2_DSN", "postgresql://postgres@127.0.0.1:55432/human2")
API = "http://127.0.0.1:8888/v1/chat/completions"
PROFILE = Path.home() / ".dsh" / "profiles" / "desktop" / "cordis.patch.yml"
MODEL = "gemma-4-26B-A4B-it-qat-UD-Q4_K_XL"
PROMPT_VERSION = "claim_extract_v0.1"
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


def load_key() -> str:
    match = re.search(
        r"Authorization:\s*Bearer\s+(sk-unsloth-\S+)",
        PROFILE.read_text(encoding="utf-8", errors="ignore"),
    )
    if not match:
        raise SystemExit("API key not found in DSH profile")
    return match.group(1)


def extract_json(content: str) -> dict:
    text = content.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in response")
    return json.loads(text[start : end + 1])


def normalize_text(value: str) -> str:
    """Normalize PDF line wraps/whitespace; wording itself must remain identical."""
    value = re.sub(r"-\s*\n\s*", "", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-key", default="fresco-faq-2012")
    parser.add_argument("--max-pages", type=int, default=4)
    parser.add_argument("--limit-chunks", type=int, default=14)
    parser.add_argument("--max-tokens", type=int, default=1400)
    parser.add_argument("--commit", action="store_true", help="write accepted candidates to PostgreSQL")
    parser.add_argument("--label", default="claim_extraction_faq_dryrun")
    args = parser.parse_args()

    with psycopg.connect(DSN) as con:
        rows = con.execute(
            """
            SELECT c.id, c.page_start, c.ordinal, c.text
            FROM chunk c
            JOIN source_file f ON f.id = c.file_id
            JOIN source s ON s.id = f.source_id
            WHERE s.source_key = %s AND c.page_start <= %s
            ORDER BY c.page_start, c.ordinal
            LIMIT %s
            """,
            (args.source_key, args.max_pages, args.limit_chunks),
        ).fetchall()
        chunks = [
            {"chunk_id": str(row[0]), "page": row[1], "ordinal": row[2], "text": row[3]}
            for row in rows
        ]
        if not chunks:
            raise SystemExit("No chunks selected")
        blocks = []
        for index, chunk in enumerate(chunks, start=1):
            blocks.append(
                f"[{index}] source={args.source_key} page={chunk['page']} ordinal={chunk['ordinal']}\n"
                f"{chunk['text']}\n"
            )
        prompt = (
            "Ты — экстрактор кандидатов утверждений для исследовательской базы. "
            "Опирайся только на фрагменты ниже. Верни СТРОГО JSON без markdown и пояснений.\n"
            "Формат: {\"claims\":[{\"ref\":<номер фрагмента>,"
            "\"claim\":\"одно проверяемое утверждение на русском\","
            "\"quote\":\"точная дословная подстрока из указанного фрагмента\","
            "\"claim_type\":\"fact|empirical_pattern|theoretical_position|hypothesis|forecast|value_judgment|political_statement|assumption|other\","
            "\"confidence\":\"A|B|C|D|U\"}]}\n"
            "Правила: 3–5 утверждений; quote обязан дословно встречаться в тексте фрагмента "
            "(не пересказывай, не исправляй слова и знаки); claim — краткая формулировка; "
            "если подходящей дословной цитаты нет — пропусти. Не используй внешние знания.\n\n"
            "Фрагменты:\n" + "\n".join(blocks)
        )
        key = load_key()
        response = httpx.post(
            API,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": args.max_tokens,
                "temperature": 0,
                "chat_template_kwargs": {"enable_thinking": False},
            },
            timeout=600.0,
        )
        if response.status_code != 200:
            raise SystemExit(f"HTTP {response.status_code}: {response.text[:1000]}")
        payload = response.json()
        content = (payload["choices"][0].get("message") or {}).get("content") or ""
        accepted: list[dict] = []
        rejected: list[dict] = []
        try:
            parsed = extract_json(content)
        except Exception as exc:
            parsed = None
            rejected.append({"reason": f"invalid JSON: {exc}", "raw": content[:1000]})

        raw_claims = parsed.get("claims", []) if isinstance(parsed, dict) else []
        if not isinstance(raw_claims, list):
            raw_claims = []
        for item in raw_claims:
            if not isinstance(item, dict):
                rejected.append({"reason": "not an object", "item": item})
                continue
            ref = item.get("ref")
            if not isinstance(ref, int) or not (1 <= ref <= len(chunks)):
                rejected.append({"reason": "invalid ref", "item": item})
                continue
            chunk = chunks[ref - 1]
            quote = item.get("quote")
            claim_text = item.get("claim")
            if not isinstance(quote, str) or not quote.strip() or not isinstance(claim_text, str) or not claim_text.strip():
                rejected.append({"reason": "empty quote/claim", "item": item})
                continue
            quote = quote.strip()
            normalized_chunk = normalize_text(chunk["text"])
            normalized_quote = normalize_text(quote)
            position = normalized_chunk.find(normalized_quote)
            if position < 0:
                rejected.append(
                    {
                        "reason": "quote not found verbatim in referenced chunk",
                        "ref": ref,
                        "claim": claim_text[:300],
                        "quote": quote[:500],
                    }
                )
                continue
            claim_type = item.get("claim_type") if item.get("claim_type") in ALLOWED_TYPES else "other"
            model_confidence = item.get("confidence") if item.get("confidence") in {"A", "B", "C", "D", "U"} else "U"
            accepted.append(
                {
                    "ref": ref,
                    "chunk_id": chunk["chunk_id"],
                    "page": chunk["page"],
                    "claim": claim_text,
                    "quote": normalized_quote,
                    "claim_type": claim_type,
                    "confidence": "U",
                    "model_confidence": model_confidence,
                    "char_start": position,
                    "char_end": position + len(normalized_quote),
                    "quote_sha256": hashlib.sha256(normalized_quote.encode("utf-8")).hexdigest(),
                }
            )

        run_id = None
        if args.commit and accepted:
            with con.transaction():
                run_id = con.execute(
                    """
                    INSERT INTO run
                        (kind, status, model_id, prompt_version, params, inputs_hash, metrics, finished_at)
                    VALUES ('claim_extraction', 'completed', %s, %s, %s, %s, %s, now())
                    RETURNING id
                    """,
                    (
                        MODEL,
                        PROMPT_VERSION,
                        json.dumps(
                            {"source_key": args.source_key, "max_pages": args.max_pages, "chunks": len(chunks)},
                            ensure_ascii=False,
                        ),
                        hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                        json.dumps(
                            {"accepted": len(accepted), "rejected": len(rejected)},
                            ensure_ascii=False,
                        ),
                    ),
                ).fetchone()[0]
                for candidate in accepted:
                    claim_id = con.execute(
                        """
                        INSERT INTO claim
                            (text, claim_type, confidence, status, created_by)
                        VALUES (%s, %s, %s, 'candidate', %s)
                        RETURNING id
                        """,
                        (candidate["claim"], candidate["claim_type"], candidate["confidence"], MODEL),
                    ).fetchone()[0]
                    con.execute(
                        """
                        INSERT INTO evidence_span
                            (claim_id, chunk_id, relation, quote, quote_sha256, page,
                             char_start, char_end, verified)
                        VALUES (%s, %s, 'support', %s, %s, %s, %s, %s, false)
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
                    )
            con.commit()
        report = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "model": MODEL,
            "prompt_version": PROMPT_VERSION,
            "source_key": args.source_key,
            "chunks": len(chunks),
            "usage": payload.get("usage"),
            "finish_reason": payload["choices"][0].get("finish_reason"),
            "accepted": accepted,
            "rejected": rejected,
            "run_id": str(run_id) if run_id else None,
            "committed": bool(args.commit and accepted),
            "raw_response": content,
        }
        out = ROOT / "benchmarks" / "stage0" / f"{args.label}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n",
            encoding="utf-8",
        )
        print(
            f"chunks={len(chunks)}, accepted={len(accepted)}, rejected={len(rejected)}, "
            f"committed={report['committed']}, output={out}"
        )
        for candidate in accepted:
            print("ACCEPT", candidate["page"], candidate["claim"][:160], "| quote:", candidate["quote"][:80])
        for candidate in rejected:
            print("REJECT", candidate.get("reason"), candidate.get("claim", "")[:100])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
