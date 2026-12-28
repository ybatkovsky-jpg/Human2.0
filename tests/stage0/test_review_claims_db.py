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
import review_claims as rc  # noqa: E402


@unittest.skipUnless(
    os.environ.get("H2_RUN_DB_TESTS") == "1",
    "set H2_RUN_DB_TESTS=1 with a migrated local PostgreSQL",
)
class ReviewCliDatabaseTests(unittest.TestCase):
    def setUp(self):
        import psycopg

        self.con = psycopg.connect(ec.DSN, autocommit=True)
        chunk = ec.load_chunks(self.con, ["fresco-faq-2012"], 2, 1)[0]
        quote = ec.normalize_text(chunk["text"][:80])
        located = ec.locate_quote(chunk["text"], quote)
        self.assertIsNotNone(located)
        _, char_start, char_end = located
        self.claim_id = str(uuid.uuid4())
        self.con.execute(
            """
            INSERT INTO claim (id, text, claim_type, confidence, status, created_by)
            VALUES (%s, %s, 'fact', 'U', 'candidate', 'unit-test')
            """,
            (self.claim_id, f"__review_test__ {uuid.uuid4()}"),
        )
        self.evidence_id = self.con.execute(
            """
            INSERT INTO evidence_span
                (claim_id, chunk_id, relation, quote, quote_sha256, page,
                 char_start, char_end, verified)
            VALUES (%s, %s, 'support', %s, %s, %s, %s, %s, false)
            RETURNING id::text
            """,
            (
                self.claim_id,
                chunk["chunk_id"],
                quote,
                ec.sha256_text(quote),
                chunk["page"],
                char_start,
                char_end,
            ),
        ).fetchone()[0]

    def tearDown(self):
        self.con.execute("DELETE FROM claim WHERE id = %s", (self.claim_id,))
        self.con.close()

    def test_supported_without_verified_evidence_is_refused_and_rolled_back(self):
        args = rc.parse_args(
            ["record", self.claim_id, "--reviewer", "test-human", "--verdict", "supported"]
        )
        with self.assertRaises(ValueError):
            rc.cmd_record(self.con, args)
        status = self.con.execute(
            "SELECT status FROM claim WHERE id = %s", (self.claim_id,)
        ).fetchone()[0]
        self.assertEqual(status, "candidate")
        reviews = self.con.execute(
            "SELECT count(*) FROM review WHERE claim_id = %s", (self.claim_id,)
        ).fetchone()[0]
        self.assertEqual(reviews, 0)

    def test_supported_with_verified_evidence_records_review(self):
        args = rc.parse_args(
            [
                "record",
                self.claim_id,
                "--reviewer",
                "test-human",
                "--verdict",
                "supported",
                "--notes",
                "manual unit test",
                "--verify-evidence",
                self.evidence_id,
            ]
        )
        self.assertEqual(rc.cmd_record(self.con, args), 0)
        status = self.con.execute(
            "SELECT status FROM claim WHERE id = %s", (self.claim_id,)
        ).fetchone()[0]
        self.assertEqual(status, "supported")
        verified, verifier = self.con.execute(
            "SELECT verified, verifier FROM evidence_span WHERE id = %s",
            (self.evidence_id,),
        ).fetchone()
        self.assertTrue(verified)
        self.assertEqual(verifier, "test-human")
        review = self.con.execute(
            "SELECT reviewer, verdict, notes FROM review WHERE claim_id = %s",
            (self.claim_id,),
        ).fetchone()
        self.assertEqual(review, ("test-human", "supported", "manual unit test"))

    def test_rejecting_claim_does_not_require_verified_evidence(self):
        args = rc.parse_args(
            ["record", self.claim_id, "--reviewer", "test-human", "--verdict", "unclear"]
        )
        self.assertEqual(rc.cmd_record(self.con, args), 0)
        status = self.con.execute(
            "SELECT status FROM claim WHERE id = %s", (self.claim_id,)
        ).fetchone()[0]
        self.assertEqual(status, "unclear")
        verified = self.con.execute(
            "SELECT verified FROM evidence_span WHERE id = %s", (self.evidence_id,)
        ).fetchone()[0]
        self.assertFalse(verified)

    def test_show_json_contains_checked_slice(self):
        args = rc.parse_args(["show", self.claim_id, "--json"])
        import contextlib
        import io

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(rc.cmd_show(self.con, args), 0)
        data = json.loads(buffer.getvalue())
        self.assertEqual(data["claim"]["id"], self.claim_id)
        self.assertEqual(len(data["evidence"]), 1)
        self.assertTrue(data["evidence"][0]["slice_matches_quote"])


if __name__ == "__main__":
    unittest.main()
