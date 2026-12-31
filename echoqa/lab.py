"""Controlled mutation experiments on identical simulator builds."""
from __future__ import annotations

import argparse
import json
from itertools import combinations, product
from pathlib import Path

from .cases import ACTIONS, _compile, extended_cases, generate_cases
from .device import EXTRA_FAULTS, FAULTS
from .runner import execute

MUTANTS = (*FAULTS, *EXTRA_FAULTS)


def scenario(plan):
    if not (isinstance(plan, list) and 1 <= len(plan) <= 12 and
            all(isinstance(k, str) and k in ACTIONS for k in plan)):
        raise ValueError("请选择 1–12 个目录内动作")
    case = _compile("LAB-" + ".".join(plan), " → ".join(
        ACTIONS[k].text.strip() or "空白" for k in plan), plan, "lab")
    case["plan"] = list(plan)
    return case


def signature(result):
    """Preserve the failing command, network mode and mismatched field paths."""
    if result["passed"]:
        return None
    expected, actual = result["expected"], result["actual"]
    keys = [key for key in expected if key != "state" and expected[key] != actual[key]]
    keys.extend("state." + key for key, value in expected["state"].items()
                if actual["state"].get(key) != value)
    return result["steps"][result["checked"] - 1]["request"], keys


def investigate(plan, fault):
    if fault and fault not in MUTANTS:
        raise ValueError("未知的故障开关")
    result = execute(scenario(plan), fault or None)
    target = signature(result)
    result["minimal"] = []
    if target is not None:
        prefix = plan[:result["checked"]]
        # Preserve the failing final operation; search in ascending cardinality.
        for size in range(len(prefix)):
            for subset in combinations(prefix[:-1], size):
                candidate = list(subset) + prefix[-1:]
                case = scenario(candidate)
                trial = execute(case, fault)
                if (trial["checked"] == len(candidate) and signature(trial) == target
                        and execute(case)["passed"]):
                    result["minimal"] = candidate
                    return result
    return result


def fingerprint(case):
    return json.dumps([s["request"] for s in case["steps"]], sort_keys=True)


def benchmark():
    legacy = generate_cases()
    pairs = [scenario(list(p)) for p in product(ACTIONS, repeat=2)]
    curated = extended_cases()
    unique = {fingerprint(c): c for c in [*legacy, *curated, *pairs]}
    for case in unique.values():
        if not execute(case)["passed"]:
            raise ValueError(f"基线失败 {case['id']}，终止归因")
    rows = []
    for fault in MUTANTS:
        hits = {key for key, case in unique.items() if not execute(case, fault)["passed"]}
        witnesses = [case["plan"] for case in pairs if fingerprint(case) in hits]
        rows.append(dict(fault=fault, legacy=sum(fingerprint(c) in hits for c in legacy),
                         pairs=len(witnesses), enhanced=len(hits),
                         witness=witnesses[0] if witnesses else []))
    return dict(rows=rows, total=len(unique), legacy_total=len(legacy), pairs_total=len(pairs),
                curated_total=len(curated))


def explore(depth):
    """Stream the Cartesian product with bounded working memory."""
    for index, seq in enumerate(product(ACTIONS, repeat=depth), 1):
        result = execute(scenario(list(seq)))
        if not result["passed"]:
            raise ValueError(f"正常设备与规则不一致 {seq}: {result['actual']}")
    return index


def main():
    parser = argparse.ArgumentParser(description="独立故障矩阵和状态序列探索")
    parser.add_argument("--depth", type=int, choices=[2, 3])
    parser.add_argument("--out", type=Path, default=Path("artifacts/benchmark.json"))
    args = parser.parse_args()
    data = benchmark()
    if args.depth:
        data["exploration"] = dict(depth=args.depth, passed=explore(args.depth))
        print("State exploration", data["exploration"])
    print("Injected fault          legacy    pairs    combined")
    for row in data["rows"]:
        print("{fault:22} {legacy:7} {pairs:8} {enhanced:10}".format(**row))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return int(any(not r["enhanced"] for r in data["rows"]))


if __name__ == "__main__":
    raise SystemExit(main())
