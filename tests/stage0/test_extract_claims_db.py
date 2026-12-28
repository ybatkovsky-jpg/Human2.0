from __future__ import annotations

import json
import os
import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import extract_claims as ec  # noqa: E402


@unittest.skipUnless(
    os.environ.get("H2_RUN_DB_TESTS") == "1",
    "set H2_RUN_DB_TESTS=1 with a migrated local PostgreSQL",
)
class DatabaseDedupeTests(unittest.TestCase):
    def setUp(self):
        import psycopg

        self.con = psycopg.connect(ec.DSN, autocommit=True)
        chunks = ec.load_chunks(self.con, ["fresco-faq-2012"], 2, 2)
        if len(chunks) < 2:
            self.skipTest("need at least two chunks from fresco-faq-2012")
        self.chunks = chunks
        self.claim_text = f"__dedupe_test__ {uuid.uuid4()}"
        self.hashes: list[str] = []

    def tearDown(self):
        for text_hash in self.hashes:
            self.con.execute("DELETE FROM claim WHERE text_sha256 = %s", (text_hash,))
        self.con.close()

    def _candidates(self, chunk: dict, quote_prefix: str) -> list[dict]:
        quote = ec.normalize_text(chunk["text"][:120])
        content = json.dumps(
            {
                "claims": [
                    {
                        "ref": 1,
                        "claim": self.claim_text,
                        "quote": quote,
                        "claim_type": "fact",
                        "confidence": "A",
                    }
                ]
            },
            ensure_ascii=False,
        )
        accepted, rejected = ec.validate_output(content, [chunk], batch_index=1)
        self.assertEqual(rejected, [])
        self.assertEqual(len(accepted), 1)
        self.hashes.append(accepted[0]["claim_text_sha256"])
        return accepted

    def test_repeated_insert_reuses_claim_and_skips_evidence(self):
        candidates = self._candidates(self.chunks[0], "first")
        with self.con.transaction():
            outcomes1, counts1 = ec.insert_candidates(self.con, candidates)
        with self.con.transaction():
            outcomes2, counts2 = ec.insert_candidates(self.con, candidates)
        self.assertEqual(
            counts1,
            {
                "inserted_claims": 1,
                "reused_claims": 0,
                "inserted_evidence": 1,
                "duplicate_evidence": 0,
            },
        )
        self.assertEqual(
            counts2,
            {
                "inserted_claims": 0,
                "reused_claims": 1,
                "inserted_evidence": 0,
                "duplicate_evidence": 1,
            },
        )
        self.assertEqual(outcomes1[0]["claim_id"], outcomes2[0]["claim_id"])
        self.assertEqual(outcomes1[0]["claim_status"], "inserted")
        self.assertEqual(outcomes1[0]["evidence_status"], "inserted")
        self.assertEqual(outcomes2[0]["claim_status"], "reused")
        self.assertEqual(outcomes2[0]["evidence_status"], "duplicate")
        total = self.con.execute(
            "SELECT count(*) FROM evidence_span WHERE claim_id = %s",
            (outcomes1[0]["claim_id"],),
        ).fetchone()[0]
        self.assertEqual(total, 1)

    def test_same_claim_from_another_chunk_adds_evidence_not_claim(self):
        candidates_a = self._candidates(self.chunks[0], "first")
        candidates_b = self._candidates(self.chunks[1], "second")
        with self.con.transaction():
            outcomes_a, counts_a = ec.insert_candidates(self.con, candidates_a)
        with self.con.transaction():
            outcomes_b, counts_b = ec.insert_candidates(self.con, candidates_b)
        self.assertEqual(counts_a["inserted_claims"], 1)
        self.assertEqual(counts_b["inserted_claims"], 0)
        self.assertEqual(counts_b["reused_claims"], 1)
        self.assertEqual(outcomes_a[0]["claim_id"], outcomes_b[0]["claim_id"])
        total = self.con.execute(
            "SELECT count(*) FROM evidence_span WHERE claim_id = %s",
            (outcomes_a[0]["claim_id"],),
        ).fetchone()[0]
        self.assertEqual(total, 2)


if __name__ == "__main__":
    unittest.main()
