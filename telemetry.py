"""Passive measurements over released events. All times in seconds."""

import itertools
from collections import Counter

from mathbox import key, score


def intervals(calls):
    """How long calls streamed at the same time, from first to last content arrival."""
    spans = [
        (c["offset"] + c["first"], c["offset"] + c["last"])
        for c in calls
        if c.get("last")
    ]
    edges = sorted({x for pair in spans for x in pair})
    durations = Counter()  # seconds spent at each number of parallel streams
    for a, b in itertools.pairwise(edges):
        durations[sum(x <= a and b <= y for x, y in spans)] += b - a
    window = sum(durations.values())
    return {
        "peak": max(durations, default=0),
        "four": durations[4],
        "window": window,
        "percent": 100 * durations[4] / window if window else 0,
    }


def cell(value):
    if value is None:
        return "—"
    return f"{value:.3f}" if isinstance(value, float) else str(value)


def call_row(call, release):
    """One attempt in the timeline. Only a scientist's last attempt waits at the barrier."""
    start, end = call["offset"], call["offset"] + call["seconds"]
    first, last = call.get("first"), call.get("last")
    timings = call.get("timings") or {}
    retried = any(
        c["who"] == call["who"] and c["attempt"] > call["attempt"]
        for c in release["calls"]
    )
    fields = [
        release["wave"] + 1,
        call["who"] + "." + str(call["attempt"] + 1),
        start,
        start + first if last else None,
        start + last if last else None,
        end,
        last - first if last else None,
        first,
        timings.get("prompt_ms", 0) / 1000 if timings else None,
        timings.get("predicted_ms", 0) / 1000 if timings else None,
        timings.get("predicted_per_second"),
        call["inputs"] + call["tokens"] if timings else None,
        None if retried else max(0, release["at"] - end),
        f"{call['tokens']}/{call['limit']} · {call.get('finish') or '—'} · {call.get('error', 'accepted')}",
    ]
    return "|" + "|".join(map(cell, fields)) + "|"


def timeline(events):
    releases = [e for e in events if e["kind"] == "release"]
    lines = [
        "## Execution timeline",
        "",
        "Seconds from launch. First and last are streamed content arrivals. Wait runs from final completion to release. PP and decode are overlapping server seconds. Context includes output.",
        "",
        "|Wave|Agent.try|Start|First|Last|End|Span|TTFT|PP|Decode|tok/s|Context tokens|Wait|Outcome|",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    lines += [call_row(c, e) for e in releases for c in e["calls"]]
    lines += [
        "",
        "|Wave|Peak streams|Four-way s|Window s|Four-way %|First attempts only %|",
        "|---|---|---|---|---|---|",
    ]
    for e in releases:
        d = intervals(e["calls"])
        first = intervals([c for c in e["calls"] if not c["attempt"]])
        lines.append(
            f"|{e['wave'] + 1}|{d['peak']}|{d['four']:.3f}|{d['window']:.3f}|{d['percent']:.1f}|{first['percent']:.1f}|"
        )
    return lines


def response(turn, item, contradicted):
    """What a scientist submitted next after seeing one counterexample."""
    if turn["status"] == "invalid":
        return "invalid response"
    if turn["status"] == "abstain":
        return "abstained"
    if not turn["formula"]:
        return "no expression"
    if key(turn["formula"]) == key(item["formula"]):
        return "retained despite contradiction"
    return (
        "different · contradicted" if contradicted else "different · fits visible data"
    )


def repeats_own_contradiction(turn, turns):
    """Whether the author had already submitted this formula and seen it fail."""
    return any(
        u["who"] == turn["who"]
        and u["conflict"]
        and key(u["formula"]) == key(turn["formula"])
        and u["id"] < turn["id"]
        for u in turns
    )


def metrics(events, pts, truth):
    """Report table for one run, rescored on the given held-out points."""
    r = events[-1]["result"]
    calls = [c for e in events for c in e.get("calls", [])]
    turns = [t for e in events for t in e.get("turns", [])]
    exposures = [x for t in turns for x in t.get("feedback", [])]
    spans = [intervals(e["calls"]) for e in events if e["kind"] == "release"]
    samples = [e["gpu"] for e in events] + [r.get("sample_peak", {})]
    data = {
        "Original accuracy / MAE": f"{r['accuracy']} / {r['comparison'][-1]['mae']}"
    }
    for name, d in {
        "Group": {"initial": "", "final": r["formula"]},
        **r["individuals"],
    }.items():
        a, b = [score(d[k], truth, pts) for k in ("initial", "final")]
        data[name + " · common accuracy / final MAE / exact"] = (
            f"{a['accuracy']} → {b['accuracy']} / {b['mae']} / {b['exact']}"
            if name != "Group"
            else f"{b['accuracy']} / {b['mae']} / {b['exact']}"
        )
    data.update(
        {
            "Distinct preliminary → final": f"{r['initial']['unique']} → {r['final']['unique']}",
            "Valid ballots": r["final"]["valid"],
            "Contradicted submissions": len(r["contradictions"]),
            "Possible unsupported claims (heuristic)": len(r["suspect_claims"]),
            "Symbolic revisions": len(r["revisions"]),
            "Distinct queries / redundant incl. seeds": f"{r['unique_queries']} / {r['redundant']}",
            "Counterexample annotations · completed requests": sum(
                len(c.get("feedback", [])) for c in calls if not c.get("unknown")
            ),
            "Source-turn exposures · retries collapsed": len(exposures),
            "Previously contradicted own formula repeated": sum(
                repeats_own_contradiction(t, turns) for t in turns
            ),
            "Accepted / rejected attempts": f"{sum('error' not in c for c in calls)} / {sum('error' in c for c in calls)}",
            "Generated / input": f"{r['generated']} / {r['inputs']}",
            "Four streams · seconds / summed windows": f"{sum(d['four'] for d in spans):.3f} / {sum(d['window'] for d in spans):.3f}",
            "Inference / wall s": f"{r['inference']:.3f} / {r['wall']:.3f}",
            "GPU % / VRAM MiB / RAM GiB · sampled peaks": " / ".join(
                str(max((s[k] for s in samples if k in s), default="—"))
                for k in ("load", "vram", "ram")
            ),
        }
    )
    for scope in ("own", "peer"):
        counts = Counter(x["response"] for x in exposures if x["scope"] == scope)
        data[scope + " · next submission per annotation"] = (
            ", ".join(f"{k} ×{v}" for k, v in counts.items()) or "—"
        )
    return data


def comparison(events, baseline=None):
    r = events[-1]["result"]
    now = metrics(events, r["tests"], r["truth"])
    prior = metrics(baseline, r["tests"], r["truth"]) if baseline else {}
    return [[k, prior.get(k, "—"), v] for k, v in now.items()]
