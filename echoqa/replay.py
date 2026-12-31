"""Rerun only failed scenarios from a saved report, preserving original oracles."""
import argparse
import json
from pathlib import Path

from .runner import run, failures
from .device import FAULTS


def collect(data):
    pending = {}
    for batch in data["runs"]:
        for record in batch["results"]:
            if record["passed"]:
                continue
            case = {k: record[k] for k in (
                "id", "title", "category", "requirement", "source", "steps", "defect")}
            if pending.setdefault(case["id"], case) != case:
                raise ValueError("同一 ID 对应不同场景")
    if not pending:
        raise ValueError("报告没有可复测的失败场景")
    return list(pending.values())


def main():
    parser = argparse.ArgumentParser(description="回放本项目生成的失败记录")
    parser.add_argument("report", type=Path)
    parser.add_argument("--fault", choices=[*FAULTS, "all"])
    args = parser.parse_args()
    try:
        cases = collect(json.loads(args.report.read_text("utf-8")))
        batch = run(cases, "replay", args.fault)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        parser.error(str(exc))
    for r in batch["results"]:
        print("PASS" if r["passed"] else "FAIL", r["id"], r["title"])
    print(f"{len(cases)-len(failures(batch))}/{len(cases)} 通过")
    return int(bool(failures(batch)))


if __name__ == "__main__":
    raise SystemExit(main())
