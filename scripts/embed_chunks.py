#!/usr/bin/env python3
"""Compute local Qwen3-Embedding-4B vectors for chunks and store them in PostgreSQL.

Uses the existing Unsloth Studio Python (torch/sentence-transformers) in a
subprocess, so the project venv does not need torch.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import psycopg

ROOT = Path(__file__).resolve().parents[1]
DSN = os.environ.get("H2_DSN", "postgresql://postgres@127.0.0.1:55432/human2")
STUDIO_PY = Path.home() / ".unsloth" / "studio" / "unsloth_studio" / "Scripts" / "python.exe"
MODEL_ID = "unsloth/Qwen3-Embedding-4B"
MODEL_DIR = (
    Path.home()
    / ".cache"
    / "huggingface"
    / "hub"
    / "models--unsloth--Qwen3-Embedding-4B"
    / "snapshots"
    / "8edd3dda8d779908e835f772b7290680593edc7d"
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dsn", default=DSN)
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--limit", type=int, default=0, help="0 = all missing")
    parser.add_argument("--model-id", default=MODEL_ID)
    parser.add_argument("--model-dir", default=str(MODEL_DIR))
    parser.add_argument("--python", default=str(STUDIO_PY), help="Python with sentence-transformers/torch")
    parser.add_argument("--prompt-name", default=None, help="ST prompt name for documents (model-specific)")
    args = parser.parse_args()

    python = Path(args.python)
    model_dir = Path(args.model_dir)
    model_id = args.model_id
    if not python.exists():
        raise SystemExit(f"Embedding Python not found: {python}")
    if not model_dir.exists():
        raise SystemExit(f"Embedding model not found: {model_dir}")
    query = """
        SELECT c.id, c.text
        FROM chunk c
        WHERE NOT EXISTS (
            SELECT 1 FROM chunk_embedding e
            WHERE e.chunk_id = c.id AND e.model_id = %s
        )
        ORDER BY c.created_at, c.file_id, c.ordinal
    """
    params: tuple = (model_id,)
    if args.limit > 0:
        query += " LIMIT %s"
        params += (args.limit,)
    with psycopg.connect(args.dsn) as con:
        rows = con.execute(query, params).fetchall()
        if not rows:
            print("No chunks without embeddings for this model.")
            return 0
        ids = [str(row[0]) for row in rows]
        texts = [row[1] for row in rows]
        print(f"chunks to embed: {len(texts)}")
        with tempfile.TemporaryDirectory(prefix="h2-embed-") as temp:
            temp_dir = Path(temp)
            input_path = temp_dir / "texts.json"
            vectors_path = temp_dir / "vectors.npy"
            input_path.write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")
            env = os.environ.copy()
            env["PYTHONIOENCODING"] = "utf-8"
            command = [
                str(python),
                str(ROOT / "scripts" / "_embed_studio.py"),
                "--input",
                str(input_path),
                "--output",
                str(vectors_path),
                "--model-dir",
                str(model_dir),
                "--device",
                args.device,
                "--batch",
                str(args.batch),
            ]
            if args.prompt_name:
                command += ["--prompt-name", args.prompt_name]
            result = subprocess.run(
                command,
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=900,
            )
            print((result.stdout or "")[-1200:])
            if result.returncode != 0:
                print((result.stderr or "")[-2000:])
                return result.returncode
            vectors = np.load(vectors_path)
        if vectors.shape[0] != len(ids):
            raise SystemExit(f"shape mismatch: {vectors.shape[0]} != {len(ids)}")
        dims = int(vectors.shape[1])
        with con.transaction():
            with con.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO chunk_embedding (chunk_id, model_id, dims, embedding)
                    VALUES (%s, %s, %s, %s::vector)
                    ON CONFLICT (chunk_id, model_id) DO UPDATE SET
                        dims = EXCLUDED.dims, embedding = EXCLUDED.embedding, created_at = now()
                    """,
                    [
                        (chunk_id, model_id, dims, "[" + ",".join(f"{float(x):.8g}" for x in vector) + "]")
                        for chunk_id, vector in zip(ids, vectors)
                    ],
                )
        print(f"stored {len(ids)} embeddings, dims={dims}, model={model_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
