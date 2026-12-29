#!/usr/bin/env python3
"""Merge separate retrieval v2.1 reranker reports into one comparison report.

``eval_retrieval_v2_1.py`` can evaluate Gemma and Qwen3-Reranker in one
process, but on a 24 GB GPU the 26B Gemma server and the Qwen3 cross-encoder
are more reliably evaluated one after another.  This script combines the two
reports and refuses to merge them if their base retrieval metrics differ.

Usage:
    python scripts/merge_retrieval_v2_1_reports.py \
        --gemma benchmarks/stage0/retrieval_v2_1_gemma.json \
        --qwen3 benchmarks/stage0/retrieval_v2_1_qwen3.json \
        --out benchmarks/stage0/retrieval_v2_1_comparison.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "benchmarks" / "stage0" / "retrieval_v2_1_comparison.json"
BASE_METHODS = (
    "fts",
    "fts_or",
    "qwen3_embedding_4b",
    "embeddinggemma_2",
    "hybrid_rrf",
    "hybrid_rrf_or",
)
GEMMA_RERANK = "hybrid_rrf_or_gemma_reranker"
QWEN3_RERANK = "hybrid_rrf_or_qwen3_reranker"
QWEN3_8B_Q4_RERANK = "hybrid_rrf_or_qwen3_8b_q4_reranker"


def _base_view(methods: dict[str, Any]) -> dict[str, Any]:
    missing = [name for name in BASE_METHODS if name not in methods]
    if missing:
        raise ValueError(f"report is missing base methods: {missing}")
    return {name: methods[name] for name in BASE_METHODS}


def merge_reports(
    gemma_report: dict[str, Any],
    qwen3_report: dict[str, Any],
    *,
    gemma_key: str = GEMMA_RERANK,
    qwen3_key: str = QWEN3_RERANK,
    gguf_report: dict[str, Any] | None = None,
    gguf_key: str = QWEN3_8B_Q4_RERANK,
) -> dict[str, Any]:
    for key in ("query_count", "queries_file", "dataset_note"):
        if gemma_report.get(key) != qwen3_report.get(key):
            raise ValueError(f"reports differ on {key}")
    gemma_methods = gemma_report["methods"]
    qwen3_methods = qwen3_report["methods"]
    if _base_view(gemma_methods) != _base_view(qwen3_methods):
        raise ValueError("base retrieval metrics differ between reports")
    if gemma_key not in gemma_methods:
        raise ValueError(f"gemma report is missing {gemma_key}")
    if qwen3_key not in qwen3_methods:
        raise ValueError(f"qwen3 report is missing {qwen3_key}")
    if gguf_report is not None:
        for key in ("query_count", "queries_file"):
            if gemma_report.get(key) != gguf_report.get(key):
                raise ValueError(f"gguf report differs on {key}")
        gguf_methods = gguf_report["methods"]
        if _base_view(gemma_methods) != _base_view(gguf_methods):
            raise ValueError("base retrieval metrics differ in gguf report")
        if gguf_key not in gguf_methods:
            raise ValueError(f"gguf report is missing {gguf_key}")
    else:
        gguf_methods = {}
    rerankers = {
        "enabled": ["gemma", "qwen3"],
        "top_n": gemma_report.get("rerankers", {}).get(
            "top_n", qwen3_report.get("rerankers", {}).get("top_n")
        ),
        "gemma": gemma_report.get("rerankers", {}).get("gemma"),
        "qwen3": qwen3_report.get("rerankers", {}).get("qwen3"),
    }
    methods = {
        name: gemma_methods[name] for name in BASE_METHODS
    } | {gemma_key: gemma_methods[gemma_key], qwen3_key: qwen3_methods[qwen3_key]}
    methods_evaluated = list(BASE_METHODS) + [gemma_key, qwen3_key]
    elapsed = float(gemma_report.get("elapsed_s", 0)) + float(qwen3_report.get("elapsed_s", 0))
    merged_from = {
        "gemma": gemma_report.get("timestamp_utc"),
        "qwen3": qwen3_report.get("timestamp_utc"),
    }
    timestamps = [
        gemma_report.get("timestamp_utc", ""),
        qwen3_report.get("timestamp_utc", ""),
    ]
    if gguf_report is not None:
        rerankers["enabled"].append("qwen3gguf")
        rerankers["qwen3gguf"] = gguf_report.get("rerankers", {}).get("qwen3gguf")
        methods_evaluated.append(gguf_key)
        methods[gguf_key] = gguf_methods[gguf_key]
        elapsed += float(gguf_report.get("elapsed_s", 0))
        merged_from["qwen3gguf"] = gguf_report.get("timestamp_utc")
        timestamps.append(gguf_report.get("timestamp_utc", ""))
    return {
        "timestamp_utc": max(timestamps),
        "queries_file": gemma_report["queries_file"],
        "query_count": gemma_report["query_count"],
        "dataset_note": gemma_report["dataset_note"],
        "methods_evaluated": methods_evaluated,
        "rerankers": rerankers,
        "merged_from": merged_from,
        "elapsed_s": round(elapsed, 1),
        "methods": methods,
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gemma", required=True)
    parser.add_argument("--qwen3", required=True)
    parser.add_argument("--gguf", default=None, help="optional Qwen3-Reranker-8B Q4 GGUF report")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    gemma_report = json.loads(Path(args.gemma).read_text(encoding="utf-8"))
    qwen3_report = json.loads(Path(args.qwen3).read_text(encoding="utf-8"))
    gguf_report = (
        json.loads(Path(args.gguf).read_text(encoding="utf-8")) if args.gguf else None
    )
    report = merge_reports(gemma_report, qwen3_report, gguf_report=gguf_report)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"merged {report['query_count']} queries; methods: "
        + ", ".join(report["methods_evaluated"])
    )
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
