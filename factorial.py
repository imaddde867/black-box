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


def audit(events, result, config):
    """Reconstruct eligibility from releases. Never trust a saved summary flag."""
    from dataclasses import asdict

    from agents import NAMES, SEED, TIE
    from protocol import PLAN, Settings

    cfg = config or {}
    arm = cfg.get("four")
    expected = asdict(Settings(verify="explicit", scale=3))
    start = events[0] if events else {}
    releases = [e for e in events if e["kind"] == "release"]
    calls = [c for e in releases for c in e["calls"]]
    configured = (
        arm in ("A", "B", "C", "D")
        and start.get("settings") == expected == cfg.get("settings")
        and cfg.get("seed") == SEED
        and cfg.get("tie_seed") == TIE
        and cfg.get("reserve") == 256
        and cfg.get("sampling") == runtime.SAMPLING
        and list(map(tuple, cfg.get("plan", []))) == PLAN
    )
    if arm in ("A", "B"):
        configured &= (
            cfg.get("model") == runtime.MODEL
            and cfg.get("build") == "b11721-ff5a23376"
            and cfg.get("options") == parallel.OPTIONS
        )
    elif arm in ("C", "D"):
        import basalt

        configured &= basalt.configured(cfg)
    protocol_ok = (
        len(releases) == 7
        and [e["kind"] for e in events if e["kind"] != "result"]
        == ["start"] + ["begin", "release"] * 7
        and len(start.get("seeds", [])) == 8
        and [e.get("wave") for e in events if e["kind"] == "begin"] == list(range(7))
        and len(result.get("queries", [])) <= 24
    )
    accounting = bool(calls) and not result.get("unknown_bound", 1)
    mode = bool(calls)
    unresolved = recovered = invalid = abstain = 0
    failed = sum(
        bool(c.get("unknown")) or c.get("finish") not in ("stop", "length")
        for c in calls
    )
    for i, (release, (stage, tests, limit)) in enumerate(zip(releases, PLAN)):
        turns = release["turns"]
        batch = release["calls"]
        protocol_ok &= (
            release.get("wave") == i
            and release.get("stage") == stage
            and [t["who"] for t in turns] == NAMES
            and all(c.get("who") in NAMES for c in batch)
        )
        for t in turns:
            if t["who"] not in NAMES:
                continue
            attempts = [c for c in batch if c.get("who") == t["who"]]
            protocol_ok &= (
                1 <= len(attempts) <= 2
                and t.get("wave") == i
                and t.get("stage") == stage
                and len(t.get("rows", [])) <= tests
                and t.get("status") in ("valid", "abstain", "invalid")
            )
            remaining = limit * 3
            for j, c in enumerate(attempts):
                cap = 660 if stage == "vote" and not j else remaining
                configured &= (
                    c.get("seed")
                    == SEED + 100 * (i + 1) + NAMES.index(t["who"]) * 2 + j
                )
                protocol_ok &= (
                    c.get("attempt") == j
                    and c.get("wave") == i
                    and c.get("stage") == stage
                    and (j == 0 or bool(attempts[j - 1].get("error")))
                )
                tokens = c.get("tokens", 0)
                accounting &= (
                    remaining >= 96
                    and c.get("limit") == cap
                    and 0 < tokens <= cap
                    and c.get("inputs", 0) > 0
                    and c.get("inputs") == c.get("preflight")
                    and c.get("inputs", 0) + cap
                    <= (8192 if arm in ("C", "D") else 6144)
                )
                remaining -= tokens
                count = c.get("reasoning")
                mode &= c.get("mode_verified") is True and (
                    c.get("reasoning_est", 0) > 0
                ) == (arm in ("B", "D"))
                if count is not None:
                    mode &= (count > 0) == (arm in ("B", "D"))
                    accounting &= 0 <= count <= tokens
                elif arm in ("C", "D"):
                    accounting = False
            accounting &= t.get("tokens") == sum(
                c.get("tokens", 0) for c in attempts
            ) and t.get("inputs") == sum(c.get("inputs", 0) for c in attempts)
            if not attempts or attempts[-1].get("finish") != "stop":
                unresolved += 1
            else:
                rejected = bool(attempts[-1].get("error"))
                protocol_ok &= rejected == (t["status"] == "invalid")
                recovered += int(len(attempts) == 2 and not rejected)
            if stage == "vote":
                invalid += int(t["status"] == "invalid")
                abstain += int(t["status"] == "abstain")
    accounting &= result.get("generated") == sum(
        c.get("tokens", 0) for c in calls
    ) and result.get("inputs") == sum(c.get("inputs", 0) for c in calls)
    complete = (
        bool(calls)
        and not unresolved
        and not failed
        and len(releases) == 7
        and all(len(e["turns"]) == 4 for e in releases)
    )
    eligible = bool(configured and protocol_ok and mode and accounting and complete)
    return {
        "configuration_verified": configured,
        "mode_verified": mode,
        "accounting_verified": accounting,
        "successful_requests": sum(c.get("finish") == "stop" for c in calls),
        "requests_complete": complete,
        "infrastructure_failures": failed,
        "unresolved_requests": unresolved,
        "recovered_retries": recovered,
        "parser_rejections": sum(
            c.get("finish") == "stop"
            and c.get("mode_verified") is True
            and bool(c.get("error"))
            for c in calls
        ),
        "invalid_ballots": invalid,
        "explicit_abstentions": abstain,
        "protocol_complete": protocol_ok,
        "eligible": eligible,
        "verified": eligible,
        "scorable": eligible and result.get("accuracy") is not None,
    }


def diagnostics(events, result, config=None):
    releases = [e for e in events if e["kind"] == "release"]
    calls = [c for e in releases for c in e["calls"]]
    seconds = result["inference"]
    tokens = result["generated"]
    accuracy = result["accuracy"]
    return {
        **audit(events, result, config),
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


def archive_warning(events):
    """Report durable progress only. In-flight attempts have unknown usage."""
    if events and events[-1]["kind"] == "result" and "result" in events[-1]:
        return ""
    releases = [e for e in events if e["kind"] == "release"]
    tokens = sum(c["tokens"] for e in releases for c in e["calls"])
    state = "Failed" if events and events[-1]["kind"] == "failure" else "Incomplete"
    return (
        f"{state} archive | {len(releases)}/7 waves released | "
        f"{tokens} recorded generated tokens | final usage unknown | excluded from comparisons"
    )


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path

    from studio import load

    results = {}
    configs = []
    schedules = {}
    for path in map(Path, sys.argv[1:]):
        config = json.loads((path / "config.json").read_text())
        arm = config["four"]
        if arm in ("C", "D"):
            schedule = (tuple(config.get("ballot_room", [256, 256])),) + tuple(
                config["options"].get(k) for k in ("workers", "reserve", "granted")
            )
            if schedules.setdefault("basalt", schedule) != schedule:
                raise ValueError("Different Basalt scheduling or placement")
        events = load(path)
        if warning := archive_warning(events):
            raise ValueError(warning)
        r = events[-1]["result"]
        signature = [
            config[k] for k in ("settings", "seed", "tie_seed", "plan", "sampling")
        ]
        if (
            arm in results
            or not audit(events, r, config)["eligible"]
            or (configs and configs[0] != signature)
            or not path.name.startswith("exp4-" + arm + "-")
        ):
            raise ValueError("Expected distinct verified matched official runs")
        configs.append(signature)
        results[arm] = r
    print(json.dumps(compare(results), indent=2))
