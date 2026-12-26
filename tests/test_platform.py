import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from http.client import HTTPConnection
from io import StringIO
from pathlib import Path
from threading import Thread

from eval_platform.__main__ import EXAMPLES, main
from eval_platform.core import Invalid, compare, describe, normalize, parse
from eval_platform.server import create_server
from eval_platform.storage import Store


def run_doc(version="base", passes=(True, False, True, False)):
    return {
        "schema_version": 1, "suite": "客服 & 发票", "version": version,
        "cases": [dict(id=f"c{i}", group=f"g{i // 2}", passed=ok, detail=f"核对 {i}")
                  for i, ok in enumerate(passes)],
    }


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.a = run_doc()
        self.b = run_doc("next", (False, True, True, False))

    def test_paired_by_id_even_when_order_changes(self):
        a, b = normalize(self.a), normalize(self.b)
        self.b["cases"].reverse()
        self.assertEqual(describe(b), describe(normalize(self.b)))
        result = compare(a, normalize(self.b))
        self.assertEqual(result["summary"], dict(total=4, before=2, after=2, stable=1,
                                                 regressed=1, improved=1, unresolved=1, delta_pp=0))
        self.assertEqual(result["groups"][0]["regressed"], 1)
        self.assertEqual(result["pairs"][0]["outcome"], "regressed")
        self.assertFalse(result["gate"]["passed"])
        self.assertTrue(compare(a, b, 1)["gate"]["passed"])

    def test_invalid_budget(self):
        for value in (-1, True, 3.1, 5001):
            with self.subTest(value=value), self.assertRaises(Invalid):
                compare(normalize(self.a), normalize(self.b), value)

    def test_metrics_only_use_matched_rows(self):
        self.a["cases"][0].update(latency_ms=100, cost_usd=0.2)
        self.b["cases"][0].update(latency_ms=200, cost_usd=0.1)
        self.a["cases"][1].update(latency_ms=400)
        self.b["cases"][1].update(latency_ms=800)
        self.a["cases"][2].update(latency_ms=999, cost_usd=25)
        self.b["cases"][3].update(latency_ms=999, cost_usd=3)
        usage = compare(normalize(self.a), normalize(self.b))["resources"]
        self.assertEqual(usage["latency_ms"], dict(count=2, before=250, after=500))
        self.assertEqual(usage["cost_usd"], dict(count=1, before=0.2, after=0.1))

    def test_missing_metrics_are_not_zero(self):
        metric = compare(normalize(self.a), normalize(self.b))["resources"]["cost_usd"]
        self.assertEqual(metric, dict(count=0, before=None, after=None))

    def test_reject_misalignment(self):
        for field in ("id", "group"):
            b = deepcopy(self.b)
            b["cases"][0][field] = "changed"
            with self.subTest(field=field), self.assertRaises(Invalid):
                compare(normalize(self.a), normalize(b))
        for patch in (dict(version="base"), dict(suite="other"), dict(cases=self.b["cases"][:1])):
            with self.assertRaises(Invalid):
                compare(normalize(self.a), normalize(self.b | patch))

    def test_reject_invalid_cases(self):
        for patch in (dict(id="c1"), dict(id="c0 "), dict(group=""), dict(passed=1),
                      dict(passed=None), dict(detail=123), dict(cost_usd=True), dict(group="a\nb"),
                      dict(latency_ms=float("nan")), dict(cost_usd=float("inf")),
                      dict(cost_usd=-1), dict(extra="xx"), dict(id="\ud800")):
            a = deepcopy(self.a)
            a["cases"][0].update(patch)
            with self.subTest(patch=patch), self.assertRaises(Invalid):
                normalize(a)

    def test_reject_invalid_header(self):
        for patch in (dict(schema_version=True), dict(schema_version=2), dict(grader=[]),
                      dict(cases=[]), dict(cases=[{}]), dict(cases=[None]*5001),
                      dict(suite=" "), dict(version="")):
            with self.assertRaises(Invalid):
                normalize(self.a | patch)

    def test_reject_ambiguous_json(self):
        for data in (b"not JSON", b'{"a":{"b":1,"b":2}}', b'"' + b"x" * 8388608 + b'"'):
            with self.assertRaises(Invalid):
                parse(data)
        self.assertEqual(parse(b"\xef\xbb\xbf{}"), {})

    def test_demo_and_rules(self):
        a, b = [parse((EXAMPLES / f"{v}.json").read_bytes()) for v in ("baseline", "candidate")]
        result = compare(normalize(a), normalize(b))
        self.assertEqual(result["summary"]["before"], 13)
        self.assertEqual(result["summary"]["after"], 17)
        self.assertEqual(result["summary"]["regressed"], 1)
        self.assertIn("完好", result["pairs"][0]["next"]["detail"])
        self.assertFalse(result["gate"]["passed"])
        b["cases"][0]["required"] = ["different"]
        with self.assertRaises(Invalid):
            compare(normalize(a), normalize(b))

    def test_keyword_constraints(self):
        doc = run_doc()
        doc.update(grader="keywords", cases=[
            dict(id="x", group="y", required=["one"], forbidden=["two"], answer="one two")
        ])
        self.assertFalse(normalize(doc)["cases"][0]["passed"])
        for invalid in ([], ["two"], [" "], "one", [3], ["one"]*129):
            doc["cases"][0]["required"] = invalid
            with self.assertRaises(Invalid):
                normalize(doc)


class StoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "runs.sqlite3"
        self.store = Store(self.db)

    def test_content_idempotency_and_persistence(self):
        a = run_doc()
        self.store.add(a)
        a["cases"].reverse()
        self.store.add(a)
        reopened = Store(self.db)
        self.assertEqual(len(reopened.runs()), 1)
        self.assertEqual(reopened.get(a["suite"], "base"), normalize(a))
        self.assertEqual(json.loads(reopened.source(a["suite"], "base")), run_doc())
        with self.assertRaises(Invalid):
            reopened.source(a["suite"], "missing")

    def test_roll_back_invalid_or_conflicting_batch(self):
        self.store.add(run_doc())
        for conflict in (run_doc(passes=(False,)), {}, 5):
            with self.assertRaises(Invalid):
                self.store.add([run_doc("new"), conflict])
            self.assertEqual(len(self.store.runs()), 1)

    def test_cli_gate_and_exit_codes(self):
        out = self.root / "result.json"
        args = ["compare", str(EXAMPLES / "baseline.json"), str(EXAMPLES / "candidate.json")]
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(main([*args, "--out", str(out)]), 1)
            self.assertFalse(json.loads(out.read_bytes())["gate"]["passed"])
            self.assertEqual(main([*args, "--budget", "1"]), 0)
            self.assertEqual(main([*args, "--out", args[1]]), 2)
            self.assertEqual(main([*args, "--budget", "-1"]), 2)


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        store = Store(Path(temp.name) / "test.db")
        cls.server = create_server(store, 0)
        thread = Thread(target=cls.server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.server.shutdown)

    def request(self, path, data=None, status=200, **headers):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=4)
        self.addCleanup(conn.close)
        if data is not None:
            headers.setdefault("Content-Type", "application/json")
        conn.request("GET" if data is None else "POST", path, body=data, headers=headers)
        res = conn.getresponse()
        payload = res.read()
        self.assertEqual(res.status, status, payload[:200])
        self.assertIsNone(res.getheader("Access-Control-Allow-Origin"))
        self.assertIn("frame-ancestors 'none'", res.getheader("Content-Security-Policy"))
        return payload

    def test_static_allowlist(self):
        for path in ("/", "/app.js", "/style.css", "/mark.svg"):
            self.assertTrue(self.request(path))
        self.request("/../core.py", status=404)
        self.request("/api/missing", b"{}", 404)

    def test_same_origin_and_content_type(self):
        self.request("/api/runs", status=403, Host="invalid.example")
        self.request("/api/import", b"{}", 403, Origin="https://remote.example")
        self.request("/api/import", b"{}", 415, **{"Content-Type":"text/plain"})
        self.request("/api/import", b"{}", 413, **{"Content-Length":"9999999"})
        self.request("/api/import", b'{"x":1,"x":2}', 400)
        self.request("/api/compare?foo=bar", status=400)

    def test_end_to_end(self):
        from urllib.parse import urlencode
        first = run_doc()
        second = run_doc("next", (True, False, False, False))
        self.request("/api/import", json.dumps(first).encode())
        self.request("/api/import", json.dumps([first,second]).encode())
        self.assertEqual(len(json.loads(self.request("/api/runs"))["runs"]), 2)
        query = urlencode(dict(suite=first["suite"], version="next"))
        self.assertEqual(json.loads(self.request("/api/run?" + query)), second)
        url = "/api/compare?" + urlencode(dict(suite=first["suite"], baseline="base", candidate="next"))
        self.assertFalse(json.loads(self.request(url))["gate"]["passed"])
        self.assertTrue(json.loads(self.request(url + "&budget=1"))["gate"]["passed"])
        self.request(url + "&budget=1.5", status=400)


if __name__ == "__main__":
    unittest.main()
