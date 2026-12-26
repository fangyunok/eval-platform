"""Exercise each study and check the gate on a small, explicitly bounded domain."""

import itertools
import unittest
from pathlib import Path

from eval_platform.core import Invalid, compare, normalize, parse
from tools.sync_studies import retrieval


def tiny(name, values):
    return dict(schema_version=1, suite="bounded", version=name,
                cases=[dict(id=str(i), group=str(i % 2), passed=value, detail="")
                       for i, value in enumerate(values)])


class GateTests(unittest.TestCase):
    def test_gate_against_sets(self):
        # Independent specification: IDs that were successful but no longer are.
        checks = 0
        for size in range(1, 4):
            for bits in itertools.product((True, False), repeat=2 * size):
                a, b = bits[:size], bits[size:]
                good_a, good_b = ({str(i) for i, ok in enumerate(v) if ok} for v in (a, b))
                baseline = normalize(tiny("a", a))
                for order in itertools.permutations(tiny("b", b)["cases"]):
                    doc = tiny("b", b)
                    doc["cases"] = list(order)
                    candidate = normalize(doc)
                    for budget in range(size + 1):
                        result = compare(baseline, candidate, budget)
                        self.assertEqual(result["gate"]["passed"], len(good_a - good_b) <= budget)
                        self.assertEqual(result["summary"]["improved"], len(good_b - good_a))
                        self.assertEqual({r["id"] for r in result["pairs"]
                                          if r["outcome"] == "regressed"}, good_a - good_b)
                        checks += 1
        self.assertEqual(checks, 1640)

    def test_bad_pairs_never_pass(self):
        a = normalize(tiny("a", [True, False]))
        b = tiny("b", [True, True])
        b["cases"][1]["group"] = "wrong"
        with self.assertRaises(Invalid):
            compare(a, normalize(b))
        with self.assertRaises(Invalid):
            compare(a, normalize(tiny("b", [True])))
        b["cases"][1]["id"] = "0"
        with self.assertRaises(Invalid):
            normalize(b)


class StudyTests(unittest.TestCase):
    def test_immutable_import(self):
        from tempfile import TemporaryDirectory
        from eval_platform.__main__ import studies
        from eval_platform.storage import Store
        with TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "e.db")
            for _ in range(2):
                store.add(studies())
            self.assertEqual(len(store.runs()), 10)
            self.assertEqual({r["suite"] for r in store.runs()},
                             {"agent-benchmark", "agent-dialogue", "mtbench",
                              "retrieval-top1", "retrieval-top5"})

    def test_studies(self):
        expected = {
            "agent-benchmark": (12, 4, 11, 7, 0),
            "agent-dialogue": (108, 89, 105, 16, 0),
            "mtbench": (745, 562, 573, 38, 27),
            "retrieval-top1": (60, 7, 16, 13, 4),
            "retrieval-top5": (60, 19, 26, 7, 0),
        }
        for suite, counts in expected.items():
            with self.subTest(suite=suite):
                folder = Path("examples/studies") / suite
                left, right = (normalize(parse((folder / f"{name}.json").read_bytes()))
                               for name in ("baseline", "candidate"))
                result = compare(left, right)
                self.assertEqual(result["suite"], suite)
                self.assertEqual(tuple(result["summary"][field] for field in (
                    "total", "before", "after", "improved", "regressed")), counts)
                self.assertEqual(result["gate"]["passed"], counts[-1] == 0)

    def test_retrieval_cutoff_and_unobservable_ranks(self):
        query = dict(id="example", locale="zh-CN", query="示例", ranks={"s": 2}, leaked=[])
        data = dict(k=5, baseline="s", cases=[query])
        self.assertFalse(retrieval(data, 1, "baseline")["cases"][0]["passed"])
        self.assertTrue(retrieval(data, 5, "baseline")["cases"][0]["passed"])
        query["ranks"]["s"] = None
        self.assertFalse(retrieval(data, 5, "baseline")["cases"][0]["passed"])
        with self.assertRaises(ValueError):
            retrieval(data, 10, "baseline")
        for rank in (True, 0, 6, "1"):
            query["ranks"]["s"] = rank
            with self.assertRaises(ValueError):
                retrieval(data, 1, "baseline")
