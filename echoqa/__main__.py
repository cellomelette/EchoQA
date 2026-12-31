"""Command-line interface. All output stays local."""
import argparse
import json
import sys
from pathlib import Path

from .cases import generate_cases, extended_cases, generate_llm_cases, compile_plans
from .lab import MUTANTS
from .report import render
from .runner import campaign, failures, run


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description="EchoQA · 语音设备回归实验")
    parser.add_argument("command", choices=["demo", "check"], nargs="?", default="demo")
    parser.add_argument("--out", type=Path, default=Path("artifacts"))
    parser.add_argument("--fault", choices=[*MUTANTS, "all"], help="仅用于 check，all 指原始四种")
    parser.add_argument("--focus", default="", help="检索指定主题，配合 --llm")
    parser.add_argument("--legacy", action="store_true", help="使用原始 45 条用例")
    parser.add_argument("--case", help="仅用于 check，按 ID 复现单条用例")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--llm", action="store_true", help="追加在线模型生成的场景")
    source.add_argument("--plans", type=Path, help="追加离线 JSON 计划")
    args = parser.parse_args(argv)
    if args.command == "demo" and (args.fault or args.case):
        parser.error("--fault 和 --case 只能用于 check")
    if args.focus and not args.llm:
        parser.error("--focus 需要 --llm")
    cases = generate_cases() + ([] if args.legacy else extended_cases())
    if args.llm:
        cases += generate_llm_cases(args.focus)
    if args.plans:
        cases += compile_plans(json.loads(args.plans.read_text(encoding="utf-8-sig")))
    if args.case:
        cases = [c for c in cases if c["id"] == args.case]
        if not cases:
            parser.error("未找到用例 ID")
    if args.command == "demo":
        data = campaign(cases, None if args.legacy else MUTANTS)
        for name, ids in data["kills"].items():
            print(f"{name:20} {len(ids)} 条检出  {', '.join(ids)}")
    else:
        result = run(cases, "faulty" if args.fault else "baseline", args.fault)
        data = {"runs": [result], "fault": args.fault, "verified": not failures(result)}
    for batch in data["runs"]:
        bad = failures(batch)
        print(f"{batch['profile']:10} {len(batch['results']) - len(bad)}/{len(batch['results'])} 通过")
    args.out.mkdir(parents=True, exist_ok=True)
    dump(args.out / "results.json", data)
    dump(args.out / "cases.json", cases)
    page = args.out / "index.html"
    page.write_text(render(data), encoding="utf-8")
    print(page.resolve().as_uri())
    return 0 if data["verified"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        print(f"执行中止：{exc}", file=sys.stderr)
        sys.exit(2)
