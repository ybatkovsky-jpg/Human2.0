#!/usr/bin/env python3
"""Hybrid search over ingested chunks (FTS + Qwen embeddings + EmbeddingGemma, RRF).

Example:
    python scripts/search_chunks.py --query "Что такое ресурсно-ориентированная экономика?" --top 5
"""

from __future__ import annotations

import argparse
import json

import psycopg

from eval_retrieval import (
    DSN,
    MODELS,
    dense_rank,
    encode_queries,
    fts_search,
    load_embeddings,
    rrf_fuse,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", required=True)
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    with psycopg.connect(DSN) as con:
        fts = fts_search(con, args.query)
        rankings = [fts]
        for model in MODELS:
            query_vector = encode_queries(model, [args.query])[0]
            meta, matrix = load_embeddings(model["model_id"])
            rankings.append(dense_rank(meta, matrix, query_vector))
        fused = rrf_fuse(rankings, limit=args.top)

        results = []
        for rank, item in enumerate(fused, start=1):
            text_row = con.execute(
                "SELECT text FROM chunk WHERE id = %s", (item["chunk_id"],)
            ).fetchone()
            snippet = " ".join((text_row[0] if text_row else "").split())[:500]
            results.append(
                {
                    "rank": rank,
                    "source_key": item["source_key"],
                    "page": item["page"],
                    "score": round(item["score"], 5),
                    "snippet": snippet,
                }
            )
    if args.json:
        print(json.dumps({"query": args.query, "results": results}, ensure_ascii=False, indent=2))
    else:
        print(f"query: {args.query}\n")
        for item in results:
            print(f"{item['rank']}. [{item['score']:.4f}] {item['source_key']} стр. {item['page']}")
            print(f"   {item['snippet'][:300]}...\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
