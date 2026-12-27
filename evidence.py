"""Observer-only measurements. No data here is used to construct prompts."""

from collections import Counter

from mathbox import key, predict, score
from measure import diversity


def outcome(t, x, known):
    if t["status"] == "invalid":
        return "invalid"
    if t["status"] == "abstain":
        return "explicit abstention"
    f = t["formula"]
    if not f:
        return "no proposal"
    if key(f) == key(x["formula"]):
        return "same contradicted expression"
    p = x["row"]
    if predict(f, p[:3]) != p[3]:
        return "different, still fails point"
    if any(predict(f, r[:3]) != r[3] for r in known):
        return "point resolved, other conflict"
    return "fits all visible rows"


def annotate(t, prior, known):
    who = t["who"]
    last = next((u for u in reversed(prior) if u["who"] == who and u["formula"]), None)
    t["previous"] = last["formula"] if last else ""
    t["note_only"] = bool(
        last and key(last["formula"]) == key(t["formula"]) and last["note"] != t["note"]
    )
    for x in t["feedback"]:
        x["outcome"] = outcome(t, x, known)
    t["adopted"] = [
        x["source"]
        for x in t["feedback"]
        if x["scope"] == "peer"
        and key(x["formula"]) == key(t["formula"])
        and key(t["previous"]) != key(t["formula"])
    ]


def science(events, pts, truth):
    from protocol import Settings, evidence, ordered

    turns = [t for e in events for t in e.get("turns", [])]
    result = events[-1]["result"]
    pairs = set()
    counts = Counter()
    encounters = set()
    revisions = []
    retained = []
    data = {
        "Consensus": result["consensus"],
        "Tests used": len(result["queries"]),
        "First winning expression · event": next(
            (
                t["id"]
                for t in turns
                if t["formula"] and key(t["formula"]) == key(result["formula"])
            ),
            "—",
        ),
    }
    adopted = []
    feedback_turns = 0
    for t in turns:
        prior = [u for u in turns if u["wave"] < t["wave"]]
        known = evidence(t["who"], prior, events[0]["seeds"])
        feedback = t.get("feedback", [])
        feedback_turns += bool(feedback)
        previous = next(
            (u for u in reversed(prior) if u["who"] == t["who"] and u["formula"]), None
        )
        for x in feedback:
            label = outcome(t, x, known)
            counts[label] += 1
            pair = key(x["formula"]), tuple(x["row"][:3])
            pairs.add(pair)
            encounters.add((t["who"], pair))
            if previous and x["source"] == previous["id"] and t["formula"]:
                retained.append(not t["revision"])
                if t["revision"]:
                    revisions.append(label)
        if t["formula"] and (
            not previous or key(previous["formula"]) != key(t["formula"])
        ):
            matches = [
                u["id"]
                for u in prior
                if u["who"] != t["who"]
                and t["who"] in u["audience"]
                and key(u["formula"]) == key(t["formula"])
                and any(predict(t["formula"], r[:3]) != r[3] for r in known)
            ]
            if matches:
                adopted.append((t["id"], matches))
    for w in range(2, 6):
        group = [t for t in turns if t["wave"] == w]
        d = diversity({t["who"]: t["formula"] for t in group})
        order = [
            t["id"]
            for t in ordered([t for t in turns if t["wave"] <= w], Settings())
            if t["wave"] == w
        ]
        data[
            f"Wave {w + 1} · equal pairs / valid pairs · next prompt order before visibility filter"
        ] = f"{d['agree']}/{d['pairs']} · {order}"
    shared = key(result["formula"])
    losses = [
        a
        for a, d in result["individuals"].items()
        if d["initial"]
        and d["final"]
        and key(d["final"]) == shared
        and sum(key(u["final"]) == shared for u in result["individuals"].values()) > 1
        and score(d["initial"], truth, pts)["accuracy"]
        > score(d["final"], truth, pts)["accuracy"]
    ]
    data.update(
        {
            "Lower accuracy after joining shared winner": str(losses),
            "Contradicted visible peer matches · new turn, sources": str(adopted),
            "Distinct contradicted submissions": len(
                {key(t["formula"]) for t in turns if t["conflict"]}
            ),
            "Feedback turns / input triples / symbolic pairs": f"{feedback_turns} / {len({p for _, p in pairs})} / {len(pairs)}",
            "Repeated recipient-pair exposures · retries collapsed": sum(
                counts.values()
            )
            - len(encounters),
            "Annotation outcomes · retries collapsed": str(dict(counts)),
            "Retained latest challenged own / evaluable turns": f"{sum(retained)}/{len(retained)}",
            "Revisions fixing point / fixing all / challenged revisions": f"{sum(x in ('point resolved, other conflict', 'fits all visible rows') for x in revisions)} / {revisions.count('fits all visible rows')} / {len(revisions)}",
            "Final contradictions · no later opportunity": sum(
                bool(t["conflict"]) for t in turns if t["stage"] == "vote"
            ),
        }
    )
    return data
