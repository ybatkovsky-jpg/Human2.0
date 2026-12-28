#!/usr/bin/env python3
"""Compare Qwen3-Embedding-4B and EmbeddingGemma 2 on FAQ control questions.

Gold = the FAQ page where the question itself is printed. This is a basic
retrieval sanity test on one document, not a representative benchmark.
"""

from __future__ import annotations

import json
import os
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
    candidates = sorted((HUB / cache_name / "snapshots").iterdir())
    for candidate in candidates:
        if (candidate / "config.json").exists():
            return candidate
    raise SystemExit(f"No snapshot with config.json for {cache_name}")


def encode_queries(model: dict, queries: list[str]) -> np.ndarray:
    directory = model_dir(model["cache"])
    with tempfile.TemporaryDirectory(prefix="h2-eval-") as temp:
        temp_dir = Path(temp)
        input_path = temp_dir / "queries.json"
        output_path = temp_dir / "vectors.npy"
        input_path.write_text(json.dumps(queries, ensure_ascii=False), encoding="utf-8")
        command = [
            str(model["python"]),
            str(ROOT / "scripts" / "_embed_studio.py"),
            "--input",
            str(input_path),
            "--output",
            str(output_path),
            "--model-dir",
            str(directory),
            "--device",
            "cuda",
            "--batch",
            "8",
            "--prompt-name",
            "query",
        ]
        result = subprocess.run(
            command,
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
            SELECT e.embedding::text, s.source_key, c.page_start, c.text, c.ordinal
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
        {"source_key": row[1], "page": row[2], "text": row[3], "ordinal": row[4]}
        for row in rows
    ]
    matrix = np.array(
        [np.fromstring(row[0].strip("[]"), sep=",", dtype=np.float32) for row in rows],
        dtype=np.float32,
    )
    return meta, matrix


def main() -> int:
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    queries = [item["query"] for item in questions]
    report = {"questions": len(questions), "models": {}}
    for model in MODELS:
        q = encode_queries(model, queries)
        meta, matrix = load_embeddings(model["model_id"])
        if matrix.shape[0] != len(meta):
            raise SystemExit("embedding/meta count mismatch")
        scores = matrix @ q.T  # normalized embeddings -> cosine similarity
        results = []
        hits1 = hits5 = 0
        mrr = 0.0
        for index, item in enumerate(questions):
            order = np.argsort(-scores[:, index])[:10]
            ranked = [
                {
                    "rank": r,
                    "source_key": meta[j]["source_key"],
                    "page": meta[j]["page"],
                    "score": round(float(scores[j, index]), 4),
                }
                for r, j in enumerate(order, start=1)
            ]
            gold_rank = None
            for row in ranked:
                if (
                    row["source_key"] == item["source_key"]
                    and row["page"] == item["page"]
                ):
                    gold_rank = row["rank"]
                    break
            hits1 += gold_rank == 1
            hits5 += gold_rank is not None and gold_rank <= 5
            mrr += 1.0 / gold_rank if gold_rank else 0.0
            results.append(
                {
                    "query": item["query"],
                    "gold": {"source_key": item["source_key"], "page": item["page"]},
                    "gold_rank": gold_rank,
                    "top5": ranked[:5],
                }
            )
            print(
                f"{model['model_id']}: gold_rank={gold_rank} | "
                f"{item['query'][:55]}"
            )
        report["models"][model["model_id"]] = {
            "hit@1": hits1 / len(questions),
            "hit@5": hits5 / len(questions),
            "mrr@10": mrr / len(questions),
            "results": results,
        }
        print(
            f"SUMMARY {model['model_id']}: hit@1={hits1}/{len(questions)} "
            f"hit@5={hits5}/{len(questions)} MRR={mrr/len(questions):.3f}"
        )
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("saved", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
