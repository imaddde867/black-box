"""Experiment 004. Local runtime and post-disclosure analysis."""

from functools import partial

import parallel
import runtime
from mathbox import INITIAL, SECRET, key, predict, score
from measure import common, diversity
from telemetry import intervals


def validate_task(truth, control):
    from pathlib import Path

    from studio import load

    if control:
        if key(truth) == key(SECRET):
            raise ValueError("Control matches private task")
        return
    seeds = [[*point, predict(truth, point)] for point in INITIAL]
    for report in Path("runs").glob("exp3-D-*/report.md"):
        events = load(report.parent)
        result = events[-1].get("result", {})
        if (
            result.get("truth") == truth
            and events[0]["seeds"] == seeds
            and events[0]["settings"]["verify"] == "explicit"
            and result["generated"] == 3117
            and result["inputs"] == 30819
            and round(result["inference"], 3) == 37.546
            and len(result["revisions"]) == 11
            and len(result["contradictions"]) == 19
            and result["final"]["unique"] == 2
            and result["final"]["valid"] == 4
            and result["accuracy"] == 0.0390625
            and result["comparison"][-1]["mae"] == 195.59375
        ):
            return
    raise ValueError("Missing or mismatched private Experiment 003 baseline")


def engine(thinking):
    return partial(
        runtime.generate,
        endpoint=parallel.URL,
        model=parallel.MODEL,
        timeout=180,
        thinking=thinking,
    )


def diagnostics(events, result):
    releases = [e for e in events if e["kind"] == "release"]
    calls = [c for e in releases for c in e["calls"]]
    seconds = result["inference"]
    tokens = result["generated"]
    accuracy = result["accuracy"]
    ok = all(c.get("mode_verified") and c["inputs"] == c["preflight"] for c in calls)
    return {
        "verified": len(releases) == 7
        and len(calls) >= 28
        and ok
        and not result["unknown_bound"],
        "reasoning_est": sum(c.get("reasoning_est", 0) for c in calls),
        "visible_est": sum(c.get("visible_est", 0) for c in calls),
        "reasoning_reported": sum(c["reasoning"] for c in calls)
        if all(c.get("reasoning") is not None for c in calls)
        else None,
        "truncated": sum(c.get("finish") == "length" for c in calls),
        "accuracy_per_1k": accuracy * 1000 / tokens
        if tokens and accuracy is not None
        else None,
        "accuracy_per_minute": accuracy * 60 / seconds
        if seconds and accuracy is not None
        else None,
        "waves": [
            dict(
                wave=e["wave"],
                seconds=e["inference"] - (releases[i - 1]["inference"] if i else 0),
                diversity=diversity({t["who"]: t["formula"] for t in e["turns"]}),
                **intervals(e["calls"]),
            )
            for i, e in enumerate(releases)
        ],
    }


def compare(results):
    if len({r["truth"] for r in results.values()}) != 1:
        raise ValueError("Different tasks")
    seen = set(INITIAL)
    for result in results.values():
        seen.update(map(tuple, result["queries"]))
    pts = common(seen)
    rows = {}
    for arm, r in results.items():

        def evaluate(f, r=r):
            return score(f, r["truth"], pts)

        rows[arm] = {
            "original": r["comparison"][-1],
            "common": evaluate(r["formula"]),
            "individuals": {
                who: [evaluate(person["initial"]), evaluate(person["final"])]
                for who, person in r["individuals"].items()
            },
        }
    contrasts = {}
    for metric in ("accuracy", "mae", "exact"):
        v = {k: x["common"][metric] for k, x in rows.items()}

        def delta(a, b, v=v):
            return (
                v[a] - v[b] if v.get(a) is not None and v.get(b) is not None else None
            )

        d = {a + "-" + b: delta(a, b) for a, b in ("BA", "DC", "CA", "DB")}
        if d["B-A"] is not None and d["D-C"] is not None:
            d["interaction"] = d["D-C"] - d["B-A"]
        contrasts[metric] = d
    return {"points": pts, "arms": rows, "contrasts": contrasts}


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path

    from studio import load

    results = {}
    configs = []
    for path in map(Path, sys.argv[1:]):
        config = json.loads((path / "config.json").read_text())
        arm = config["four"]
        r = load(path)[-1]["result"]
        signature = [
            config[k] for k in ("settings", "seed", "tie_seed", "plan", "sampling")
        ]
        if (
            arm in results
            or not r["campaign"]["verified"]
            or (configs and configs[0] != signature)
            or not path.name.startswith("exp4-" + arm + "-")
        ):
            raise ValueError("Expected distinct verified matched official runs")
        configs.append(signature)
        results[arm] = r
    print(json.dumps(compare(results), indent=2))
