#!/usr/bin/env python3
"""Harder retrieval evaluation: paraphrases, multi-doc, abstention, reranker.

Dataset: benchmarks/stage0/retrieval_queries_v2.json (30 AI-drafted pilot
queries with dev/test split; gold labels are source/page pairs and need human
verification before being treated as a benchmark).

Methods compared:
  * PostgreSQL FTS;
  * Qwen3-Embedding-4B dense cosine;
  * EmbeddingGemma 2 dense cosine;
  * hybrid RRF (FTS + both dense rankings, k=60);
  * optional LLM reranker: local Gemma re-scores the top-N hybrid candidates.

Metrics:
  * paraphrase (single gold page): hit@1, hit@5, MRR@10;
  * multi_doc (two+ gold pages): recall@5, all@5 (all gold pages in top-5),
    recall@10, all@10, MRR@10 by first gold page;
  * unanswerable: abstention metrics using a confidence threshold tuned only
    on the dev split (answer if confidence > threshold), plus AUROC on test.

The script never writes full chunk text into the report (only ids/pages/
scores). Query vectors can be cached with --query-cache and --cache-only so
the expensive embedding models only load when the Gemma server is stopped.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import httpx
import numpy as np
import psycopg

ROOT = Path(__file__).resolve().parents[1]
DSN = os.environ.get("H2_DSN", "postgresql://postgres@127.0.0.1:55432/human2")
QUERIES_PATH = ROOT / "benchmarks" / "stage0" / "retrieval_queries_v2.json"
OUT_PATH = ROOT / "benchmarks" / "stage0" / "retrieval_v2_comparison.json"
RERANK_PROMPT_VERSION = "retrieval_rerank_v0.1"
RERANK_TOP_DEFAULT = 15

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_retrieval as ev1  # noqa: E402
import extract_claims as ec  # noqa: E402

METHOD_QWEN = "qwen3_embedding_4b"
METHOD_GEMMA = "embeddinggemma_2"
METHOD_RERANK = "hybrid_rrf_llm_reranker"


def load_queries(path: Path) -> list[dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise SystemExit("queries file must be a non-empty JSON list")
    seen: set[str] = set()
    for item in raw:
        qid = item.get("id")
        if not isinstance(qid, str) or not qid or qid in seen:
            raise SystemExit(f"bad or duplicate query id: {qid!r}")
        seen.add(qid)
        if item.get("kind") not in {"paraphrase", "multi_doc", "unanswerable"}:
            raise SystemExit(f"{qid}: bad kind")
        if item.get("split") not in {"dev", "test"}:
            raise SystemExit(f"{qid}: bad split")
        if not isinstance(item.get("answerable"), bool):
            raise SystemExit(f"{qid}: answerable must be boolean")
        gold = item.get("gold")
        if not isinstance(gold, list):
            raise SystemExit(f"{qid}: gold must be a list")
        if item["answerable"] and not gold:
            raise SystemExit(f"{qid}: answerable query needs gold pages")
        if not item["answerable"] and gold:
            raise SystemExit(f"{qid}: unanswerable query must have empty gold")
        for g in gold:
            if not isinstance(g.get("source_key"), str) or not isinstance(g.get("page"), int):
                raise SystemExit(f"{qid}: bad gold entry {g!r}")
    return raw


def digest_queries(queries: Sequence[dict[str, Any]]) -> str:
    texts = [q["query"] for q in queries]
    return hashlib.sha256(json.dumps(texts, ensure_ascii=False).encode("utf-8")).hexdigest()


def validate_gold_pages(con: psycopg.Connection, queries: Sequence[dict[str, Any]]) -> None:
    for q in queries:
        if not q["answerable"]:
            continue
        for g in q["gold"]:
            row = con.execute(
                """
                SELECT 1 FROM chunk c
                JOIN source_file f ON f.id = c.file_id
                JOIN source s ON s.id = f.source_id
                WHERE s.source_key = %s AND c.page_start = %s LIMIT 1
                """,
                (g["source_key"], g["page"]),
            ).fetchone()
            if row is None:
                raise SystemExit(
                    f"{q['id']}: gold page not found: {g['source_key']} p.{g['page']}"
                )


def encode_or_load_vectors(
    queries: Sequence[dict[str, Any]],
    cache_path: Path | None,
    device: str = "cuda",
) -> dict[str, np.ndarray]:
    texts = [q["query"] for q in queries]
    digest = digest_queries(queries)
    if cache_path and cache_path.exists():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        if cached.get("sha256") == digest:
            vectors = cached.get("vectors", {})
            needed = {model["model_id"] for model in ev1.MODELS}
            if needed.issubset(vectors):
                print(f"query vectors loaded from cache: {cache_path}")
                return {
                    model_id: np.array(values, dtype=np.float32)
                    for model_id, values in vectors.items()
                }
        print("query vector cache is stale or incomplete; recomputing")
    vectors: dict[str, np.ndarray] = {}
    for model in ev1.MODELS:
        started = time.monotonic()
        vectors[model["model_id"]] = ev1.encode_queries(model, texts, device=device)
        print(
            f"encoded {len(texts)} queries with {model['model_id']} "
            f"in {time.monotonic() - started:.1f}s"
        )
    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(
            json.dumps(
                {
                    "sha256": digest,
                    "vectors": {key: value.tolist() for key, value in vectors.items()},
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        print(f"query vectors cached: {cache_path}")
    return vectors


def gold_key(g: dict[str, Any]) -> tuple[str, int]:
    return (g["source_key"], g["page"])


def rank_result(ranking: Sequence[dict[str, Any]], query: dict[str, Any]) -> dict[str, Any]:
    """Compute retrieval metrics for one query and one ranking."""
    gold = query["gold"]
    gold_keys = [gold_key(g) for g in gold]
    page_ranks: dict[str, int | None] = {f"{k[0]}:{k[1]}": None for k in gold_keys}
    for rank, item in enumerate(ranking, start=1):
        key = (item["source_key"], item["page"])
        if key in gold_keys:
            label = f"{key[0]}:{key[1]}"
            if page_ranks[label] is None:
                page_ranks[label] = rank
    found = [r for r in page_ranks.values() if r is not None]
    first_gold = min(found) if found else None
    result: dict[str, Any] = {
        "page_ranks": page_ranks,
        "first_gold_rank": first_gold,
        "hit@1": bool(first_gold == 1),
        "hit@5": bool(first_gold is not None and first_gold <= 5),
        "hit@10": bool(first_gold is not None and first_gold <= 10),
        "mrr@10": (1.0 / first_gold) if first_gold is not None and first_gold <= 10 else 0.0,
    }
    if query["kind"] == "multi_doc":
        n_gold = len(gold_keys)
        for cutoff in (5, 10):
            hits = sum(1 for r in found if r <= cutoff)
            result[f"recall@{cutoff}"] = hits / n_gold if n_gold else 0.0
            result[f"all@{cutoff}"] = bool(hits == n_gold)
    return result


def aggregate_metrics(rows: Sequence[dict[str, Any]], split: str) -> dict[str, Any]:
    selected = [row for row in rows if split == "all" or row["split"] == split]
    out: dict[str, Any] = {}
    for kind in ("paraphrase", "multi_doc", "unanswerable"):
        subset = [row for row in selected if row["kind"] == kind]
        if not subset:
            continue
        if kind == "paraphrase":
            metrics = {
                "n": len(subset),
                "hit@1": sum(row["result"]["hit@1"] for row in subset) / len(subset),
                "hit@5": sum(row["result"]["hit@5"] for row in subset) / len(subset),
                "mrr@10": sum(row["result"]["mrr@10"] for row in subset) / len(subset),
            }
        elif kind == "multi_doc":
            metrics = {
                "n": len(subset),
                "all@5": sum(row["result"]["all@5"] for row in subset) / len(subset),
                "recall@5": sum(row["result"]["recall@5"] for row in subset) / len(subset),
                "all@10": sum(row["result"]["all@10"] for row in subset) / len(subset),
                "recall@10": sum(row["result"]["recall@10"] for row in subset) / len(subset),
                "mrr@10": sum(row["result"]["mrr@10"] for row in subset) / len(subset),
            }
        else:
            metrics = {
                "n": len(subset),
                "mean_top_confidence": sum(row["confidence"] for row in subset) / len(subset),
            }
        out[kind] = metrics
    return out


def best_threshold(pos: Sequence[float], neg: Sequence[float]) -> float:
    """Pick threshold maximizing balanced accuracy on dev (answer if score > t)."""
    if not pos or not neg:
        return 0.0
    values = sorted(set([float(x) for x in pos] + [float(x) for x in neg]))
    candidates = [values[0] - 1e-6]
    candidates.extend((a + b) / 2.0 for a, b in zip(values, values[1:]))
    candidates.append(values[-1] + 1e-6)

    def balanced(t: float) -> float:
        tpr = sum(1 for x in pos if x > t) / len(pos)
        tnr = sum(1 for x in neg if x <= t) / len(neg)
        return 0.5 * (tpr + tnr)

    return max(candidates, key=lambda t: (balanced(t), t))


def auroc(pos: Sequence[float], neg: Sequence[float]) -> float | None:
    if not pos or not neg:
        return None
    wins = 0.0
    for p in pos:
        for n in neg:
            if p > n:
                wins += 1.0
            elif p == n:
                wins += 0.5
    return wins / (len(pos) * len(neg))


def abstention_metrics(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    dev_pos = [r["confidence"] for r in rows if r["split"] == "dev" and r["answerable"]]
    dev_neg = [r["confidence"] for r in rows if r["split"] == "dev" and not r["answerable"]]
    threshold = best_threshold(dev_pos, dev_neg)

    def eval_subset(subset: Sequence[dict[str, Any]]) -> dict[str, Any]:
        ans = [r for r in subset if r["answerable"]]
        unans = [r for r in subset if not r["answerable"]]
        answered = sum(1 for r in ans if r["confidence"] > threshold)
        false_answered = sum(1 for r in unans if r["confidence"] > threshold)
        return {
            "n_answerable": len(ans),
            "n_unanswerable": len(unans),
            "answered_rate_answerable": answered / len(ans) if ans else None,
            "abstain_rate_unanswerable": (len(unans) - false_answered) / len(unans) if unans else None,
            "false_answer_rate_unanswerable": false_answered / len(unans) if unans else None,
            "balanced_accuracy": (
                0.5
                * (
                    (answered / len(ans) if ans else 0.0)
                    + ((len(unans) - false_answered) / len(unans) if unans else 0.0)
                )
                if ans and unans
                else None
            ),
            "auroc": auroc(
                [r["confidence"] for r in ans],
                [r["confidence"] for r in unans],
            ),
        }

    test = [r for r in rows if r["split"] == "test"]
    return {
        "threshold_from_dev": threshold,
        "dev_scores": {
            "n_answerable": len(dev_pos),
            "n_unanswerable": len(dev_neg),
        },
        "test": eval_subset(test),
        "all": eval_subset(rows),
    }


def rerank_with_llm(
    client: httpx.Client,
    key: str,
    query_text: str,
    ranking: Sequence[dict[str, Any]],
    chunks_text: dict[str, str],
    top_n: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    candidates = [dict(item) for item in ranking[:top_n]]
    meta: dict[str, Any] = {"requested": len(candidates), "error": None, "missing_ids": []}
    if not candidates:
        return [], meta
    blocks = []
    for index, item in enumerate(candidates, start=1):
        text = chunks_text.get(item["chunk_id"], "")
        blocks.append(
            f"[R{index}] source={item['source_key']} page={item['page']} "
            f"ordinal={item['ordinal']}\n{text[:1200]}\n"
        )
    prompt = (
        "Ты — ранжировщик релевантности фрагментов для поисковой системы по корпусу книг. "
        f"Запрос пользователя: {query_text}\n"
        "Оцени каждый фрагмент по шкале 0–10: насколько он содержит информацию, нужную "
        "для ответа на запрос. Не отвечай на сам вопрос и не используй внешние знания — "
        "оценивай только релевантность текста запросу.\n"
        "Верни строго JSON-объект {\"scores\":[{\"id\":\"R1\",\"score\":0}, ...]}, "
        "по одной оценке для каждого id, без пояснений.\n\n"
        "Фрагменты:\n" + "\n".join(blocks)
    )
    try:
        content, usage, finish_reason = ec.call_model(client, key, prompt, max_tokens=2000)
        meta["usage"] = usage
        meta["finish_reason"] = finish_reason
        parsed = ec.extract_json(content)
        raw_scores = parsed.get("scores") if isinstance(parsed, dict) else parsed
        if not isinstance(raw_scores, list):
            raise ValueError("no scores list in reranker response")
        score_map: dict[str, float] = {}
        allowed = {f"R{index}" for index in range(1, len(candidates) + 1)}
        for entry in raw_scores:
            if not isinstance(entry, dict):
                continue
            identifier = entry.get("id")
            if identifier not in allowed:
                continue
            try:
                score = float(entry.get("score"))
            except (TypeError, ValueError):
                continue
            score_map[identifier] = max(0.0, min(10.0, score))
        for index, item in enumerate(candidates, start=1):
            identifier = f"R{index}"
            score = score_map.get(identifier)
            if score is None:
                meta["missing_ids"].append(identifier)
                score = 0.0
            item["rerank_score"] = score
            item["rerank_input_rank"] = index
    except Exception as exc:  # noqa: BLE001 - record and fall back
        meta["error"] = f"{type(exc).__name__}: {str(exc)[:500]}"
        meta["fallback"] = True
        return candidates, meta
    ordered = sorted(
        candidates,
        key=lambda item: (-item["rerank_score"], item["rerank_input_rank"]),
    )
    for rank, item in enumerate(ordered, start=1):
        item["score"] = item["rerank_score"]
        item["rerank_rank"] = rank
    return ordered, meta


def compact_ranking(ranking: Sequence[dict[str, Any]], limit: int = 5) -> list[dict[str, Any]]:
    return [
        {
            "rank": index,
            "source_key": item["source_key"],
            "page": item["page"],
            "chunk_id": item["chunk_id"],
            "score": round(float(item.get("score", 0.0)), 6),
        }
        for index, item in enumerate(ranking[:limit], start=1)
    ]


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--queries", default=str(QUERIES_PATH))
    parser.add_argument("--out", default=str(OUT_PATH))
    parser.add_argument("--query-cache", default=None, help="path to JSON cache of query vectors")
    parser.add_argument(
        "--embed-device",
        choices=["cuda", "cpu"],
        default="cuda",
        help="device for query embedding models (cpu works while Gemma occupies VRAM)",
    )
    parser.add_argument("--cache-only", action="store_true", help="only compute/write query vectors and exit")
    parser.add_argument("--no-rerank", action="store_true", help="skip LLM reranker")
    parser.add_argument("--rerank-top", type=int, default=RERANK_TOP_DEFAULT)
    parser.add_argument("--limit-queries", type=int, default=0, help="0 = all (for smoke tests)")
    args = parser.parse_args(argv)
    if args.rerank_top < 1:
        parser.error("--rerank-top must be >= 1")
    cache_path = Path(args.query_cache).resolve() if args.query_cache else None
    args.query_cache_path = cache_path
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    queries = load_queries(Path(args.queries))
    queries_path = Path(args.queries).resolve()
    try:
        queries_label = queries_path.relative_to(ROOT).as_posix()
    except ValueError:
        queries_label = queries_path.name
    if args.limit_queries > 0:
        queries = queries[: args.limit_queries]
    if args.cache_only:
        encode_or_load_vectors(queries, args.query_cache_path, device=args.embed_device)
        return 0

    with psycopg.connect(DSN) as con:
        validate_gold_pages(con, queries)
        embeddings = {
            model["model_id"]: ev1.load_embeddings(model["model_id"])
            for model in ev1.MODELS
        }
        chunks_text = {
            str(row[0]): row[1]
            for row in con.execute("SELECT id::text, text FROM chunk")
        }
        # Query vectors are computed before any DB-dependent reranker work.
        query_vectors = encode_or_load_vectors(
            queries, args.query_cache_path, device=args.embed_device
        )
        key = None if args.no_rerank else ec.load_key()
        started_all = time.monotonic()
        method_rows: dict[str, list[dict[str, Any]]] = {
            "fts": [],
            METHOD_QWEN: [],
            METHOD_GEMMA: [],
            "hybrid_rrf": [],
        }
        if not args.no_rerank:
            method_rows[METHOD_RERANK] = []
        rerank_meta: list[dict[str, Any]] = []

        client = httpx.Client(timeout=600.0)
        try:
            for index, query in enumerate(queries):
                rankings: dict[str, list[dict[str, Any]]] = {}
                rankings["fts"] = ev1.fts_search(con, query["query"])
                for method_name, model_id in (
                    (METHOD_QWEN, "unsloth/Qwen3-Embedding-4B"),
                    (METHOD_GEMMA, "google/embeddinggemma-2"),
                ):
                    meta, matrix = embeddings[model_id]
                    query_vector = query_vectors[model_id][index]
                    rankings[method_name] = ev1.dense_rank(meta, matrix, query_vector)
                rankings["hybrid_rrf"] = ev1.rrf_fuse(
                    [rankings["fts"], rankings[METHOD_QWEN], rankings[METHOD_GEMMA]]
                )
                if not args.no_rerank:
                    candidates = rankings["hybrid_rrf"][: args.rerank_top]
                    for candidate in candidates:
                        candidate["text"] = chunks_text.get(candidate["chunk_id"], "")
                    reranked, meta = rerank_with_llm(
                        client,
                        key,
                        query["query"],
                        candidates,
                        chunks_text,
                        args.rerank_top,
                    )
                    rankings[METHOD_RERANK] = reranked
                    rerank_meta.append(
                        {
                            "id": query["id"],
                            "error": meta.get("error"),
                            "missing_ids": meta.get("missing_ids", []),
                            "finish_reason": meta.get("finish_reason"),
                        }
                    )

                for method_name, ranking in rankings.items():
                    confidence = float(ranking[0]["score"]) if ranking else 0.0
                    result = rank_result(ranking, query)
                    method_rows[method_name].append(
                        {
                            "id": query["id"],
                            "query": query["query"],
                            "kind": query["kind"],
                            "split": query["split"],
                            "answerable": query["answerable"],
                            "confidence": confidence,
                            "result": result,
                            "top5": compact_ranking(ranking),
                        }
                    )
                print(
                    f"[{index + 1}/{len(queries)}] {query['id']} {query['kind']}: "
                    f"hybrid_all@5={rank_result(rankings['hybrid_rrf'], query).get('all@5')} "
                    f"fts_hit@5={rank_result(rankings['fts'], query)['hit@5']}",
                    flush=True,
                )
        finally:
            client.close()

        summary: dict[str, Any] = {}
        for method_name, rows in method_rows.items():
            summary[method_name] = {
                "by_split": {
                    split: aggregate_metrics(rows, split) for split in ("dev", "test", "all")
                },
                "abstention": abstention_metrics(rows),
                "per_query": [
                    {
                        "id": row["id"],
                        "query": row["query"],
                        "kind": row["kind"],
                        "split": row["split"],
                        "answerable": row["answerable"],
                        "confidence": round(row["confidence"], 6),
                        "result": {
                            key_name: (
                                round(value, 4) if isinstance(value, float) else value
                            )
                            for key_name, value in row["result"].items()
                            if key_name != "page_ranks"
                        },
                        "page_ranks": row["result"]["page_ranks"],
                        "top5": row["top5"],
                    }
                    for row in rows
                ],
            }

        report = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "queries_file": queries_label,
            "query_count": len(queries),
            "dataset_note": (
                "AI-drafted pilot set: 10 paraphrases, 10 multi-document, 10 unanswerable; "
                "gold labels are source/page pairs and require human verification. "
                "Half dev / half test; small n — treat metric differences as indicative."
            ),
            "methods_evaluated": list(method_rows.keys()),
            "reranker": {
                "enabled": not args.no_rerank,
                "model": ec.MODEL if not args.no_rerank else None,
                "prompt_version": RERANK_PROMPT_VERSION if not args.no_rerank else None,
                "top_n_hybrid_candidates": args.rerank_top if not args.no_rerank else None,
                "requests": rerank_meta,
            },
            "elapsed_s": round(time.monotonic() - started_all, 1),
            "methods": summary,
        }
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"saved {out}")
        for method_name in method_rows:
            test = summary[method_name]["by_split"]["test"]
            p = test.get("paraphrase", {})
            m = test.get("multi_doc", {})
            abst = summary[method_name]["abstention"]["test"]
            print(
                f"TEST {method_name}: paraphrase hit@1={p.get('hit@1')} hit@5={p.get('hit@5')} "
                f"MRR={p.get('mrr@10')} | multi all@5={m.get('all@5')} recall@5={m.get('recall@5')} | "
                f"unans false_answer={abst.get('false_answer_rate_unanswerable')} "
                f"answered_rate={abst.get('answered_rate_answerable')}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
