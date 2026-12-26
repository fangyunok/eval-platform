"""Frozen case-level contracts from three independent evaluation projects."""
import json
import tempfile
import unittest
from pathlib import Path

from eval_platform.__main__ import showcase
from eval_platform.core import compare
from eval_platform.storage import Store

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CompanionReports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        db = Path(folder.name) / "runs.sqlite3"
        for _ in range(2):
            Store(db).add(showcase())
        cls.store = Store(db)

    def pair(self, suite, a="baseline", b="candidate"):
        return compare(self.store.get(suite, a), self.store.get(suite, b))

    def test_showcase_reopens_with_base_and_sft_selected(self):
        runs = self.store.runs()
        self.assertEqual(runs[-1]["suite"], "电商导购 v2")
        self.assertEqual([r["version"] for r in runs if r["suite"] == "电商导购 v2"],
                         ["base", "hybrid", "sft"])

    def test_different_units_remain_separate(self):
        runs = self.store.runs()
        self.assertEqual(len(runs), 7)
        self.assertEqual({r["suite"] for r in runs},
                         {"电商导购 v2", "agent-benchmark", "llm-judge-eval"})

    def test_judge_order_failure_survives_aggregate_improvement(self):
        result = self.pair("llm-judge-eval")
        self.assertFalse(result["gate"]["passed"])
        self.assertEqual([p["id"] for p in result["pairs"] if p["outcome"] == "regressed"],
                         ["rule-02"])
        self.assertEqual(result["summary"]["improved"], 5)
        self.assertEqual(result["resources"]["cost_usd"]["count"], 0)

    def test_agent_uses_all_profiles_and_aggregated_simulation_cost(self):
        result = self.pair("agent-benchmark")
        self.assertTrue(result["gate"]["passed"])
        self.assertEqual(result["summary"]["improved"], 7)
        self.assertEqual([p["id"] for p in result["pairs"] if p["outcome"] == "unresolved"],
                         ["A03"])
        self.assertAlmostEqual(result["resources"]["cost_usd"]["after"], .0186)

    def test_shop_same_outputs_different_reference_versions(self):
        initial = self.pair("电商导购 v2", "base", "sft")
        self.assertEqual(initial["summary"], dict(total=40, before=18, after=24, delta_pp=15,
                         stable=10, improved=14, regressed=8, unresolved=8))
        self.assertFalse(initial["gate"]["passed"])
        numeric = next(g for g in initial["groups"] if g["group"] == "数值筛选")
        self.assertEqual((numeric["total"], numeric["regressed"], numeric["improved"]), (11, 6, 1))
        repair = self.pair("电商导购 v2", "sft", "hybrid")
        self.assertTrue(repair["gate"]["passed"])
        self.assertEqual(repair["summary"]["after"], 34)
        self.assertEqual(self.pair("电商导购 v2", "base", "hybrid")["summary"]["regressed"], 2)

    def test_blind_input_contains_every_pair_without_reference_labels(self):
        text = (EXAMPLES / "shop/blind-input.jsonl").read_text(encoding="utf-8")
        rows = [json.loads(line) for line in text.splitlines()]
        pairs = {p["id"]: p for p in self.pair("电商导购 v2", "base", "sft")["pairs"]}
        self.assertEqual(len(rows), len(pairs))
        self.assertEqual({r["id"] for r in rows}, pairs.keys())
        for r in rows:
            self.assertEqual(set(r), {"id", "group", "prompt", "X", "Y"})
            pair = pairs[r["id"]]
            self.assertEqual(r["group"], pair["group"])
            for side, label, key in [("base", "基座模型", "X"), ("next", "微调模型", "Y")]:
                prefix = f"题目　{r['prompt']}\n{label}　{r[key]}\n未通过的检查　"
                self.assertTrue(pair[side]["detail"].startswith(prefix))
