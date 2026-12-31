"""Paired experiment: vary only the oracle, using the same cases and faults."""
from copy import deepcopy

from .cases import generate_cases
from .runner import campaign


def compare(cases):
    rows = {}
    for label, fields in (("status", ("status",)), ("status+attempts", ("status", "attempts")),
                          ("full", ("status", "attempts", "state"))):
        suite = deepcopy(cases)
        for case in suite:
            for step in case["steps"]:
                step["expect"] = {key: step["expect"][key] for key in fields}
        data = campaign(suite)
        if not all(r["passed"] for r in data["runs"][0]["results"]):
            raise ValueError("基线存在失败，无法归因")
        rows[label] = {fault: len(ids) for fault, ids in data["kills"].items()}
    return rows


if __name__ == "__main__":
    matrix = compare(generate_cases())
    print("oracle".ljust(19), *(key.rjust(17) for key in matrix["full"]), "  detected")
    for name, row in matrix.items():
        print(name.ljust(19), *(str(n).rjust(17) for n in row.values()),
              f"  {sum(n > 0 for n in row.values())}/{len(row)}")
