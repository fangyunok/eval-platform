"""Build one self-contained dashboard from paired JSON runs using Python 3.11+."""
import argparse
import html
import json
from collections import Counter, defaultdict
from math import ceil, fsum, isfinite
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AGENTS = "https://github.com/fangyunok/agent-benchmark"
JUDGE = "https://github.com/fangyunok/llm-judge-eval/tree/main/mtbench"
RETRIEVAL = "https://github.com/fangyunok/retrieval-eval-lab"
LMSYS = "https://huggingface.co/datasets/lmsys/mt_bench_human_judgments"
CC_BY = "https://creativecommons.org/licenses/by/4.0/"
STUDIES = {
    "agent-dialogue": (
        "会议室预订 · 多轮对话",
        "模拟策略及用量。一次给全信息、拼接信息和分轮补充信息，结果有何不同？",
        "同一组会议室请求按 FULL、CONCAT、SHARDED 三种方式提出。每个请求在三种竞争场景下分别判定。"
        "通过率以每次试验为单位，成本和延迟来自模拟工具。重复场景共享任务，不能当成独立用户样本。",
        AGENTS + "/tree/main/dialogue",
    ),
    "agent-benchmark": (
        "售后工具调用 · 故障恢复",
        "模拟策略及用量。正常调用、写入前超时和写入后丢响应三种情况都成功才算通过。",
        "每个售后任务各试三次，检查终态与约束。采用三次都成功的判定（pass^3）。"
        "成本是三次模拟调用过程的总和。先取每个任务最慢一次的模拟耗时，再计算任务间 P95。",
        AGENTS,
    ),
    "mtbench": (
        "MT-Bench · 裁判一致性",
        "公开历史数据。正序判分与换位分歧判平两种规则，哪种更符合人工偏好？",
        "按题目、轮次和答案组合对齐历史记录。将裁判的 AB 与 BA 结果还原到同一方向。"
        "forward-only 只取正序，swap-tie 在两次不一致时采用平局。与参考偏好相同即通过。"
        "此处仅复核配对结果，未再次请求大模型。",
        JUDGE,
    ),
    "retrieval-top1": (
        "中英文检索 · Hit@1",
        "历史名次。检查混合检索加入重排后，正确结果能否排在第一。",
        "按查询比较历史排名，第一名命中才通过。按 en-US 和 zh-CN 分组，逐条显示原始查询与名次。"
        "候选在前五名内的相对变化可能影响首位命中。",
        RETRIEVAL,
    ),
    "retrieval-top5": (
        "中英文检索 · Hit@5",
        "历史名次。检查混合检索加入重排后，正确结果能否进入前五。",
        "与 Hit@1 使用同一批查询，前五名内命中即通过。"
        "排名从第一降到第二时，Hit@5 仍然通过。未进前五的条目没有更深名次。",
        RETRIEVAL,
    ),
}


def unique_keys(items):
    row = dict(items)
    if len(row) != len(items):
        raise ValueError("Duplicate JSON field")
    return row


def read_run(path, suite):
    run = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    if (not isinstance(run, dict) or set(run) != {"schema_version", "version", "suite", "cases"}
            or type(run["schema_version"]) is not int or run["schema_version"] != 1
            or run["suite"] != suite or not isinstance(run["version"], str) or not run["version"].strip()
            or not isinstance(run["cases"], list) or not run["cases"]):
        raise ValueError(f"Invalid run header or empty cases in {path}")
    index = {}
    for row in run["cases"]:
        required = {"id", "group", "passed", "detail"}
        optional = {"cost_usd", "latency_ms"}
        if not isinstance(row, dict) or not required <= row.keys() <= required | optional:
            raise ValueError(f"Invalid fields in {path}")
        if (type(row["passed"]) is not bool or not isinstance(row["detail"], str)
                or any(not isinstance(row[k], str) or not row[k].strip() for k in ("id", "group"))):
            raise ValueError(f"Invalid case in {path}")
        if row["id"] in index:
            raise ValueError(f"Duplicate case {row['id']} in {path}")
        for key in optional & row.keys():
            value = row[key]
            if type(value) not in (int, float) or not 0 <= value <= 1e12 or not isfinite(value):
                raise ValueError(f"Invalid {key} in {path}")
        index[row["id"]] = row
    return run["version"], index


def counts(rows):
    n = len(rows)
    outcomes = Counter(row["change"] for row in rows)
    a = outcomes["both_pass"] + outcomes["loss"]
    b = outcomes["both_pass"] + outcomes["gain"]
    return {
        "total": n, "baseline_passed": a, "candidate_passed": b,
        "delta_pp": 100 * (b - a) / n,
        **{k: outcomes[k] for k in ("gain", "loss", "both_pass", "both_fail")},
    }


def usage(index):
    cost = [r["cost_usd"] for r in index.values() if "cost_usd" in r]
    latency = sorted(r["latency_ms"] for r in index.values() if "latency_ms" in r)
    return {
        "cost_usd": fsum(cost) if len(cost) == len(index) else None,
        "p95_ms": latency[ceil(.95 * len(index)) - 1] if len(latency) == len(index) else None,
    }


def study(folder, suite, license_text):
    a_version, a = read_run(folder / "baseline.json", suite)
    b_version, b = read_run(folder / "candidate.json", suite)
    if a_version == b_version or a.keys() != b.keys():
        raise ValueError(f"{suite}: need distinct versions with the same case IDs")
    rows, groups = [], defaultdict(list)
    changes = {(True, True): "both_pass", (False, False): "both_fail",
               (True, False): "loss", (False, True): "gain"}
    for key in a:
        group = a[key]["group"]
        if group != b[key]["group"]:
            raise ValueError(f"{suite}: mismatched group on {key}")
        row = {"id": key, "group": group, "baseline": a[key], "candidate": b[key],
               "change": changes[a[key]["passed"], b[key]["passed"]]}
        rows.append(row)
        groups[group].append(row)
    title, note, description, url = STUDIES[suite]
    source = {"url": url, "description": description}
    if suite == "mtbench":
        source.update(dataset=LMSYS, attribution="LMSYS · MT-Bench Human Judgments",
                      license=CC_BY, changes="人工偏好筛选、配对及标签转换")
    if suite.startswith("retrieval-"):
        source["license"] = license_text
    return {
        "title": title, "note": note, "description": description, "source": source,
        "versions": [a_version, b_version], "size": len(rows), "suite": suite,
        "comparison": {
            "suite": suite, "baseline": a_version, "candidate": b_version,
            "summary": counts(rows),
            "groups": [{"group": k, **counts(v)} for k, v in groups.items()],
            "usage": {"baseline": usage(a), "candidate": usage(b)}, "cases": rows,
        },
    }


def build(examples, out):
    license_text = (examples / "RETRIEVAL-LICENSE").read_text(encoding="utf-8")
    studies = [study(examples / s, s, license_text) for s in STUDIES]
    data = json.dumps(studies, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    # A case detail can contain literal HTML including an end-script tag.
    data = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    page = page.replace("__CSS__", (ROOT / "app.css").read_text(encoding="utf-8"))
    page = page.replace("__JS__", (ROOT / "app.js").read_text(encoding="utf-8"))
    page = page.replace("__LICENSE__", html.escape(license_text)).replace("__DATA__", data)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8", newline="\n")
    for item in studies:
        s = item["comparison"]["summary"]
        print(f"{item['suite']}: {s['baseline_passed']} -> {s['candidate_passed']} / {s['total']}"
              f" (+{s['gain']}, -{s['loss']})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--examples", type=Path, default=Path("examples/studies"))
    parser.add_argument("--out", type=Path, default=Path("reports/explorer.html"))
    args = parser.parse_args()
    build(args.examples, args.out)
