#!/usr/bin/env python3
"""Ingest digital PDFs into PostgreSQL as source/file/chunk records.

The manifest is a JSON list of objects with:
  source_key, path, title, author(s), year, rights_status, rights_basis, limitations, source_url

Only text is extracted locally. Full third-party texts stay in the local
database and are never copied into the Git repository.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import re
from pathlib import Path

import psycopg
from pypdf import PdfReader

DEFAULT_DSN = "postgresql://postgres@127.0.0.1:55432/human2"
MAX_CHARS = 1400
MIN_CHARS = 400


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def split_page(text: str) -> list[tuple[int, int, str]]:
    """Split one page into paragraph-aware chunks. Returns (start, end, text)."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        return []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paragraphs:
        paragraphs = [text.strip()]
    chunks: list[tuple[int, int, str]] = []
    buf = ""
    buf_start = 0

    def flush() -> None:
        nonlocal buf, buf_start
        if buf.strip():
            start = text.find(buf, buf_start)
            if start < 0:
                start = buf_start
            chunks.append((start, start + len(buf), buf.strip()))
        buf = ""
        buf_start = 0

    for paragraph in paragraphs:
        if len(paragraph) > MAX_CHARS:
            flush()
            sentences = re.split(r"(?<=[.!?])\s+", paragraph)
            part = ""
            for sentence in sentences:
                if len(part) + len(sentence) + 1 > MAX_CHARS and part:
                    start = text.find(part, buf_start)
                    if start < 0:
                        start = buf_start
                    chunks.append((start, start + len(part), part.strip()))
                    buf_start = start + len(part)
                    part = sentence
                else:
                    part = (part + "\n" + sentence) if part else sentence
            if part.strip():
                start = text.find(part, buf_start)
                if start < 0:
                    start = buf_start
                chunks.append((start, start + len(part), part.strip()))
                buf_start = start + len(part)
            continue
        if buf and len(buf) + 2 + len(paragraph) > MAX_CHARS:
            flush()
            buf_start = text.find(paragraph, buf_start)
            if buf_start < 0:
                buf_start = 0
        if not buf:
            buf_start = text.find(paragraph, buf_start)
            if buf_start < 0:
                buf_start = 0
        buf = (buf + "\n\n" + paragraph) if buf else paragraph
    flush()
    # Drop tiny fragments that are only page headers/footers.
    return [c for c in chunks if len(c[2]) >= MIN_CHARS or len(chunks) == 1]


def extract_pages(path: Path) -> list[str]:
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        result = reader.decrypt("")
        if not result:
            raise RuntimeError(f"encrypted PDF cannot be opened with empty password: {path}")
    pages: list[str] = []
    for page in reader.pages:
        pages.append((page.extract_text() or "").strip())
    return pages


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, help="JSON list of source items")
    parser.add_argument("--dsn", default=os.environ.get("H2_DSN", DEFAULT_DSN))
    args = parser.parse_args()

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8-sig"))
    if not isinstance(manifest, list):
        raise SystemExit("Manifest must be a JSON list")

    pypdf_version = importlib.metadata.version("pypdf")
    total_files = total_chunks = 0
    with psycopg.connect(args.dsn) as con:
        for item in manifest:
            path = Path(item["path"])
            if not path.exists():
                print(f"SKIP missing: {path}")
                continue
            source_key = item["source_key"]
            authors = item.get("authors") or ([item["author"]] if item.get("author") else [])
            with con.transaction():
                row = con.execute(
                    """
                    INSERT INTO source
                        (source_key, title, authors, year, source_type, rights_status,
                         rights_basis, source_url, local_path, limitations)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (source_key) DO UPDATE SET
                        title = EXCLUDED.title, authors = EXCLUDED.authors, year = EXCLUDED.year,
                        source_type = EXCLUDED.source_type, rights_status = EXCLUDED.rights_status,
                        rights_basis = EXCLUDED.rights_basis, source_url = EXCLUDED.source_url,
                        local_path = EXCLUDED.local_path, limitations = EXCLUDED.limitations,
                        updated_at = now()
                    RETURNING id
                    """,
                    (
                        source_key,
                        item["title"],
                        authors,
                        item.get("year"),
                        item.get("source_type", "pdf"),
                        item.get("rights_status", "unknown"),
                        item.get("rights_basis", "local research use; rights not verified"),
                        item.get("source_url"),
                        str(path),
                        item.get("limitations"),
                    ),
                ).fetchone()
                source_id = row[0]
                digest = sha256_file(path)
                exists = con.execute(
                    "SELECT id FROM source_file WHERE source_id = %s AND sha256 = %s",
                    (source_id, digest),
                ).fetchone()
                if exists:
                    print(f"SKIP already ingested: {source_key} ({digest[:12]})")
                    continue
                pages = extract_pages(path)
                file_id = con.execute(
                    """
                    INSERT INTO source_file
                        (source_id, path, sha256, size_bytes, mime_type, parser,
                         parser_version, page_count, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'parsed')
                    RETURNING id
                    """,
                    (
                        source_id,
                        str(path),
                        digest,
                        path.stat().st_size,
                        "application/pdf",
                        "pypdf",
                        pypdf_version,
                        len(pages),
                    ),
                ).fetchone()[0]
                chunk_rows: list[tuple] = []
                for page_number, page_text in enumerate(pages, start=1):
                    for char_start, char_end, chunk_text in split_page(page_text):
                        chunk_rows.append(
                            (
                                file_id,
                                len(chunk_rows),
                                chunk_text,
                                sha256_text(chunk_text),
                                page_number,
                                page_number,
                                char_start,
                                char_end,
                            )
                        )
                if chunk_rows:
                    with con.cursor() as cur:
                        cur.executemany(
                            """
                            INSERT INTO chunk
                                (file_id, ordinal, text, sha256, page_start, page_end, char_start, char_end)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            """,
                            chunk_rows,
                        )
                total_files += 1
                total_chunks += len(chunk_rows)
                print(
                    f"INGESTED {source_key}: pages={len(pages)}, "
                    f"nonempty={sum(bool(p) for p in pages)}, chunks={len(chunk_rows)}"
                )
    print(f"done: files={total_files}, chunks={total_chunks}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
