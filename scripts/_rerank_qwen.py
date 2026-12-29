#!/usr/bin/env python3
"""Score (query, document) pairs with Qwen3-Reranker-0.6B inside .venv-gemma.

Input JSON: [{"id": "...", "query": "...", "candidates": [{"chunk_id": "...", "text": "..."}]}]
Output JSON: {"model_dir": "...", "scores": {"<id>": [<float>, ...]}}

Scores are raw logit differences (higher = more relevant).  This script is
invoked by eval_retrieval_v2_1.py as a subprocess so the project .venv does
not need torch/sentence-transformers.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
from sentence_transformers import CrossEncoder


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument(
        "--dtype",
        choices=["auto", "bf16", "fp16", "fp32"],
        default="auto",
        help="model dtype; 8B needs bf16/fp16 to fit 24 GB VRAM",
    )
    parser.add_argument(
        "--max-length",
        type=int,
        default=2048,
        help="pair token limit (query + chunk); 2048 is enough for our 1400-char chunks",
    )
    args = parser.parse_args()

    items = json.loads(Path(args.input).read_text(encoding="utf-8"))
    started = time.monotonic()
    print(
        f"loading CrossEncoder from {args.model_dir} on {args.device} dtype={args.dtype}",
        flush=True,
    )
    dtype_map = {
        "auto": None,
        "bf16": torch.bfloat16,
        "fp16": torch.float16,
        "fp32": torch.float32,
    }
    model_kwargs = (
        {"torch_dtype": dtype_map[args.dtype]} if args.dtype != "auto" else None
    )
    try:
        model = CrossEncoder(
            args.model_dir,
            device=args.device,
            max_length=args.max_length,
            model_kwargs=model_kwargs,
        )
    except TypeError:
        model = CrossEncoder(args.model_dir, device=args.device, model_kwargs=model_kwargs)
    scores_by_id: dict[str, list[float]] = {}
    for item in items:
        candidates = item.get("candidates") or []
        if not candidates:
            scores_by_id[item["id"]] = []
            continue
        pairs = [(item["query"], candidate["text"]) for candidate in candidates]
        scores = model.predict(
            pairs,
            batch_size=args.batch,
            show_progress_bar=False,
        )
        score_array = np.asarray(scores, dtype=np.float64).reshape(-1)
        if len(score_array) != len(candidates):
            raise RuntimeError(
                f"score count mismatch for {item['id']}: {len(score_array)} != {len(candidates)}"
            )
        scores_by_id[item["id"]] = [float(x) for x in score_array]
    Path(args.output).write_text(
        json.dumps(
            {
                "model_dir": str(args.model_dir),
                "elapsed_s": round(time.monotonic() - started, 1),
                "scores": scores_by_id,
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        f"scored {sum(len(v) for v in scores_by_id.values())} pairs for "
        f"{len(scores_by_id)} queries in {time.monotonic() - started:.1f}s",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
