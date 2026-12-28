from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import eval_retrieval_v2 as ev2  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
