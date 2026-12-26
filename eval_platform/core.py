"""Normalize independent runs and compute a strict, case-level paired comparison."""
import hashlib
import json
import math
from collections import Counter, defaultdict

MAX_CASES = 5000
MAX_BYTES = 8 * 1024 * 1024
METRICS = ("latency_ms", "cost_usd")
OUTCOMES = {
    (True, True): "stable",
    (False, False): "unresolved",
    (False, True): "improved",
    (True, False): "regressed",
}


class Invalid(ValueError):
    """An input error that can be shown to the operator."""


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise Invalid("JSON 对象含有重复字段")
        obj[key] = value
    return obj


def parse(raw):
    if len(raw) > MAX_BYTES:
        raise Invalid("每批输入不能超过 8 MiB")
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    except Invalid:
        raise
    except (ValueError, RecursionError) as exc:
        raise Invalid("请提供有效的 UTF-8 JSON") from exc


def _shape(obj, required, optional=()):
    if not isinstance(obj, dict):
        raise Invalid("需要 JSON 对象")
    if not set(required) <= obj.keys() or obj.keys() - set(required) - set(optional):
        raise Invalid("字段缺失或多余，必填字段为 " + ", ".join(required))


def _text(value, key, limit=128, free=False):
    if not isinstance(value, str) or len(value) > limit:
        raise Invalid(f"{key} 需要长度不超过 {limit} 的字符串")
    if not free and (not value.strip() or value.strip() != value or not value.isprintable()):
        raise Invalid(f"{key} 不能为空，不能含首尾空格或控制字符")
    try:
        value.encode("utf-8")
    except UnicodeError as exc:
        raise Invalid(f"{key} 含无效字符") from exc
    if "\x00" in value:
        raise Invalid(f"{key} 含空字符")
    return value


def _words(case, key):
    words = case.get(key, [])
    if not isinstance(words, list) or len(words) > 128:
        raise Invalid(f"{key} 需要最多 128 个字符串组成的数组")
    return sorted({_text(w, key, 512) for w in words})


def _score(case):
    answer = _text(case["answer"], "answer", 4096, free=True)
    required, forbidden = _words(case, "required"), _words(case, "forbidden")
    if not required or set(required) & set(forbidden):
        raise Invalid("required 至少需要一项，且不能和 forbidden 重复")
    missing = [w for w in required if w not in answer]
    found = [w for w in forbidden if w in answer]
    reasons = []
    if missing:
        reasons.append("缺少「" + "」「".join(missing) + "」")
    if found:
        reasons.append("出现「" + "」「".join(found) + "」")
    message = "，".join(reasons) or "满足全部规则"
    row = dict(id=case["id"], group=case["group"], passed=not reasons,
               detail=message + "\n回答 · " + answer)
    return row, (required, forbidden)


def normalize(raw):
    _shape(raw, ("schema_version", "suite", "version", "cases"), ("grader",))
    if type(raw["schema_version"]) is not int or raw["schema_version"] != 1:
        raise Invalid("需要整数 schema_version = 1")
    for key in ("suite", "version"):
        _text(raw[key], key)
    grader = raw.get("grader", "external")
    if grader not in ("external", "keywords"):
        raise Invalid("grader 仅支持 external 或 keywords")
    cases = raw["cases"]
    if not isinstance(cases, list) or not 1 <= len(cases) <= MAX_CASES:
        raise Invalid(f"每个版本需要 1 至 {MAX_CASES} 条用例")
    seen, rows, rules = set(), [], {}
    for i, case in enumerate(cases, 1):
        try:
            if grader == "external":
                _shape(case, ("id", "group", "passed", "detail"), METRICS)
                if type(case["passed"]) is not bool:
                    raise Invalid("passed 需要 true 或 false")
                _text(case["detail"], "detail", 8192, free=True)
                row = dict(case)
            else:
                _shape(case, ("id", "group", "answer", "required"), ("forbidden", *METRICS))
                row, rule = _score(case)
            cid = _text(case["id"], "id")
            _text(case["group"], "group")
            if cid in seen:
                raise Invalid("同一版本中的用例 ID 重复")
            seen.add(cid)
            if grader == "keywords":
                rules[cid] = rule
            for key in METRICS:
                if key in case:
                    number = case[key]
                    if type(number) not in (float, int) or not 0 <= number <= 1e15:
                        raise Invalid(f"{key} 需要非负有限数字，最大为 1e15")
                    row[key] = number
            rows.append(row)
        except Invalid as exc:
            raise Invalid(f"第 {i} 行 · {exc}") from exc
    return dict(suite=raw["suite"], version=raw["version"], grader=grader,
                rules=rules, cases=sorted(rows, key=lambda r: r["id"]))


def fingerprint(snapshot):
    data = json.dumps(snapshot, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def describe(run):
    return dict(suite=run["suite"], version=run["version"], grader=run["grader"],
                count=len(run["cases"]), passed=sum(r["passed"] for r in run["cases"]),
                sha256=fingerprint(run))


def _summary(pairs):
    total = len(pairs)
    counts = Counter(row["outcome"] for row in pairs)
    before = counts["stable"] + counts["regressed"]
    after = counts["stable"] + counts["improved"]
    return dict(total=total, before=before, after=after, delta_pp=round(100 * (after - before) / total, 6),
                **{key: counts[key] for key in OUTCOMES.values()})


def _resource(pairs, key):
    linked = [p for p in pairs if key in p["base"] and key in p["next"]]
    if not linked:
        return {"count": 0, "before": None, "after": None}
    divisor = len(linked) if key == "latency_ms" else 1
    return {"count": len(linked), **{
        name: math.fsum(p[side][key] for p in linked) / divisor
        for name, side in (("before", "base"), ("after", "next"))
    }}


def compare(base, candidate, budget=0):
    if type(budget) is not int or not 0 <= budget <= MAX_CASES:
        raise Invalid(f"新增失败上限应为 0 至 {MAX_CASES} 的整数")
    if base["suite"] != candidate["suite"] or base["version"] == candidate["version"]:
        raise Invalid("请选择同一数据集中的两个不同版本")
    if base["grader"] != candidate["grader"]:
        raise Invalid("两个版本使用的评分器不同")
    left, right = ({c["id"]: c for c in run["cases"]} for run in (base, candidate))
    if left.keys() != right.keys():
        missing = left.keys() - right.keys()
        extra = right.keys() - left.keys()
        raise Invalid(f"用例无法配对，候选缺少 {len(missing)} 条，新增 {len(extra)} 条。"
                      f"请检查 {min(missing or extra)} 等 ID")
    if base["rules"] != candidate["rules"]:
        raise Invalid("关键词规则发生变化，请重新评测两个版本")
    pairs, groups = [], defaultdict(list)
    for cid, a in left.items():
        b = right[cid]
        if a["group"] != b["group"]:
            raise Invalid(f"{cid} 的分组发生变化，请核对评测集")
        pair = dict(id=cid, group=a["group"], base=a, next=b,
                    outcome=OUTCOMES[a["passed"], b["passed"]])
        groups[a["group"]].append(pair)
        pairs.append(pair)
    summary = _summary(pairs)
    return dict(
        suite=base["suite"], baseline=describe(base), candidate=describe(candidate),
        summary=summary, gate=dict(budget=budget, passed=summary["regressed"] <= budget),
        groups=[{"group": name, **_summary(group)} for name, group in sorted(groups.items())],
        resources={key: _resource(pairs, key) for key in METRICS}, pairs=pairs,
    )
