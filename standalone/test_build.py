import json
import tempfile
import unittest
from pathlib import Path

import build


class PairTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.a = dict(schema_version=1, suite="mtbench", version="v1", cases=[
            dict(id="a", group="one", passed=True, detail="</script>"),
            dict(id="b", group="two", passed=False, detail=""),
        ])
        self.b = dict(self.a, version="v2", cases=[
            dict(id="b", group="two", passed=True, detail=""),
            dict(id="a", group="one", passed=False, detail=""),
        ])

    def compare(self):
        for key, obj in [("baseline", self.a), ("candidate", self.b)]:
            (self.folder / (key + ".json")).write_text(json.dumps(obj), encoding="utf-8")
        return build.study(self.folder, "mtbench", "")

    def test_order_independence_and_offsets(self):
        data = self.compare()
        pair = data["comparison"]
        self.assertEqual(pair["summary"]["delta_pp"], 0)
        self.assertEqual([case["change"] for case in pair["cases"]], ["loss", "gain"])
        self.assertIn("creativecommons.org", data["source"]["license"])
        self.assertIsNone(pair["usage"]["candidate"]["p95_ms"])

    def test_unpaired_ids_rejected(self):
        self.b["cases"].pop()
        with self.assertRaises(ValueError):
            self.compare()

    def test_duplicate_rejected(self):
        self.b["cases"].append(self.b["cases"][0])
        with self.assertRaises(ValueError):
            self.compare()

    def test_changed_group_rejected(self):
        self.b["cases"][0]["group"] = "renamed"
        with self.assertRaises(ValueError):
            self.compare()

    def test_boolean_required(self):
        self.b["cases"][0]["passed"] = 1
        with self.assertRaises(ValueError):
            self.compare()

    def test_invalid_measurements_rejected(self):
        for invalid in (False, float("nan"), -1):
            self.b["cases"][0]["latency_ms"] = invalid
            with self.assertRaises(ValueError):
                self.compare()

    def test_html_encodes_case_data(self):
        for suite in build.STUDIES:
            (self.folder / suite).mkdir()
            for key, obj in [("baseline", self.a), ("candidate", self.b)]:
                path = self.folder / suite / (key + ".json")
                path.write_text(json.dumps(dict(obj, suite=suite)), encoding="utf-8")
        (self.folder / "RETRIEVAL-LICENSE").write_text("<license>", encoding="utf-8")
        out = self.folder / "output.html"
        build.build(self.folder, out)
        page = out.read_text(encoding="utf-8")
        self.assertEqual(page.count("</script>"), 2)
        self.assertIn(r"\u003c/script\u003e", page)
        self.assertIn("&lt;license&gt;", page)
