from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import eval_retrieval_v2 as ev2  # noqa: E402
import eval_retrieval as ev1  # noqa: E402
import eval_retrieval_v2_1 as ev21  # noqa: E402
import merge_retrieval_v2_1_reports as merge  # noqa: E402


def item(source_key: str, page: int, score: float = 1.0) -> dict:
    return {
        "chunk_id": f"{source_key}-{page}",
        "source_key": source_key,
        "page": page,
        "ordinal": 0,
        "score": score,
    }


class RankingMetricTests(unittest.TestCase):
    def test_paraphrase_hit_and_mrr(self):
        query = {
            "kind": "paraphrase",
            "gold": [{"source_key": "faq", "page": 2}],
        }
        ranking = [item("faq", 1), item("book", 9), item("faq", 2)]
        result = ev2.rank_result(ranking, query)
        self.assertEqual(result["first_gold_rank"], 3)
        self.assertFalse(result["hit@1"])
        self.assertTrue(result["hit@5"])
        self.assertAlmostEqual(result["mrr@10"], 1 / 3)

    def test_multi_doc_all_and_recall(self):
        query = {
            "kind": "multi_doc",
            "gold": [
                {"source_key": "a", "page": 1},
                {"source_key": "b", "page": 2},
            ],
        }
        ranking = [item("a", 1), item("x", 1), item("y", 2), item("z", 3), item("w", 4), item("b", 2)]
        result = ev2.rank_result(ranking, query)
        self.assertEqual(result["first_gold_rank"], 1)
        self.assertFalse(result["all@5"])
        self.assertAlmostEqual(result["recall@5"], 0.5)
        self.assertTrue(result["all@10"])
        self.assertAlmostEqual(result["recall@10"], 1.0)
        self.assertAlmostEqual(result["mrr@10"], 1.0)

    def test_missing_gold_gives_zero_metrics(self):
        query = {"kind": "paraphrase", "gold": [{"source_key": "faq", "page": 2}]}
        result = ev2.rank_result([item("faq", 1)], query)
        self.assertIsNone(result["first_gold_rank"])
        self.assertFalse(result["hit@5"])
        self.assertEqual(result["mrr@10"], 0.0)


class AbstentionTests(unittest.TestCase):
    def test_best_threshold_separates_scores(self):
        threshold = ev2.best_threshold([0.9, 0.8], [0.1, 0.2])
        self.assertTrue(all(x > threshold for x in [0.9, 0.8]))
        self.assertTrue(all(x <= threshold for x in [0.1, 0.2]))

    def test_auroc_perfect_reversed_and_ties(self):
        self.assertEqual(ev2.auroc([0.9, 0.8], [0.1, 0.2]), 1.0)
        self.assertEqual(ev2.auroc([0.1, 0.2], [0.9, 0.8]), 0.0)
        self.assertEqual(ev2.auroc([0.5, 0.5], [0.5, 0.5]), 0.5)

    def test_abstention_metrics(self):
        def row(split, answerable, confidence):
            return {
                "split": split,
                "answerable": answerable,
                "confidence": confidence,
            }

        rows = [
            row("dev", True, 0.9),
            row("dev", True, 0.8),
            row("dev", False, 0.1),
            row("dev", False, 0.2),
            row("test", True, 0.85),
            row("test", False, 0.15),
        ]
        result = ev2.abstention_metrics(rows)
        self.assertGreater(result["threshold_from_dev"], 0.2)
        self.assertLess(result["threshold_from_dev"], 0.8)
        test = result["test"]
        self.assertEqual(test["answered_rate_answerable"], 1.0)
        self.assertEqual(test["abstain_rate_unanswerable"], 1.0)
        self.assertEqual(test["false_answer_rate_unanswerable"], 0.0)
        self.assertEqual(test["balanced_accuracy"], 1.0)
        self.assertEqual(test["auroc"], 1.0)


class DatasetTests(unittest.TestCase):
    def test_v2_dataset_shape(self):
        queries = ev2.load_queries(ev2.QUERIES_PATH)
        self.assertEqual(len(queries), 30)
        self.assertEqual(
            {kind: sum(1 for q in queries if q["kind"] == kind) for kind in ("paraphrase", "multi_doc", "unanswerable")},
            {"paraphrase": 10, "multi_doc": 10, "unanswerable": 10},
        )
        self.assertEqual(sum(1 for q in queries if q["split"] == "dev"), 15)
        self.assertEqual(sum(1 for q in queries if q["split"] == "test"), 15)
        self.assertTrue(all(len(q["gold"]) == 2 for q in queries if q["kind"] == "multi_doc"))
        self.assertTrue(all(not q["gold"] for q in queries if q["kind"] == "unanswerable"))

    def test_v21_dataset_shape(self):
        queries = ev2.load_queries(ev21.QUERIES_PATH)
        self.assertEqual(len(queries), 60)
        self.assertEqual(
            {kind: sum(1 for q in queries if q["kind"] == kind) for kind in ("paraphrase", "multi_doc", "unanswerable")},
            {"paraphrase": 20, "multi_doc": 20, "unanswerable": 20},
        )
        self.assertEqual(sum(1 for q in queries if q["split"] == "dev"), 30)
        self.assertEqual(sum(1 for q in queries if q["split"] == "test"), 30)
        self.assertTrue(all(len(q["gold"]) == 2 for q in queries if q["kind"] == "multi_doc"))

    def test_v22_dataset_shape(self):
        queries = ev2.load_queries(ROOT / "benchmarks" / "stage0" / "retrieval_queries_v2_2.json")
        self.assertEqual(len(queries), 120)
        self.assertEqual(
            {kind: sum(1 for q in queries if q["kind"] == kind) for kind in ("paraphrase", "multi_doc", "unanswerable")},
            {"paraphrase": 40, "multi_doc": 40, "unanswerable": 40},
        )
        self.assertEqual(sum(1 for q in queries if q["split"] == "dev"), 60)
        self.assertEqual(sum(1 for q in queries if q["split"] == "test"), 60)
        self.assertTrue(all(len(q["gold"]) == 2 for q in queries if q["kind"] == "multi_doc"))
        self.assertTrue(all(not q["gold"] for q in queries if q["kind"] == "unanswerable"))
        self.assertEqual(len({q["id"] for q in queries}), 120)


class FtsOrTests(unittest.TestCase):
    def test_build_or_tsquery(self):
        query = ev1.build_or_tsquery("Как устроена экономика? Деньги и ресурсы")
        self.assertIn(" | ", query)
        self.assertIn("'экономика'", query)
        self.assertIn("'деньги'", query)
        self.assertEqual(ev1.build_or_tsquery("?!..."), "")


class CandidateScoringTests(unittest.TestCase):
    def test_scores_resort_candidates_and_break_ties_by_input_order(self):
        candidates = [
            {"chunk_id": "a", "source_key": "s", "page": 1, "ordinal": 0, "score": 0.9},
            {"chunk_id": "b", "source_key": "s", "page": 2, "ordinal": 0, "score": 0.8},
            {"chunk_id": "c", "source_key": "s", "page": 3, "ordinal": 0, "score": 0.7},
        ]
        ordered = ev21._score_candidates(candidates, [0.1, 2.0, 2.0])
        self.assertEqual([item["chunk_id"] for item in ordered], ["b", "c", "a"])
        self.assertEqual(ordered[0]["score"], 2.0)
        self.assertEqual(ordered[2]["rerank_score"], 0.1)
        self.assertEqual([item["rerank_rank"] for item in ordered], [1, 2, 3])


class MergeReportsTests(unittest.TestCase):
    def _report(self, gemma: bool) -> dict:
        base = {name: {"by_split": {"test": {"n": 30}}} for name in ev21.BASE_METHODS}
        methods = dict(base)
        if gemma:
            methods["hybrid_rrf_or_gemma_reranker"] = {"by_split": {"test": {"n": 30}}}
        else:
            methods["hybrid_rrf_or_qwen3_reranker"] = {"by_split": {"test": {"n": 30}}}
        return {
            "timestamp_utc": "2026-12-28T00:00:00+00:00",
            "queries_file": "benchmarks/stage0/retrieval_queries_v2_1.json",
            "query_count": 60,
            "dataset_note": "note",
            "elapsed_s": 10,
            "rerankers": {"top_n": 15, "gemma": {}, "qwen3": {}},
            "methods": methods,
        }

    def test_merges_methods_in_order(self):
        merged = merge.merge_reports(self._report(True), self._report(False))
        self.assertEqual(
            merged["methods_evaluated"],
            list(ev21.BASE_METHODS)
            + ["hybrid_rrf_or_gemma_reranker", "hybrid_rrf_or_qwen3_reranker"],
        )
        self.assertEqual(merged["query_count"], 60)
        self.assertEqual(merged["rerankers"]["enabled"], ["gemma", "qwen3"])

    def test_rejects_different_base_metrics(self):
        qwen = self._report(False)
        qwen["methods"]["fts"] = {"by_split": {"test": {"n": 1}}}
        with self.assertRaises(ValueError):
            merge.merge_reports(self._report(True), qwen)

    def test_rejects_mismatched_dataset(self):
        qwen = self._report(False)
        qwen["query_count"] = 30
        with self.assertRaises(ValueError):
            merge.merge_reports(self._report(True), qwen)

    def test_merges_optional_gguf_report(self):
        gemma = self._report(True)
        qwen3 = self._report(False)
        gguf = self._report(False)
        gguf["methods"].pop("hybrid_rrf_or_qwen3_reranker")
        gguf["methods"]["hybrid_rrf_or_qwen3_8b_q4_reranker"] = {
            "by_split": {"test": {"n": 30}}
        }
        gguf["rerankers"] = {"top_n": 15, "qwen3gguf": {"url": "http://127.0.0.1:8089"}}
        gguf["dataset_note"] = "other note"
        merged = merge.merge_reports(gemma, qwen3, gguf_report=gguf)
        self.assertIn("hybrid_rrf_or_qwen3_8b_q4_reranker", merged["methods_evaluated"])
        self.assertEqual(merged["rerankers"]["enabled"], ["gemma", "qwen3", "qwen3gguf"])
        self.assertIn("qwen3gguf", merged["rerankers"])


if __name__ == "__main__":
    unittest.main()
