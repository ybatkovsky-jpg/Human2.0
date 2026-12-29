#!/usr/bin/env python3
"""Retrieval evaluation v2.1: FTS-OR, 60 queries, Gemma and Qwen3 rerankers.

Compared with v2:
  * the dataset is expanded to 60 queries (20 paraphrase, 20 multi-document,
    20 unanswerable; 30 dev / 30 test) in retrieval_queries_v2_1.json;
  * FTS is evaluated both in the legacy AND mode and with OR semantics;
  * hybrid RRF is computed from FTS-OR + both dense rankings;
  * two rerankers are compared on the top-N hybrid_rrf_or candidates:
    - local Gemma LLM reranker (prompt version from eval_retrieval_v2);
    - Qwen3-Reranker-0.6B (CrossEncoder, raw logit difference).

The dataset is an AI-drafted pilot and needs human verification of gold labels.
No chunk text is written to the report.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import httpx
import psycopg

ROOT = Path(__file__).resolve().parents[1]
DSN = os.environ.get("H2_DSN", "postgresql://postgres@127.0.0.1:55432/human2")
QUERIES_PATH = ROOT / "benchmarks" / "stage0" / "retrieval_queries_v2_1.json"
OUT_PATH = ROOT / "benchmarks" / "stage0" / "retrieval_v2_1_comparison.json"
QWEN3_MODEL_DIR = ROOT / "data" / "models" / "Qwen3-Reranker-0.6B"
QWEN3_PYTHON = ROOT / ".venv-gemma" / "Scripts" / "python.exe"
DATASET_NOTE = (
    "AI-drafted pilot set expanded to 60 queries: 20 paraphrases, 20 "
    "multi-document, 20 unanswerable; 30 dev / 30 test. Gold labels are "
    "source/page pairs drafted with LLM assistance and require human "
    "verification; n is still small for definitive conclusions."
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_retrieval as ev1  # noqa: E402
import eval_retrieval_v2 as ev2  # noqa: E402
import extract_claims as ec  # noqa: E402

METHOD_FTS = "fts"
METHOD_FTS_OR = "fts_or"
METHOD_HYBRID = "hybrid_rrf"
METHOD_HYBRID_OR = "hybrid_rrf_or"
METHOD_GEMMA_RERANK = "hybrid_rrf_or_gemma_reranker"
METHOD_QWEN3_RERANK = "hybrid_rrf_or_qwen3_reranker"
METHOD_QWEN3_GGUF_RERANK = "hybrid_rrf_or_qwen3_8b_q4_reranker"
BASE_METHODS = [
    METHOD_FTS,
    METHOD_FTS_OR,
    ev2.METHOD_QWEN,
    ev2.METHOD_GEMMA,
    METHOD_HYBRID,
    METHOD_HYBRID_OR,
]


def _score_candidates(candidates: Sequence[dict[str, Any]], scores: Sequence[float]) -> list[dict[str, Any]]:
    scored: list[dict[str, Any]] = []
    for index, (candidate, score) in enumerate(zip(candidates, scores), start=1):
        item = dict(candidate)
        item["rerank_score"] = float(score)
        item["rerank_input_rank"] = index
        scored.append(item)
    scored.sort(key=lambda item: (-item["rerank_score"], item["rerank_input_rank"]))
    for rank, item in enumerate(scored, start=1):
        item["score"] = item["rerank_score"]
        item["rerank_rank"] = rank
    return scored


def run_qwen3_reranker(
    queries: Sequence[dict[str, Any]],
    pools: dict[str, list[dict[str, Any]]],
    chunks_text: dict[str, str],
    model_dir: Path,
    python_exe: Path,
    top_n: int,
    batch: int,
    max_length: int,
    dtype: str = "auto",
) -> tuple[dict[str, list[float]], float]:
    if not model_dir.exists():
        raise SystemExit(f"Qwen3-Reranker model not found: {model_dir}")
    if not python_exe.exists():
        raise SystemExit(f"Qwen3-Reranker python not found: {python_exe}")
    data_root = ROOT / "data"
    data_root.mkdir(exist_ok=True)
    temp_dir = Path(tempfile.mkdtemp(prefix="h2-qwen3-", dir=str(data_root)))
    try:
        payload = []
        for query in queries:
            candidates = pools[query["id"]][:top_n]
            payload.append(
                {
                    "id": query["id"],
                    "query": query["query"],
                    "candidates": [
                        {
                            "chunk_id": candidate["chunk_id"],
                            "text": chunks_text.get(candidate["chunk_id"], ""),
                        }
                        for candidate in candidates
                    ],
                }
            )
        input_path = temp_dir / "input.json"
        output_path = temp_dir / "output.json"
        input_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        started = time.monotonic()
        print(f"Qwen3-Reranker: scoring {sum(len(x['candidates']) for x in payload)} pairs ...", flush=True)
        result = subprocess.run(
            [
                str(python_exe),
                str(ROOT / "scripts" / "_rerank_qwen.py"),
                "--input",
                str(input_path),
                "--output",
                str(output_path),
                "--model-dir",
                str(model_dir),
                "--device",
                "cuda",
                "--batch",
                str(batch),
                "--max-length",
                str(max_length),
                "--dtype",
                dtype,
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=3600,
        )
        print((result.stdout or "")[-1200:])
        if result.returncode != 0:
            print((result.stderr or "")[-3000:])
            raise RuntimeError(f"Qwen3-Reranker failed ({result.returncode})")
        data = json.loads(output_path.read_text(encoding="utf-8"))
        scores = data.get("scores", {})
        if not isinstance(scores, dict):
            raise RuntimeError("bad Qwen3-Reranker output")
        for item in payload:
            if len(scores.get(item["id"], [])) != len(item["candidates"]):
                raise RuntimeError(f"missing scores for query {item['id']}")
        return scores, round(time.monotonic() - started, 1)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def run_qwen3_gguf_reranker(
    queries: Sequence[dict[str, Any]],
    pools: dict[str, list[dict[str, Any]]],
    chunks_text: dict[str, str],
    top_n: int,
    base_url: str,
    timeout: float = 180.0,
) -> tuple[dict[str, list[float]], float]:
    """Score candidates with a llama-server GGUF reranker via /v1/rerank."""
    url = base_url.rstrip("/") + "/v1/rerank"
    scores_by_id: dict[str, list[float]] = {}
    started = time.monotonic()
    client = httpx.Client(timeout=timeout, trust_env=False)
    try:
        for query in queries:
            candidates = pools[query["id"]][:top_n]
            documents = [chunks_text.get(candidate["chunk_id"], "") for candidate in candidates]
            response = client.post(
                url,
                json={"query": query["query"], "documents": documents},
            )
            if response.status_code != 200:
                raise RuntimeError(
                    f"llama-server rerank failed for {query['id']}: "
                    f"{response.status_code} {response.text[:300]}"
                )
            payload = response.json()
            results = payload.get("results") if isinstance(payload, dict) else None
            if not isinstance(results, list):
                raise RuntimeError(f"bad /v1/rerank response for {query['id']}")
            by_index: dict[int, float] = {}
            for item in results:
                if not isinstance(item, dict):
                    continue
                index = item.get("index")
                score = item.get("relevance_score")
                if isinstance(index, int) and score is not None:
                    by_index[index] = float(score)
            if len(by_index) != len(candidates):
                raise RuntimeError(
                    f"missing rerank scores for {query['id']}: "
                    f"{len(by_index)} != {len(candidates)}"
                )
            scores_by_id[query["id"]] = [by_index[i] for i in range(len(candidates))]
    finally:
        client.close()
    return scores_by_id, round(time.monotonic() - started, 1)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--queries", default=str(QUERIES_PATH))
    parser.add_argument("--out", default=str(OUT_PATH))
    parser.add_argument("--query-cache", default=None)
    parser.add_argument(
        "--dataset-note",
        default=None,
        help="override dataset_note in the report (default: built-in v2.1 note)",
    )
    parser.add_argument("--cache-only", action="store_true")
    parser.add_argument("--embed-device", choices=["cuda", "cpu"], default="cuda")
    parser.add_argument("--rerank-top", type=int, default=15)
    parser.add_argument(
        "--reranker",
        action="append",
        choices=["gemma", "qwen3", "qwen3gguf"],
        default=None,
        help="reranker to evaluate; repeatable; default: qwen3 and gemma",
    )
    parser.add_argument("--qwen3gguf-url", default="http://127.0.0.1:8089")
    parser.add_argument("--qwen3gguf-timeout", type=float, default=180.0)
    parser.add_argument("--no-rerank", action="store_true")
    parser.add_argument("--qwen3-model-dir", default=str(QWEN3_MODEL_DIR))
    parser.add_argument("--qwen3-python", default=str(QWEN3_PYTHON))
    parser.add_argument("--qwen3-batch", type=int, default=8)
    parser.add_argument("--qwen3-max-length", type=int, default=2048)
    parser.add_argument(
        "--qwen3-dtype",
        choices=["auto", "bf16", "fp16", "fp32"],
        default="auto",
        help="dtype for Qwen3-Reranker (8B needs bf16/fp16 on 24 GB VRAM)",
    )
    args = parser.parse_args(argv)
    if args.rerank_top < 1:
        parser.error("--rerank-top must be >= 1")
    if args.no_rerank:
        args.reranker = []
    elif not args.reranker:
        args.reranker = ["qwen3", "gemma"]
    args.query_cache_path = Path(args.query_cache).resolve() if args.query_cache else None
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    queries = ev2.load_queries(Path(args.queries))
    queries_path = Path(args.queries).resolve()
    try:
        queries_label = queries_path.relative_to(ROOT).as_posix()
    except ValueError:
        queries_label = queries_path.name
    if args.cache_only:
        ev2.encode_or_load_vectors(queries, args.query_cache_path, device=args.embed_device)
        return 0

    with psycopg.connect(DSN) as con:
        ev2.validate_gold_pages(con, queries)
        embeddings = {
            model["model_id"]: ev1.load_embeddings(model["model_id"]) for model in ev1.MODELS
        }
        chunks_text = {
            str(row[0]): row[1]
            for row in con.execute("SELECT id::text, text FROM chunk")
        }
        query_vectors = ev2.encode_or_load_vectors(
            queries, args.query_cache_path, device=args.embed_device
        )
        base_rankings: dict[str, dict[str, list[dict[str, Any]]]] = {}
        started = time.monotonic()
        for index, query in enumerate(queries):
            rankings: dict[str, list[dict[str, Any]]] = {
                METHOD_FTS: ev1.fts_search(con, query["query"], limit=50, mode="and"),
                METHOD_FTS_OR: ev1.fts_search(con, query["query"], limit=50, mode="or"),
            }
            for method_name, model_id in (
                (ev2.METHOD_QWEN, "unsloth/Qwen3-Embedding-4B"),
                (ev2.METHOD_GEMMA, "google/embeddinggemma-2"),
            ):
                meta, matrix = embeddings[model_id]
                rankings[method_name] = ev1.dense_rank(meta, matrix, query_vectors[model_id][index])
            rankings[METHOD_HYBRID] = ev1.rrf_fuse(
                [
                    rankings[METHOD_FTS],
                    rankings[ev2.METHOD_QWEN],
                    rankings[ev2.METHOD_GEMMA],
                ]
            )
            rankings[METHOD_HYBRID_OR] = ev1.rrf_fuse(
                [
                    rankings[METHOD_FTS_OR],
                    rankings[ev2.METHOD_QWEN],
                    rankings[ev2.METHOD_GEMMA],
                ]
            )
            base_rankings[query["id"]] = rankings
            if (index + 1) % 10 == 0:
                print(f"base rankings: {index + 1}/{len(queries)}", flush=True)

    rankings_by_method: dict[str, dict[str, list[dict[str, Any]]]] = {
        method: {qid: base_rankings[qid][method] for qid in base_rankings}
        for method in BASE_METHODS
    }
    reranker_meta: dict[str, Any] = {"enabled": list(args.reranker), "top_n": args.rerank_top}

    if "qwen3" in args.reranker:
        pools = {query["id"]: base_rankings[query["id"]][METHOD_HYBRID_OR] for query in queries}
        qwen_scores, qwen_elapsed = run_qwen3_reranker(
            queries,
            pools,
            chunks_text,
            Path(args.qwen3_model_dir),
            Path(args.qwen3_python),
            args.rerank_top,
            args.qwen3_batch,
            args.qwen3_max_length,
            args.qwen3_dtype,
        )
        rankings_by_method[METHOD_QWEN3_RERANK] = {}
        for query in queries:
            qid = query["id"]
            candidates = base_rankings[qid][METHOD_HYBRID_OR][: args.rerank_top]
            rankings_by_method[METHOD_QWEN3_RERANK][qid] = _score_candidates(
                candidates, qwen_scores[qid]
            )
        reranker_meta["qwen3"] = {
            "model_dir": str(Path(args.qwen3_model_dir)),
            "elapsed_s": qwen_elapsed,
            "scoring": "raw logit difference (yes - no)",
            "top_n": args.rerank_top,
            "dtype": args.qwen3_dtype,
        }

    if "gemma" in args.reranker:
        key = ec.load_key()
        client = httpx.Client(timeout=600.0, trust_env=False)
        rankings_by_method[METHOD_GEMMA_RERANK] = {}
        gemma_meta = []
        try:
            for index, query in enumerate(queries):
                qid = query["id"]
                candidates = [dict(item) for item in base_rankings[qid][METHOD_HYBRID_OR][: args.rerank_top]]
                ordered, meta = ev2.rerank_with_llm(
                    client,
                    key,
                    query["query"],
                    candidates,
                    chunks_text,
                    args.rerank_top,
                )
                rankings_by_method[METHOD_GEMMA_RERANK][qid] = ordered
                gemma_meta.append(
                    {
                        "id": qid,
                        "error": meta.get("error"),
                        "missing_ids": meta.get("missing_ids", []),
                        "finish_reason": meta.get("finish_reason"),
                    }
                )
                if (index + 1) % 10 == 0:
                    print(f"Gemma reranker: {index + 1}/{len(queries)}", flush=True)
        finally:
            client.close()
        reranker_meta["gemma"] = {
            "model": ec.MODEL,
            "prompt_version": ev2.RERANK_PROMPT_VERSION,
            "requests": gemma_meta,
        }

    if "qwen3gguf" in args.reranker:
        pools = {query["id"]: base_rankings[query["id"]][METHOD_HYBRID_OR] for query in queries}
        gguf_scores, gguf_elapsed = run_qwen3_gguf_reranker(
            queries,
            pools,
            chunks_text,
            args.rerank_top,
            args.qwen3gguf_url,
            args.qwen3gguf_timeout,
        )
        rankings_by_method[METHOD_QWEN3_GGUF_RERANK] = {}
        for query in queries:
            qid = query["id"]
            candidates = base_rankings[qid][METHOD_HYBRID_OR][: args.rerank_top]
            rankings_by_method[METHOD_QWEN3_GGUF_RERANK][qid] = _score_candidates(
                candidates, gguf_scores[qid]
            )
        reranker_meta["qwen3gguf"] = {
            "url": args.qwen3gguf_url,
            "elapsed_s": gguf_elapsed,
            "scoring": "llama.cpp /v1/rerank relevance_score",
            "top_n": args.rerank_top,
        }

    method_rows: dict[str, list[dict[str, Any]]] = {method: [] for method in rankings_by_method}
    for query in queries:
        qid = query["id"]
        for method_name in rankings_by_method:
            ranking = rankings_by_method[method_name][qid]
            confidence = float(ranking[0]["score"]) if ranking else 0.0
            method_rows[method_name].append(
                {
                    "id": qid,
                    "query": query["query"],
                    "kind": query["kind"],
                    "split": query["split"],
                    "answerable": query["answerable"],
                    "confidence": confidence,
                    "result": ev2.rank_result(ranking, query),
                    "top5": ev2.compact_ranking(ranking),
                }
            )

    summary: dict[str, Any] = {}
    for method_name, rows in method_rows.items():
        summary[method_name] = {
            "by_split": {
                split: ev2.aggregate_metrics(rows, split) for split in ("dev", "test", "all")
            },
            "abstention": ev2.abstention_metrics(rows),
            "per_query": [
                {
                    "id": row["id"],
                    "query": row["query"],
                    "kind": row["kind"],
                    "split": row["split"],
                    "answerable": row["answerable"],
                    "confidence": round(row["confidence"], 6),
                    "result": {
                        key_name: (round(value, 4) if isinstance(value, float) else value)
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
        "dataset_note": args.dataset_note or DATASET_NOTE,
        "methods_evaluated": list(rankings_by_method),
        "rerankers": reranker_meta,
        "elapsed_s": round(time.monotonic() - started, 1),
        "methods": summary,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"saved {out}")
    for method_name in rankings_by_method:
        test = summary[method_name]["by_split"]["test"]
        p = test.get("paraphrase", {})
        m = test.get("multi_doc", {})
        abst = summary[method_name]["abstention"]["test"]
        print(
            f"TEST {method_name}: para hit@1={p.get('hit@1')} hit@5={p.get('hit@5')} "
            f"MRR={p.get('mrr@10')} | multi all@5={m.get('all@5')} recall@5={m.get('recall@5')} | "
            f"unans false_answer={abst.get('false_answer_rate_unanswerable')} "
            f"answered={abst.get('answered_rate_answerable')} AUROC={abst.get('auroc')}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
