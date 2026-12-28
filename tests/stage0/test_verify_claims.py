from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_claims as vc  # noqa: E402


def make_item(**overrides):
    chunk_text = "Земля все еще богата ресурсами. Это утверждение из текста."
    quote = "Земля все еще богата ресурсами."
    start = chunk_text.index(quote)
    item = {
        "claim_id": "c1",
        "claim_text": "Земля богата ресурсами.",
        "claim_type": "fact",
        "claim_status": "candidate",
        "claim_confidence": "U",
        "evidence_id": "e1",
        "quote": quote,
        "evidence_page": 2,
        "char_start": start,
        "char_end": start + len(quote),
        "evidence_verified": False,
        "chunk_id": "ch1",
        "chunk_text": chunk_text,
        "chunk_page": 2,
        "ordinal": 0,
        "source_key": "src",
        "quote_sha256": vc.ec.sha256_text(quote),
        "claim_text_sha256": vc.ec.claim_text_sha256("Земля богата ресурсами."),
    }
    item.update(overrides)
    return item


class DeterministicTests(unittest.TestCase):
    def test_clean_item_is_ok(self):
        result = vc.deterministic_check(make_item())
        self.assertEqual(result["verdict"], "ok")
        self.assertNotIn("possible_overgeneralization", result["flags"])
        self.assertTrue(result["details"]["checks"]["quote_slice_matches"])

    def test_added_universal_word_is_flagged_but_not_failure(self):
        item = make_item()
        item["claim_text"] = "Каждый человек богат ресурсами."
        item["claim_text_sha256"] = vc.ec.claim_text_sha256(item["claim_text"])
        result = vc.deterministic_check(item)
        self.assertEqual(result["verdict"], "ok")
        self.assertIn("possible_overgeneralization", result["flags"])
        self.assertIn("каждый", result["details"]["added_universal_words"])

    def test_number_not_in_quote_is_flagged(self):
        item = make_item()
        item["claim_text"] = "Земля богата ресурсами на 75 процентов."
        item["claim_text_sha256"] = vc.ec.claim_text_sha256(item["claim_text"])
        result = vc.deterministic_check(item)
        self.assertIn("number_not_in_quote", result["flags"])
        self.assertEqual(result["details"]["numbers_not_in_quote"], ["75"])

    def test_broken_quote_slice_fails(self):
        item = make_item(quote="Этой цитаты нет в тексте.")
        item["quote_sha256"] = vc.ec.sha256_text(item["quote"])
        result = vc.deterministic_check(item)
        self.assertEqual(result["verdict"], "failed")
        self.assertIn("quote_slice_matches", result["flags"])


class FinalStatusTests(unittest.TestCase):
    def test_status_combinations(self):
        det = {"verdict": "ok", "flags": []}
        ent = {"verdict": "entails", "flags": []}
        adv = {"verdict": "not_refuted", "flags": []}
        self.assertEqual(vc.final_auto_status(det, ent, adv), "auto_supported")
        flagged_det = {"verdict": "ok", "flags": ["possible_overgeneralization"]}
        self.assertEqual(
            vc.final_auto_status(flagged_det, ent, adv),
            "auto_supported_flagged",
        )
        self.assertEqual(
            vc.final_auto_status(det, {**ent, "verdict": "unclear"}, adv),
            "auto_unclear",
        )
        self.assertEqual(
            vc.final_auto_status(det, ent, {**adv, "verdict": "refuted"}),
            "auto_contradicted",
        )
        self.assertEqual(
            vc.final_auto_status(det, {**ent, "verdict": "contradicts"}, adv),
            "auto_contradicted",
        )
        self.assertEqual(
            vc.final_auto_status(det, ent, {**adv, "verdict": "insufficient"}),
            "auto_unclear",
        )
        self.assertEqual(
            vc.final_auto_status({"verdict": "failed", "flags": []}, ent, adv),
            "auto_tech_failed",
        )
        self.assertEqual(vc.final_auto_status(det, None, adv), "incomplete")
        self.assertEqual(
            vc.final_auto_status(det, {"verdict": "error", "flags": []}, adv),
            "auto_error",
        )


class ParsingTests(unittest.TestCase):
    def test_parse_verdicts_and_missing(self):
        items = [{"evidence_id": "e1"}, {"evidence_id": "e2"}]
        content = json.dumps(
            {
                "verdicts": [
                    {
                        "id": "C1",
                        "verdict": "entails",
                        "confidence": "high",
                        "flags": ["weird_flag"],
                        "reason": "ok",
                    }
                ]
            },
            ensure_ascii=False,
        )
        parsed, missing = vc.parse_stage_verdicts(content, items, vc.ENTAIL_VERDICTS)
        self.assertEqual(parsed["C1"]["verdict"], "entails")
        self.assertEqual(parsed["C1"]["flags"], ["other"])
        self.assertEqual(missing, ["C2"])

    def test_parse_rejects_bad_verdict_and_non_list(self):
        items = [{"evidence_id": "e1"}]
        content = json.dumps(
            {"verdicts": [{"id": "C1", "verdict": "made_up", "reason": "x"}]}
        )
        parsed, missing = vc.parse_stage_verdicts(content, items, vc.ENTAIL_VERDICTS)
        self.assertEqual(parsed, {})
        self.assertEqual(missing, ["C1"])
        with self.assertRaises(ValueError):
            vc.parse_stage_verdicts('{"verdicts": "nope"}', items, vc.ENTAIL_VERDICTS)

    def test_summarize_counts(self):
        rows = [
            {
                "deterministic": {"verdict": "ok", "flags": []},
                "entailment": {"verdict": "entails", "flags": ["scope_shift"]},
                "adversarial": {"verdict": "not_refuted", "flags": []},
                "final_auto": "auto_supported_flagged",
            },
            {
                "deterministic": {"verdict": "ok", "flags": []},
                "entailment": {"verdict": "unclear", "flags": []},
                "adversarial": {"verdict": "insufficient", "flags": []},
                "final_auto": "auto_unclear",
            },
        ]
        summary = vc.summarize(rows)
        self.assertEqual(summary["n"], 2)
        self.assertEqual(summary["by_stage"]["entailment"], {"entails": 1, "unclear": 1})
        self.assertEqual(
            summary["final_auto"],
            {"auto_supported_flagged": 1, "auto_unclear": 1},
        )
        self.assertEqual(summary["flags"], {"entailment:scope_shift": 1})


if __name__ == "__main__":
    unittest.main()
