#!/usr/bin/env python3
"""Runs inside the Unsloth Studio Python: encode texts with the local embedding model."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="JSON list of strings")
    parser.add_argument("--output", required=True, help="output .npy path")
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--prompt-name", default=None)
    args = parser.parse_args()

    texts = json.loads(Path(args.input).read_text(encoding="utf-8"))
    print(f"loading embedding model on {args.device}: {args.model_dir}", flush=True)
    model = SentenceTransformer(args.model_dir, device=args.device, local_files_only=True)
    encode_kwargs = dict(
        batch_size=args.batch,
        normalize_embeddings=True,
        show_progress_bar=False,
        convert_to_numpy=True,
    )
    if args.prompt_name:
        encode_kwargs["prompt_name"] = args.prompt_name
    embeddings = model.encode(texts, **encode_kwargs)
    np.save(args.output, embeddings.astype("float32"))
    print(f"saved {embeddings.shape} to {args.output}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
