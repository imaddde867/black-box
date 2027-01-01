"""Observer-only measurements. No data here is used to construct prompts."""

from collections import Counter

from mathbox import key, predict, score
from measure import diversity
from visibility import conflict, latest_theory, rotate, visible_rows


def outcome(turn, item, known):
    """How a turn answered one counterexample that its author was shown."""
    if turn["status"] == "invalid":
        return "invalid"
    if turn["status"] == "abstain":
        return "explicit abstention"
    formula = turn["formula"]
    if not formula:
        return "no proposal"
    if key(formula) == key(item["formula"]):
        return "same contradicted expression"
    point = item["row"]
    if predict(formula, point[:3]) != point[3]:
        return "different, still fails point"
    if conflict(formula, known):
        return "point resolved, other conflict"
    return "fits all visible rows"


def annotate(turn, prior, known):
    """Add how the author reacted to feedback. Called after the barrier."""
    last = latest_theory(turn["who"], prior)
    formula = key(turn["formula"])
    turn["previous"] = last["formula"] if last else ""
    turn["note_only"] = bool(
        last and key(last["formula"]) == formula and last["note"] != turn["note"]
    )
    for x in turn["feedback"]:
        x["outcome"] = outcome(turn, x, known)
    turn["adopted"] = [
        x["source"]
        for x in turn["feedback"]
        if x["scope"] == "peer"
        and key(x["formula"]) == formula
        and key(turn["previous"]) != formula
    ]


def prior_evidence(turn, turns, seeds):
    """What the author had when writing: released turns, visible rows, own last theory."""
    prior = [u for u in turns if u["wave"] < turn["wave"]]
    return (
        prior,
        visible_rows(turn["who"], prior, seeds),
        latest_theory(turn["who"], prior),
    )


def feedback_effects(turns, seeds):
    """What followed each counterexample shown to a scientist."""
    outcomes = Counter()
    pairs, encounters = set(), set()
    retained, revisions = [], []
    for t in turns:
        _, known, previous = prior_evidence(t, turns, seeds)
        for x in t.get("feedback", []):
            label = outcome(t, x, known)
            outcomes[label] += 1
            pair = key(x["formula"]), tuple(x["row"][:3])
            pairs.add(pair)
            encounters.add((t["who"], pair))
            if previous and x["source"] == previous["id"] and t["formula"]:
                retained.append(not t["revision"])
                if t["revision"]:
                    revisions.append(label)
    fixed_all = revisions.count("fits all visible rows")
    fixed_point = fixed_all + revisions.count("point resolved, other conflict")
    feedback_turns = sum(bool(t.get("feedback")) for t in turns)
    return {
        "Feedback turns / input triples / symbolic pairs": f"{feedback_turns} / {len({p for _, p in pairs})} / {len(pairs)}",
        "Repeated recipient-pair exposures · retries collapsed": outcomes.total()
        - len(encounters),
        "Annotation outcomes · retries collapsed": str(dict(outcomes)),
        "Retained latest challenged own / evaluable turns": f"{sum(retained)}/{len(retained)}",
        "Revisions fixing point / fixing all / challenged revisions": f"{fixed_point} / {fixed_all} / {len(revisions)}",
    }


def contradicted_adoptions(turns, seeds):
    """New theories that match a visible peer formula the author's own rows refute."""
    adopted = []
    for t in turns:
        prior, known, previous = prior_evidence(t, turns, seeds)
        formula = key(t["formula"])
        if not t["formula"] or (previous and key(previous["formula"]) == formula):
            continue
        if not conflict(t["formula"], known):
            continue
        sources = [
            u["id"]
            for u in prior
            if u["who"] != t["who"]
            and t["who"] in u["audience"]
            and key(u["formula"]) == formula
        ]
        if sources:
            adopted.append((t["id"], sources))
    return adopted


def wave_agreement(turns):
    """Agreement after each wave from the proposals on, before the vote."""
    data = {}
    for w in range(2, 6):
        d = diversity({t["who"]: t["formula"] for t in turns if t["wave"] == w})
        released = rotate([t for t in turns if t["wave"] <= w])
        order = [t["id"] for t in released if t["wave"] == w]
        data[
            f"Wave {w + 1} · equal pairs / valid pairs · next prompt order before visibility filter"
        ] = f"{d['agree']}/{d['pairs']} · {order}"
    return data


def consensus_losses(result, pts, truth):
    """Scientists who became less accurate by joining a shared winning formula."""
    winner = key(result["formula"])
    people = result["individuals"]
    shared = sum(key(d["final"]) == winner for d in people.values()) > 1
    return [
        who
        for who, d in people.items()
        if shared
        and d["initial"]
        and d["final"]
        and key(d["final"]) == winner
        and score(d["initial"], truth, pts)["accuracy"]
        > score(d["final"], truth, pts)["accuracy"]
    ]


def science(events, pts, truth):
    """Report table on how the scientists influenced each other."""
    turns = [t for e in events for t in e.get("turns", [])]
    seeds = events[0]["seeds"]
    result = events[-1]["result"]
    winner = key(result["formula"])
    return {
        "Consensus": result["consensus"],
        "Tests used": len(result["queries"]),
        "First winning expression · event": next(
            (t["id"] for t in turns if t["formula"] and key(t["formula"]) == winner),
            "—",
        ),
        **wave_agreement(turns),
        "Lower accuracy after joining shared winner": str(
            consensus_losses(result, pts, truth)
        ),
        "Contradicted visible peer matches · new turn, sources": str(
            contradicted_adoptions(turns, seeds)
        ),
        "Distinct contradicted submissions": len(
            {key(t["formula"]) for t in turns if t["conflict"]}
        ),
        **feedback_effects(turns, seeds),
        "Final contradictions · no later opportunity": sum(
            bool(t["conflict"]) for t in turns if t["stage"] == "vote"
        ),
    }
