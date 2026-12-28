#!/usr/bin/env python3
"""Stage 0 mini-benchmark of the local Gemma server on ingested Fresco texts.

Builds page-marked prompts from PostgreSQL chunks and asks the local
OpenAI-compatible server for key claims with explicit page citations.
Only metadata, timings and the generated answer are written to benchmarks/.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import psycopg

ROOT = Path(__file__).resolve().parents[1]
DSN = os.environ.get("H2_DSN", "postgresql://postgres@127.0.0.1:55432/human2")
API = "http://127.0.0.1:8888/v1/chat/completions"
PROFILE = Path.home() / ".dsh" / "profiles" / "desktop" / "cordis.patch.yml"

PROMPT = """Ты — исследовательский ассистент. Ниже фрагменты книг с маркерами вида [KEY стр. N].
Задача: сформулируй ровно 5 ключевых тезисов о ресурсно-ориентированной экономике и модели Проекта Венера, опираясь ТОЛЬКО на приведённый текст.
Формат: нумерованный список; каждый тезис — 1–2 предложения; после каждого тезиса в скобках укажи источник и страницу точно в формате (KEY стр. N).
Если в тексте нет ответа, так и скажи. Не используй внешние знания.

ТЕКСТ:
{text}
"""


def load_key() -> str:
    match = re.search(
        r"Authorization:\s*Bearer\s+(sk-unsloth-\S+)",
        PROFILE.read_text(encoding="utf-8", errors="ignore"),
    )
    if not match:
        raise SystemExit("API key not found in DSH profile")
    return match.group(1)


def load_pages(source_keys: list[str]) -> list[dict]:
    with psycopg.connect(DSN) as con:
        rows = con.execute(
            """
            SELECT s.source_key, c.page_start,
                   string_agg(c.text, E'\\n\\n' ORDER BY c.ordinal) AS page_text
            FROM chunk c
            JOIN source_file f ON f.id = c.file_id
            JOIN source s ON s.id = f.source_id
            WHERE s.source_key = ANY(%s)
            GROUP BY s.source_key, c.page_start
            ORDER BY s.source_key, c.page_start
            """,
            (source_keys,),
        ).fetchall()
    return [{"key": row[0], "page": row[1], "text": row[2]} for row in rows]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True)
    parser.add_argument("--chars", type=int, default=90000)
    parser.add_argument("--sources", nargs="+", required=True)
    parser.add_argument("--model", default="gemma-4-26B-A4B-it-qat-UD-Q4_K_XL")
    args = parser.parse_args()

    pages = load_pages(args.sources)
    selected: list[dict] = []
    used_chars = 0
    for page in pages:
        block = f"[{page['key']} стр. {page['page']}]\n{page['text']}\n\n"
        if used_chars + len(block) > args.chars:
            break
        selected.append(page)
        used_chars += len(block)
    if not selected:
        raise SystemExit("No pages selected")
    body_text = "".join(
        f"[{p['key']} стр. {p['page']}]\n{p['text']}\n\n" for p in selected
    )
    prompt = PROMPT.format(text=body_text)
    key = load_key()
    started = time.time()
    response = httpx.post(
        API,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={
            "model": args.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 700,
            "temperature": 0,
            "chat_template_kwargs": {"enable_thinking": False},
        },
        timeout=600.0,
    )
    elapsed = time.time() - started
    if response.status_code != 200:
        raise SystemExit(f"HTTP {response.status_code}: {response.text[:1000]}")
    data = response.json()
    choice = data["choices"][0]
    content = (choice.get("message") or {}).get("content") or ""
    included = {(p["key"], p["page"]) for p in selected}
    citations = []
    for key_part, page_part in re.findall(
        r"\(?\s*([A-Za-z0-9_\-]+)\s+стр\.\s*(\d+)\s*\)?", content
    ):
        citations.append(
            {"key": key_part, "page": int(page_part), "valid": (key_part, int(page_part)) in included}
        )
    result = {
        "label": args.label,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "model": args.model,
        "requested_chars": args.chars,
        "actual_chars": len(body_text),
        "pages_included": len(selected),
        "sources": args.sources,
        "elapsed_seconds": round(elapsed, 2),
        "usage": data.get("usage"),
        "finish_reason": choice.get("finish_reason"),
        "citations": citations,
        "citations_invalid": [c for c in citations if not c["valid"]],
        "answer": content,
    }
    out = ROOT / "benchmarks" / "stage0" / f"{args.label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"{args.label}: chars={len(body_text)}, pages={len(selected)}, "
        f"elapsed={elapsed:.1f}s, usage={data.get('usage')}, "
        f"citations={len(citations)}, invalid={len(result['citations_invalid'])}"
    )
    print(content[:2000])
    print("saved:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
