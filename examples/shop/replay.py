"""Convert a local copy of the published shopping results. No inference or network."""
import argparse
import json
from pathlib import Path

SOURCES = {
    "base": "base_1_5b_extended",
    "sft": "sft_1_5b_v2_extended",
    "hybrid": "hybrid_rules_v1_extended",
}


def read(path):
    records = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        row = json.loads(line)
        if row["id"] in records:
            raise ValueError(f"duplicate ID in {path.name}: {row['id']}")
        records[row["id"]] = row
    return records


def build(root):
    questions = read(root / "data/eval/ecommerce_eval_v2.jsonl")
    if len(questions) != 40:
        raise ValueError("expected the 40-case v2 snapshot")
    for version, source in SOURCES.items():
        answers = read(root / f"outputs/evaluation/{source}.jsonl")
        if answers.keys() != questions.keys():
            raise ValueError(f"unaligned IDs in {source}")
        cases = []
        for key, question in questions.items():
            row = answers[key]
            if row["category"] != question["category"]:
                raise ValueError(f"group changed for {key}")
            if type(row["passed"]) is not bool or row["passed"] == bool(row["failed_checks"]):
                raise ValueError(f"inconsistent checks for {key}")
            rule = row.get("decision_source") == "deterministic_rules"
            label = "预先整理输入 + 规则" if rule else ("基座模型" if version == "base" else "微调模型")
            failed = " / ".join(row["failed_checks"]) or "无"
            [message] = question["messages"]
            detail = (f"题目　{message['content']}\n{label}　{row['answer']}"
                      f"\n未通过的检查　{failed}")
            cases.append(dict(id=key, group=row["category"], passed=row["passed"], detail=detail))
        yield dict(schema_version=1, suite="电商导购 v2", version=version, cases=cases)


def blind_input(root):
    """Use all 40 pairs so the sample is not selected by an imperfect keyword grader."""
    questions = read(root / "data/eval/ecommerce_eval_v2.jsonl")
    base, sft = (read(root / f"outputs/evaluation/{SOURCES[v]}.jsonl") for v in ("base", "sft"))
    for key, question in questions.items():
        yield dict(id=key, group=question["category"], prompt=question["messages"][0]["content"],
                   X=base[key]["answer"], Y=sft[key]["answer"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path, help="path to ecommerce-llm-post-training")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    reports = list(build(args.checkout))
    args.out.mkdir(parents=True, exist_ok=True)
    for report in reports:
        dest = args.out / (report["version"] + ".json")
        dest.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8", newline="\n")
        print(dest, sum(c["passed"] for c in report["cases"]), "/", len(report["cases"]))

    with (args.out / "blind-input.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for pair in blind_input(args.checkout):
            f.write(json.dumps(pair, ensure_ascii=False) + "\n")
