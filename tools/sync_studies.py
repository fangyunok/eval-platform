"""Copy the two evaluation exports and adapt Retrieval Eval Lab's rank snapshot."""

import argparse
import json
from pathlib import Path
from shutil import copyfile


def retrieval(report, k, side):
    if type(k) is not int or not 1 <= k <= report["k"]:
        raise ValueError("cutoff exceeds the observed retrieval depth")
    method = report[side]
    rows, ids = [], set()
    for r in report["cases"]:
        rank = r["ranks"][method]
        if rank is not None and (type(rank) is not int or not 1 <= rank <= report["k"]):
            raise ValueError(f"invalid rank for {r['id']}")
        if r["id"] in ids or r["leaked"]:
            raise ValueError("duplicate query or evidence leaked across products")
        ids.add(r["id"])
        position = f"第 {rank} 名" if rank is not None else f"前 {report['k']} 未命中"
        rows.append(dict(id=r["id"], group=r["locale"], passed=rank is not None and rank <= k,
                         detail=f"{r['query']} · {position} · Hit@{k}"))
    if not rows:
        raise ValueError("empty ranking report")
    return dict(schema_version=1, suite=f"retrieval-top{k}", version=method, cases=rows)


def sync(agent, judge, lab, out):
    report = json.loads((lab / "reports/report.json").read_text(encoding="utf-8"))
    for side in ("baseline", "candidate"):
        for name, source in [
            ("agent-dialogue", agent / "reports/dialogue"),
            ("agent-benchmark", agent / "reports"),
            ("mtbench", judge / "mtbench/reports"),
        ]:
            path = source / (side + ".json")
            if json.loads(path.read_text(encoding="utf-8"))["suite"] != name:
                raise ValueError(f"unexpected suite in {path}")
            (out / name).mkdir(parents=True, exist_ok=True)
            copyfile(path, out / name / path.name)
        for k in (1, 5):
            run = retrieval(report, k, side)
            folder = out / run["suite"]
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{side}.json").write_text(json.dumps(run, ensure_ascii=False, indent=2) + "\n",
                                                 encoding="utf-8", newline="\n")
    copyfile(lab / "data/LICENSE", out / "RETRIEVAL-LICENSE")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("agent", "judge", "lab"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("examples/studies"))
    sync(**vars(parser.parse_args()))
