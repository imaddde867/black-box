"""Experiment 004. Local runtime and post-disclosure analysis."""

import json
import sys
from dataclasses import asdict
from functools import partial
from pathlib import Path

import basalt
import parallel
import runtime
from agents import NAMES, SEED, TIE
from archive import load
from mathbox import INITIAL, SECRET, key, predict, score
from measure import common, diversity
from protocol import PLAN, Settings
from telemetry import intervals


def validate_task(truth, control):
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


def configuration_verified(cfg, start, releases):
    arm = cfg.get("four")
    expected = asdict(Settings(verify="explicit", scale=3))
    ok = (
        arm in ("A", "B", "C", "D")
        and start.get("settings") == expected == cfg.get("settings")
        and cfg.get("seed") == SEED
        and cfg.get("tie_seed") == TIE
        and cfg.get("reserve") == 256
        and cfg.get("sampling") == runtime.SAMPLING
        and list(map(tuple, cfg.get("plan", []))) == PLAN
    )
    if arm in ("A", "B"):
        ok &= (
            cfg.get("model") == runtime.MODEL
            and cfg.get("build") == "b11721-ff5a23376"
            and cfg.get("options") == parallel.OPTIONS
        )
    elif arm in ("C", "D"):
        ok &= basalt.configured(cfg)
    for wave, _, t, attempts in submissions(releases):
        for j, c in enumerate(attempts):
            ok &= (
                c.get("seed") == SEED + 100 * (wave + 1) + NAMES.index(t["who"]) * 2 + j
            )
    return ok


def submissions(releases):
    """Yield each scientist's turn with its wave, plan entry and generation attempts."""
    for wave, (release, plan) in enumerate(zip(releases, PLAN)):
        for t in release["turns"]:
            if t["who"] in NAMES:
                attempts = [c for c in release["calls"] if c.get("who") == t["who"]]
                yield wave, plan, t, attempts


def protocol_complete(events, start, releases, result):
    ok = (
        len(releases) == 7
        and [e["kind"] for e in events if e["kind"] != "result"]
        == ["start"] + ["begin", "release"] * 7
        and len(start.get("seeds", [])) == 8
        and [e.get("wave") for e in events if e["kind"] == "begin"] == list(range(7))
        and len(result.get("queries", [])) <= 24
    )
    for wave, (release, (stage, _, _)) in enumerate(zip(releases, PLAN)):
        ok &= (
            release.get("wave") == wave
            and release.get("stage") == stage
            and [t["who"] for t in release["turns"]] == NAMES
            and all(c.get("who") in NAMES for c in release["calls"])
        )
    for wave, (stage, tests, _), t, attempts in submissions(releases):
        ok &= (
            1 <= len(attempts) <= 2
            and t.get("wave") == wave
            and t.get("stage") == stage
            and len(t.get("rows", [])) <= tests
            and t.get("status") in ("valid", "abstain", "invalid")
        )
        for j, c in enumerate(attempts):
            ok &= (
                c.get("attempt") == j
                and c.get("wave") == wave
                and c.get("stage") == stage
                and (j == 0 or bool(attempts[j - 1].get("error")))
            )
        if finished(attempts):
            ok &= bool(attempts[-1].get("error")) == (t["status"] == "invalid")
    return ok


def mode_verified(arm, calls, releases):
    """Reasoning must be present in every B and D call and absent in A and C."""
    thinking = arm in ("B", "D")
    ok = bool(calls)
    for _, _, _, attempts in submissions(releases):
        for c in attempts:
            ok &= (
                c.get("mode_verified") is True
                and (c.get("reasoning_est", 0) > 0) == thinking
            )
            if c.get("reasoning") is not None:
                ok &= (c["reasoning"] > 0) == thinking
    return ok


def accounting_verified(arm, calls, releases, result):
    basalt_arm = arm in ("C", "D")
    context = 8192 if basalt_arm else 6144
    ok = bool(calls) and not result.get("unknown_bound", 1)
    for _, (stage, _, limit), t, attempts in submissions(releases):
        remaining = limit * 3
        for j, c in enumerate(attempts):
            cap = 660 if stage == "vote" and not j else remaining
            tokens = c.get("tokens", 0)
            ok &= (
                remaining >= 96
                and c.get("limit") == cap
                and 0 < tokens <= cap
                and c.get("inputs", 0) > 0
                and c.get("inputs") == c.get("preflight")
                and c.get("inputs", 0) + cap <= context
            )
            remaining -= tokens
            count = c.get("reasoning")
            if count is not None:
                ok &= 0 <= count <= tokens
            elif basalt_arm:
                ok = False
        ok &= totals_match(attempts, t.get("tokens"), t.get("inputs"))
    return ok & totals_match(calls, result.get("generated"), result.get("inputs"))


def totals_match(calls, tokens, inputs):
    return tokens == sum(c.get("tokens", 0) for c in calls) and inputs == sum(
        c.get("inputs", 0) for c in calls
    )


def finished(attempts):
    return bool(attempts) and attempts[-1].get("finish") == "stop"


def submission_counts(releases):
    unresolved = recovered = invalid = abstain = 0
    for _, (stage, _, _), t, attempts in submissions(releases):
        if not finished(attempts):
            unresolved += 1
        elif len(attempts) == 2 and not attempts[-1].get("error"):
            recovered += 1
        if stage == "vote":
            invalid += int(t["status"] == "invalid")
            abstain += int(t["status"] == "abstain")
    return unresolved, recovered, invalid, abstain


def audit(events, result, config):
    """Reconstruct eligibility from releases. Never trust a saved summary flag."""
    cfg = config or {}
    arm = cfg.get("four")
    start = events[0] if events else {}
    releases = [e for e in events if e["kind"] == "release"]
    calls = [c for e in releases for c in e["calls"]]
    configured = configuration_verified(cfg, start, releases)
    protocol_ok = protocol_complete(events, start, releases, result)
    mode = mode_verified(arm, calls, releases)
    accounting = accounting_verified(arm, calls, releases, result)
    unresolved, recovered, invalid, abstain = submission_counts(releases)
    failed = sum(
        bool(c.get("unknown")) or c.get("finish") not in ("stop", "length")
        for c in calls
    )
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


def load_matched(paths):
    """Load distinct eligible official runs that share one frozen configuration."""
    results = {}
    configs = []
    schedules = {}
    for path in map(Path, paths):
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
    return results


if __name__ == "__main__":
    print(json.dumps(compare(load_matched(sys.argv[1:])), indent=2))
