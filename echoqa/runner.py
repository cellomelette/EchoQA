"""Run isolated scenarios and measure fault detection independently of labels."""
from .device import Device, FAULTS


def execute(case, fault=None):
    device = Device(fault=fault)
    trace = []
    for index, step in enumerate(case["steps"], 1):
        response = device.send(**step["request"])
        expected = step["expect"]
        actual = {key: response.get(key) for key in expected}
        trace.append({"step": index, "events": response["trace"], "observed": actual})
        if actual != expected:
            break
    return {**case, "passed": actual == expected, "actual": actual,
            "expected": expected, "trace": trace, "checked": index}


def run(cases, profile, fault=None):
    return {"profile": profile, "results": [execute(c, fault) for c in cases]}


def failures(run_data):
    return {r["id"] for r in run_data["results"] if not r["passed"]}


def campaign(cases, mutants=None):
    ids = {c["id"] for c in cases}
    if not ids or len(ids) != len(cases):
        raise ValueError("用例不能为空，ID 必须唯一")
    baseline = run(cases, "baseline")
    faulty = run(cases, "faulty", "all")
    # Only a test that passes on the reference can kill a mutant.
    singles = {}
    good = ids - failures(baseline)
    for name in (mutants or FAULTS):
        singles[name] = [r for r in run(cases, name, name)["results"]
                         if not r["passed"] and r["id"] in good]
    kills = {name: sorted(r["id"] for r in rows) for name, rows in singles.items()}
    observed = failures(faulty) - failures(baseline)
    fixed = run(cases, "fixed")
    clean = not failures(baseline) and not failures(fixed)
    return {"runs": [baseline, faulty, fixed], "kills": kills, "singles": singles,
            "verified": clean and bool(observed) and all(kills.values()),
            "requirements": sorted({c["requirement"] for c in cases})}
