import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .core import Invalid, compare, normalize, parse
from .server import create_server
from .storage import Store

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def showcase():
    # Order controls the initial UI selection, base vs sft on the historical suite.
    paired = [f"paired/{name}-{version}.json"
              for name in ("llm-judge-eval", "agent-benchmark")
              for version in ("baseline", "candidate")]
    shop = ["shop/base.json", "shop/hybrid.json", "shop/sft.json"]
    return [parse((EXAMPLES / name).read_bytes()) for name in paired + shop]


def studies():
    suites = ("retrieval-top1", "retrieval-top5", "agent-benchmark", "mtbench", "agent-dialogue")
    return [parse((EXAMPLES / "studies" / suite / name).read_bytes())
            for suite in suites for name in ("baseline.json", "candidate.json")]


def main(argv=None):
    parser = argparse.ArgumentParser(description="在本机管理和对比评测记录。")
    parser.add_argument("--db", type=Path, default=Path("evaluations.sqlite3"))
    parser.add_argument("--port", type=int, default=8765)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--showcase", action="store_true", help="导入裁判、售后 Agent 与电商导购的 7 份示例")
    mode.add_argument("--studies", action="store_true", help="载入五组对照实验的十个版本")
    mode.add_argument("--empty", action="store_true", help="空库启动时不加载演示")
    cmds = parser.add_subparsers(dest="cmd")
    check = cmds.add_parser("compare", help="离线对比两份 JSON，执行新增失败门禁")
    check.add_argument("baseline", type=Path)
    check.add_argument("candidate", type=Path)
    check.add_argument("--budget", type=int, default=0)
    check.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "compare":
            reports = [normalize(parse(p.read_bytes())) for p in (args.baseline, args.candidate)]
            result = compare(*reports, budget=args.budget)
            if args.out:
                if args.out.resolve() in {p.resolve() for p in (args.baseline, args.candidate)}:
                    raise Invalid("报告路径不能覆盖输入")
                with args.out.open("w", encoding="utf-8", newline="\n") as f:
                    json.dump(result, f, indent=2, ensure_ascii=False)
                    f.write("\n")
            print(json.dumps({k: result[k] for k in ("summary", "gate")}))
            return 0 if result["gate"]["passed"] else 1

        if not 0 <= args.port <= 65535:
            raise Invalid("端口范围为 0 至 65535")
        store = Store(args.db)
        if args.studies:
            store.add(studies())
        elif args.showcase:
            store.add(showcase())
        elif not args.empty and not store.runs():
            store.add([parse((EXAMPLES / name).read_bytes())
                       for name in ("baseline.json", "candidate.json")])
        with create_server(store, args.port) as server:
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()
    except (Invalid, OSError, sqlite3.Error) as exc:
        print(f"错误 · {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
