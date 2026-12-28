#!/usr/bin/env python3
"""Compare retrieval methods on FAQ control questions.

Methods: PostgreSQL FTS, Qwen3-Embedding-4B, EmbeddingGemma 2, and hybrid
Reciprocal Rank Fusion (RRF) of all three. Gold = the FAQ page where the
question itself is printed. This is a small sanity test on one document,
not a representative benchmark.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import psycopg

ROOT = Path(__file__).resolve().parents[1]
DSN = os.environ.get("H2_DSN", "postgresql://postgres@127.0.0.1:55432/human2")
HUB = Path.home() / ".cache" / "huggingface" / "hub"
QUESTIONS = ROOT / "benchmarks" / "stage0" / "retrieval_queries.json"
OUT = ROOT / "benchmarks" / "stage0" / "retrieval_comparison.json"

MODELS = [
    {
        "model_id": "unsloth/Qwen3-Embedding-4B",
        "cache": "models--unsloth--Qwen3-Embedding-4B",
        "python": Path.home() / ".unsloth" / "studio" / "unsloth_studio" / "Scripts" / "python.exe",
    },
    {
        "model_id": "google/embeddinggemma-2",
        "cache": "models--google--embeddinggemma-2",
        "python": ROOT / ".venv-gemma" / "Scripts" / "python.exe",
    },
]


def model_dir(cache_name: str) -> Path:
    for candidate in sorted((HUB / cache_name / "snapshots").iterdir()):
        if (candidate / "config.json").exists():
            return candidate
    raise SystemExit(f"No snapshot with config.json for {cache_name}")


def encode_queries(model: dict, queries: list[str], device: str = "cuda") -> np.ndarray:
    directory = model_dir(model["cache"])
    with tempfile.TemporaryDirectory(prefix="h2-eval-") as temp:
        temp_dir = Path(temp)
        input_path = temp_dir / "queries.json"
        output_path = temp_dir / "vectors.npy"
        input_path.write_text(json.dumps(queries, ensure_ascii=False), encoding="utf-8")
        result = subprocess.run(
            [
                str(model["python"]),
                str(ROOT / "scripts" / "_embed_studio.py"),
                "--input",
                str(input_path),
                "--output",
                str(output_path),
                "--model-dir",
                str(directory),
                "--device",
                device,
                "--batch",
                "8",
                "--prompt-name",
                "query",
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
        )
        if result.returncode != 0:
            print((result.stdout or "")[-1000:])
            print((result.stderr or "")[-2000:])
            raise SystemExit(f"Query encoding failed: {model['model_id']}")
        return np.load(output_path)


def load_embeddings(model_id: str) -> tuple[list[dict], np.ndarray]:
    with psycopg.connect(DSN) as con:
        rows = con.execute(
            """
            SELECT e.embedding::text, e.chunk_id, s.source_key, c.page_start, c.ordinal
            FROM chunk_embedding e
            JOIN chunk c ON c.id = e.chunk_id
            JOIN source_file f ON f.id = c.file_id
            JOIN source s ON s.id = f.source_id
            WHERE e.model_id = %s
            ORDER BY s.source_key, c.page_start, c.ordinal
            """,
            (model_id,),
        ).fetchall()
    meta = [
        {
            "chunk_id": str(row[1]),
            "source_key": row[2],
            "page": row[3],
            "ordinal": row[4],
        }
        for row in rows
    ]
    matrix = np.array(
        [np.fromstring(row[0].strip("[]"), sep=",", dtype=np.float32) for row in rows],
        dtype=np.float32,
    )
    return meta, matrix


def build_or_tsquery(query: str) -> str:
    """Build an OR tsquery string from words (used to avoid plainto AND recall trap)."""
    words = re.findall(r"[0-9A-Za-zА-Яа-яЁё]+", query.lower())
    words = [word for word in words if len(word) >= 2]
    if not words:
        return ""
    return " | ".join(f"'{word}'" for word in words)


def fts_search(
    con: psycopg.Connection,
    query: str,
    limit: int = 50,
    mode: str = "and",
) -> list[dict]:
    if mode == "or":
        or_query = build_or_tsquery(query)
        if not or_query:
            return []
        rows = con.execute(
            """
            SELECT c.id, s.source_key, c.page_start, c.ordinal,
                   ts_rank_cd(c.tsv, to_tsquery('russian', %s) ||
                                      to_tsquery('english', %s)) AS rank
            FROM chunk c
            JOIN source_file f ON f.id = c.file_id
            JOIN source s ON s.id = f.source_id
            WHERE c.tsv @@ (to_tsquery('russian', %s) ||
                            to_tsquery('english', %s))
            ORDER BY rank DESC
            LIMIT %s
            """,
            (or_query, or_query, or_query, or_query, limit),
        ).fetchall()
        return [
            {
                "chunk_id": str(row[0]),
                "source_key": row[1],
                "page": row[2],
                "ordinal": row[3],
                "score": float(row[4]),
            }
            for row in rows
        ]
    rows = con.execute(
        """
        SELECT c.id, s.source_key, c.page_start, c.ordinal,
               ts_rank_cd(c.tsv, plainto_tsquery('russian', %s) ||
                                  plainto_tsquery('english', %s)) AS rank
        FROM chunk c
        JOIN source_file f ON f.id = c.file_id
        JOIN source s ON s.id = f.source_id
        WHERE c.tsv @@ (plainto_tsquery('russian', %s) ||
                        plainto_tsquery('english', %s))
        ORDER BY rank DESC
        LIMIT %s
        """,
        (query, query, query, query, limit),
    ).fetchall()
    return [
        {
            "chunk_id": str(row[0]),
            "source_key": row[1],
            "page": row[2],
            "ordinal": row[3],
            "score": float(row[4]),
        }
        for row in rows
    ]


def dense_rank(meta: list[dict], matrix: np.ndarray, query_vector: np.ndarray) -> list[dict]:
    scores = matrix @ query_vector
    order = np.argsort(-scores)
    return [
        {**meta[int(index)], "score": float(scores[int(index)])}
        for index in order
    ]


def rrf_fuse(rankings: list[list[dict]], k: int = 60, limit: int = 50) -> list[dict]:
    scores: dict[str, float] = {}
    meta: dict[str, dict] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking[:50], start=1):
            chunk_id = item["chunk_id"]
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
            meta[chunk_id] = item
    ordered = sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))[:limit]
    return [{**meta[chunk_id], "score": score} for chunk_id, score in ordered]


def gold_rank(ranking: list[dict], gold: dict) -> int | None:
    for rank, item in enumerate(ranking, start=1):
        if item["source_key"] == gold["source_key"] and item["page"] == gold["page"]:
            return rank
    return None


def main() -> int:
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    queries = [item["query"] for item in questions]
    query_vectors: dict[str, np.ndarray] = {}
    embeddings: dict[str, tuple[list[dict], np.ndarray]] = {}
    for model in MODELS:
        query_vectors[model["model_id"]] = encode_queries(model, queries)
        embeddings[model["model_id"]] = load_embeddings(model["model_id"])
        matrix = embeddings[model["model_id"]][1]
        if matrix.shape[0] != len(embeddings[model["model_id"]][0]):
            raise SystemExit("embedding/meta count mismatch")

    method_results: dict[str, dict] = {
        "fts": {"hits1": 0, "hits5": 0, "mrr10": 0.0, "per_query": []},
        "qwen3-embedding-4b": {"hits1": 0, "hits5": 0, "mrr10": 0.0, "per_query": []},
        "embeddinggemma-2": {"hits1": 0, "hits5": 0, "mrr10": 0.0, "per_query": []},
        "hybrid-rrf": {"hits1": 0, "hits5": 0, "mrr10": 0.0, "per_query": []},
    }
    with psycopg.connect(DSN) as con:
        for index, item in enumerate(questions):
            gold = {"source_key": item["source_key"], "page": item["page"]}
            fts = fts_search(con, item["query"])
            qwen_meta, qwen_matrix = embeddings["unsloth/Qwen3-Embedding-4B"]
            gemma_meta, gemma_matrix = embeddings["google/embeddinggemma-2"]
            qwen = dense_rank(qwen_meta, qwen_matrix, query_vectors["unsloth/Qwen3-Embedding-4B"][index])
            gemma = dense_rank(gemma_meta, gemma_matrix, query_vectors["google/embeddinggemma-2"][index])
            hybrid = rrf_fuse([fts, qwen, gemma])
            rankings = {
                "fts": fts,
                "qwen3-embedding-4b": qwen,
                "embeddinggemma-2": gemma,
                "hybrid-rrf": hybrid,
            }
            for method, ranking in rankings.items():
                rank = gold_rank(ranking[:10], gold)
                result = method_results[method]
                result["hits1"] += rank == 1
                result["hits5"] += rank is not None and rank <= 5
                result["mrr10"] += 1.0 / rank if rank else 0.0
                result["per_query"].append(
                    {
                        "query": item["query"],
                        "gold": gold,
                        "gold_rank": rank,
                        "top5": [
                            {
                                "rank": position,
                                "source_key": row["source_key"],
                                "page": row["page"],
                                "score": round(row["score"], 4),
                            }
                            for position, row in enumerate(ranking[:5], start=1)
                        ],
                    }
                )
                print(f"{method:22} rank={rank} | {item['query'][:55]}")
    summary = {}
    for method, result in method_results.items():
        summary[method] = {
            "hit@1": result["hits1"] / len(questions),
            "hit@5": result["hits5"] / len(questions),
            "mrr@10": result["mrr10"] / len(questions),
            "per_query": result["per_query"],
        }
        print(
            f"SUMMARY {method}: hit@1={result['hits1']}/{len(questions)} "
            f"hit@5={result['hits5']}/{len(questions)} MRR={result['mrr10']/len(questions):.3f}"
        )
    report = {
        "questions": len(questions),
        "note": "Gold page = page where the FAQ question is printed; small sanity test on one document.",
        "methods": summary,
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("saved", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
