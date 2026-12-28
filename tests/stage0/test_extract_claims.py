from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import extract_claims as ec  # noqa: E402


def make_chunk(chunk_id: str, text: str, source_key: str = "src", page: int = 1, ordinal: int = 0):
    return {
        "chunk_id": chunk_id,
        "source_key": source_key,
        "page": page,
        "ordinal": ordinal,
        "text": text,
        "sha256": "0" * 64,
    }


def answer(*items: dict) -> str:
    return json.dumps({"claims": list(items)}, ensure_ascii=False)


def item(**overrides) -> dict:
    base = {
        "ref": 1,
        "claim": "Земля богата ресурсами.",
        "quote": "Земля все еще богата ресурсами.",
        "claim_type": "fact",
        "confidence": "A",
    }
    base.update(overrides)
    return base


class NormalizationTests(unittest.TestCase):
    SAMPLES = [
        "Простой текст",
        "слово-\nние и   пробелы",
        "a-\n\n  b  c\n",
        "ресурсно-\nориентированная экономика",
        "  leading\t\ttrailing  ",
        "тире — и дефис-слово\nперенос",
        "nbsp\u00a0внутри   текста",
        "",
        "   \n\t ",
    ]

    def test_map_matches_plain_normalizer(self):
        for text in self.SAMPLES:
            with self.subTest(text=text):
                normalized, positions = ec.normalize_with_map(text)
                self.assertEqual(normalized, ec.normalize_text(text))
                self.assertEqual(len(positions), len(normalized))
                for char, position in zip(normalized, positions):
                    if char == " ":
                        self.assertTrue(text[position].isspace())
                    else:
                        self.assertEqual(text[position], char)

    def test_locate_quote_round_trip_into_original_text(self):
        cases = [
            ("Земля все\nеще   богата ресурсами.", "Земля все еще богата ресурсами."),
            ("про-\n   должительное   изложение мысли", "продолжительное изложение"),
            ("тире — и дефис-слово\nперенос", "дефис-слово перенос"),
            ("текст с\u00a0nbsp   и пробелами", "текст с nbsp и пробелами"),
        ]
        for chunk_text, quote in cases:
            with self.subTest(quote=quote):
                located = ec.locate_quote(chunk_text, quote)
                self.assertIsNotNone(located)
                _, start, end = located
                self.assertGreaterEqual(start, 0)
                self.assertLessEqual(end, len(chunk_text))
                self.assertEqual(ec.normalize_text(chunk_text[start:end]), quote)

    def test_locate_quote_missing_returns_none(self):
        self.assertIsNone(ec.locate_quote("Земля богата ресурсами.", "Земля бедна ресурсами."))

    def test_claim_hash_ignores_whitespace_only(self):
        self.assertEqual(
            ec.claim_text_sha256("  Земля \n богата   ресурсами. "),
            ec.claim_text_sha256("Земля богата ресурсами."),
        )
        self.assertNotEqual(
            ec.claim_text_sha256("Земля богата ресурсами."),
            ec.claim_text_sha256("Земля богата ресурсами!"),
        )


class JsonAndPromptTests(unittest.TestCase):
    def test_extract_json_plain_fenced_and_wrapped(self):
        payload = {"claims": [{"ref": 1}]}
        raw = json.dumps(payload, ensure_ascii=False)
        for text in [raw, "```json\n" + raw + "\n```", "Вот ответ:\n" + raw + "\nГотово."]:
            with self.subTest(text=text[:20]):
                self.assertEqual(ec.extract_json(text), payload)

    def test_extract_json_rejects_garbage(self):
        with self.assertRaises(ValueError):
            ec.extract_json("no json here")

    def test_extract_json_accepts_top_level_array(self):
        payload = [{"ref": 1, "claim": "x"}]
        source = json.dumps(payload, ensure_ascii=False)
        self.assertEqual(ec.extract_json(source), payload)
        self.assertEqual(ec.extract_json("```json\n" + source + "\n```"), payload)
        self.assertEqual(ec.extract_json("Ответ:\n" + source + "\nКонец."), payload)

    def test_extract_json_repairs_raw_control_chars_in_strings(self):
        source = '{"claims":[{"ref":1,"claim":"a","quote":"Земля все\nеще\tбогата","x":"y"}]}'
        parsed = ec.extract_json(source)
        self.assertEqual(parsed["claims"][0]["quote"], "Земля все\nеще\tбогата")
        self.assertEqual(parsed["claims"][0]["x"], "y")
        # Escaped newlines must stay untouched.
        escaped = json.dumps({"quote": "a\nb"}, ensure_ascii=False)
        self.assertEqual(ec.extract_json(escaped)["quote"], "a\nb")

    def test_broken_payload_does_not_fall_back_to_inner_claim_object(self):
        broken = '{"claims":[{"ref":1,"claim":"x","quote":"y"} BAAD, {"ref=2,"claim":"z"}]}'
        with self.assertRaises(ValueError):
            ec.extract_json(broken)

    def test_extract_json_repairs_ref_equals_key_typo(self):
        source = '{"claims":[{"ref=2,"claim":"x","quote":"y"}]}'
        parsed = ec.extract_json(source)
        self.assertEqual(parsed["claims"][0]["ref"], 2)
        self.assertEqual(parsed["claims"][0]["claim"], "x")

    def test_build_prompt_numbers_chunks(self):
        chunks = [
            make_chunk("c1", "Первый фрагмент", "alpha", 3, 1),
            make_chunk("c2", "Второй фрагмент", "beta", 7, 2),
        ]
        prompt = ec.build_prompt(chunks)
        self.assertIn("[1] source=alpha page=3 ordinal=1", prompt)
        self.assertIn("[2] source=beta page=7 ordinal=2", prompt)
        self.assertIn("Первый фрагмент", prompt)
        self.assertIn("Второй фрагмент", prompt)
        self.assertIn("СТРОГО JSON", prompt)


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.chunks = [
            make_chunk("c1", "Земля все\nеще   богата ресурсами. Это факт.", page=2, ordinal=3),
            make_chunk("c2", "Второй фрагмент про\nденьги и ресурсы.", page=4, ordinal=1),
        ]

    def test_accepts_exact_quote_and_forces_unverified_confidence(self):
        content = answer(
            item(
                claim="  Земля \n богата   ресурсами. ",
                quote="Земля все еще\nбогата ресурсами.",
                claim_type="fact",
                confidence="A",
            )
        )
        accepted, rejected = ec.validate_output(content, self.chunks, batch_index=2)
        self.assertEqual(rejected, [])
        self.assertEqual(len(accepted), 1)
        candidate = accepted[0]
        self.assertEqual(candidate["batch"], 2)
        self.assertEqual(candidate["ref"], 1)
        self.assertEqual(candidate["model_ref"], 1)
        self.assertEqual(candidate["ref_match"], "model_ref")
        self.assertEqual(candidate["chunk_id"], "c1")
        self.assertEqual(candidate["source_key"], "src")
        self.assertEqual(candidate["page"], 2)
        self.assertEqual(candidate["ordinal"], 3)
        self.assertEqual(candidate["claim"], "Земля богата ресурсами.")
        self.assertEqual(candidate["quote"], "Земля все еще богата ресурсами.")
        self.assertEqual(candidate["confidence"], "U")
        self.assertEqual(candidate["model_confidence"], "A")
        self.assertEqual(candidate["claim_type"], "fact")
        self.assertEqual(candidate["quote_sha256"], ec.sha256_text(candidate["quote"]))
        self.assertEqual(candidate["claim_text_sha256"], ec.claim_text_sha256(candidate["claim"]))
        # Offsets point into the original chunk.text, not the normalized copy.
        self.assertEqual(
            ec.normalize_text(self.chunks[0]["text"][candidate["char_start"] : candidate["char_end"]]),
            candidate["quote"],
        )
        self.assertLess(candidate["char_start"], candidate["char_end"])

    def test_rejects_paraphrase_invalid_ref_and_empty_fields(self):
        content = answer(
            item(ref=1, quote="Земля бедна ресурсами."),
            item(ref=9, quote="Нет такой фразы в этом тексте."),
            item(ref=True, quote="Нет такой фразы в этом тексте."),
            item(ref="1", quote="Нет такой фразы в этом тексте."),
            item(ref=1, quote="  "),
            item(ref=1, claim=""),
            "not an object",
        )
        accepted, rejected = ec.validate_output(content, self.chunks, batch_index=1)
        self.assertEqual(accepted, [])
        self.assertEqual(len(rejected), 7)
        reasons = [entry["reason"] for entry in rejected]
        self.assertEqual(reasons.count("quote not found verbatim in referenced chunk"), 1)
        self.assertEqual(reasons.count("invalid ref"), 3)
        self.assertEqual(reasons.count("empty quote/claim"), 2)
        self.assertEqual(reasons.count("not an object"), 1)
        self.assertTrue(all(entry["batch"] == 1 for entry in rejected))

    def test_invalid_ref_with_unique_quote_is_recovered_by_quote(self):
        content = answer(item(ref=99))
        accepted, rejected = ec.validate_output(content, self.chunks, batch_index=1)
        self.assertEqual(rejected, [])
        self.assertEqual(len(accepted), 1)
        candidate = accepted[0]
        self.assertEqual(candidate["ref"], 1)
        self.assertEqual(candidate["model_ref"], 99)
        self.assertEqual(candidate["ref_match"], "quote_unique")
        self.assertEqual(candidate["chunk_id"], "c1")

    def test_wrong_ref_with_unique_quote_in_another_chunk_is_corrected(self):
        content = answer(
            item(
                ref=1,
                claim="Деньги связаны с ресурсами.",
                quote="про деньги и ресурсы",
            )
        )
        accepted, rejected = ec.validate_output(content, self.chunks, batch_index=1)
        self.assertEqual(rejected, [])
        self.assertEqual(len(accepted), 1)
        candidate = accepted[0]
        self.assertEqual(candidate["ref"], 2)
        self.assertEqual(candidate["model_ref"], 1)
        self.assertEqual(candidate["ref_match"], "quote_unique")
        self.assertEqual(candidate["chunk_id"], "c2")

    def test_ambiguous_quote_across_chunks_is_rejected(self):
        chunks = [
            make_chunk("c1", "Первый фрагмент про ресурсы.", page=1, ordinal=0),
            make_chunk("c2", "Второй: общий текст про ресурсы.", page=2, ordinal=0),
            make_chunk("c3", "Третий: общий текст про ресурсы.", page=3, ordinal=0),
        ]
        # ref=1 does not contain the quote; it occurs in both c2 and c3.
        content = answer(item(ref=1, quote="общий текст про ресурсы"))
        accepted, rejected = ec.validate_output(content, chunks, batch_index=7)
        self.assertEqual(accepted, [])
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0]["reason"], "quote ambiguous across chunks")
        self.assertEqual(rejected[0]["matching_refs"], [2, 3])

    def test_marks_unknown_type_other_and_bad_confidence_u(self):
        content = answer(item(claim_type="made_up", confidence="Z"))
        accepted, rejected = ec.validate_output(content, self.chunks)
        self.assertEqual(rejected, [])
        self.assertEqual(accepted[0]["claim_type"], "other")
        self.assertEqual(accepted[0]["confidence"], "U")
        self.assertEqual(accepted[0]["model_confidence"], "U")

    def test_multiple_candidates_use_their_own_ref(self):
        content = answer(
            item(ref=1),
            item(
                ref=2,
                claim="Деньги связаны с ресурсами.",
                quote="про деньги и ресурсы",
                claim_type="hypothesis",
            ),
        )
        accepted, rejected = ec.validate_output(content, self.chunks)
        self.assertEqual(rejected, [])
        self.assertEqual([candidate["chunk_id"] for candidate in accepted], ["c1", "c2"])
        self.assertEqual([candidate["ref"] for candidate in accepted], [1, 2])

    def test_invalid_json_is_logged_and_returns_nothing(self):
        accepted, rejected = ec.validate_output('{"claims": [', self.chunks, batch_index=5)
        self.assertEqual(accepted, [])
        self.assertEqual(len(rejected), 1)
        self.assertTrue(rejected[0]["reason"].startswith("invalid JSON:"))
        self.assertEqual(rejected[0]["batch"], 5)
        self.assertIn("raw", rejected[0])

    def test_claims_must_be_a_list(self):
        accepted, rejected = ec.validate_output('{"claims": {}}', self.chunks, batch_index=1)
        self.assertEqual(accepted, [])
        self.assertEqual(rejected[0]["reason"], "claims is not a list")

    def test_object_without_claims_key_is_rejected_not_silently_empty(self):
        accepted, rejected = ec.validate_output('{"result": []}', self.chunks, batch_index=1)
        self.assertEqual(accepted, [])
        self.assertEqual(rejected[0]["reason"], "top-level JSON object has no 'claims' key")

    def test_top_level_array_is_validated_like_claims_list(self):
        content = json.dumps(
            [
                item(ref=1),
                item(ref=2, quote="про\nденьги и ресурсы", claim="Деньги связаны с ресурсами."),
            ],
            ensure_ascii=False,
        )
        accepted, rejected = ec.validate_output(content, self.chunks, batch_index=1)
        self.assertEqual(rejected, [])
        self.assertEqual(len(accepted), 2)
        self.assertEqual([candidate["chunk_id"] for candidate in accepted], ["c1", "c2"])

    def test_array_in_prose_from_model_is_accepted(self):
        content = "Вот результат:\n" + answer(item(ref=1))[len('{"claims":') : -1] + "\nГотово."
        accepted, rejected = ec.validate_output(content, self.chunks, batch_index=1)
        self.assertEqual(rejected, [])
        self.assertEqual(len(accepted), 1)

    def test_raw_newline_inside_quote_string_is_repaired(self):
        content = (
            '{"claims":[{"ref":1,"claim":"Земля богата ресурсами.",'
            '"quote":"Земля все\nеще богата ресурсами.","claim_type":"fact","confidence":"A"}]}'
        )
        accepted, rejected = ec.validate_output(content, self.chunks, batch_index=9)
        self.assertEqual(rejected, [])
        self.assertEqual(len(accepted), 1)
        self.assertEqual(accepted[0]["quote"], "Земля все еще богата ресурсами.")


class CliTests(unittest.TestCase):
    def test_defaults_select_all_sources(self):
        args = ec.parse_args([])
        self.assertIsNone(args.source_keys)
        self.assertIsNone(args.max_pages)
        self.assertIsNone(args.limit_chunks)
        self.assertEqual(args.batch_size, 8)
        self.assertEqual(args.max_tokens, 4096)
        self.assertFalse(args.commit)

    def test_repeatable_source_keys_and_limits(self):
        args = ec.parse_args(
            [
                "--source-key",
                "a",
                "--source-key",
                "b",
                "--max-pages",
                "2",
                "--limit-chunks",
                "5",
                "--chunk-id",
                "id-1",
                "--chunk-id",
                "id-2",
                "--commit",
            ]
        )
        self.assertEqual(args.source_keys, ["a", "b"])
        self.assertEqual(args.max_pages, 2)
        self.assertEqual(args.limit_chunks, 5)
        self.assertEqual(args.chunk_ids, ["id-1", "id-2"])
        self.assertTrue(args.commit)

    def test_invalid_values_exit(self):
        for argv in [
            ["--batch-size", "0"],
            ["--limit-chunks", "0"],
            ["--max-pages", "0"],
            ["--label", "../escape"],
        ]:
            with self.subTest(argv=argv):
                with self.assertRaises(SystemExit):
                    ec.parse_args(argv)


if __name__ == "__main__":
    unittest.main()
