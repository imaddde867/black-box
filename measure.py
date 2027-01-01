"""Post-barrier scoring only. No evaluator state enters the prompt builder."""

import json
import random
from itertools import combinations, product
from pathlib import Path

from agents import NAMES, TIE
from mathbox import INITIAL, key, score, vote


def history(truth):
    for path in sorted(Path("runs").glob("agora-*/events.jsonl")):
        cfg = json.loads((path.parent / "config.json").read_text())
        if cfg["truth"] != truth or cfg["initial"] != list(map(list, INITIAL)):
            continue
        events = [json.loads(line) for line in path.read_text().splitlines()]
        if events and events[-1]["kind"] == "complete":
            return {
                "source": path.parent.name,
                "scores": [e["result"] for e in events if e["kind"] == "result"],
                "points": [
                    p for e in events if e["kind"] == "turn" for p in e["tests"]
                ],
            }
    return {"source": "", "scores": [], "points": []}


def common(seen):
    rng = random.Random(7731)
    inner = [p for p in product(range(-3, 4), repeat=3) if p not in seen]
    pts = rng.sample(inner, 64)
    while len(pts) < 128:
        p = tuple(rng.randint(-25, 25) for _ in range(3))
        if max(map(abs, p)) > 8 and p not in seen and p not in pts:
            pts.append(p)
    return pts


def diversity(ballots):
    keys = [key(f) for f in ballots.values() if key(f) is not None]
    pairs = list(combinations(keys, 2))
    return {
        "unique": len(set(keys)),
        "valid": len(keys),
        "pairs": len(pairs),
        "agree": sum(a == b for a, b in pairs),
    }


def compare_scores(old, peer, arm, formula, truth, pts):
    """Saved results rescored on the same held-out points. The new run comes last."""
    runs = [
        (r["mode"] + " · historical", r["accuracy"], r["formula"])
        for r in old["scores"]
    ]
    if peer:
        runs.append((peer["arm"] + " · saved", peer["accuracy"], peer["formula"]))
    runs.append((arm + " · new", None, formula))
    return [
        {"label": label, "original": original, "formula": f, **score(f, truth, pts)}
        for label, original, f in runs
    ]


def peer_matches(who, initial, final, turns, arm):
    """Visible peer turns that held the final formula before this scientist adopted it."""
    adoption = next(
        (
            t
            for t in turns
            if t["who"] == who
            and t["stage"] in ("discussion", "vote")
            and key(t["formula"]) == key(final) is not None
        ),
        None,
    )
    if not adoption or key(initial) == key(final):
        return []
    # Arm D releases a wave at once, so only earlier waves could have been read.
    order = "wave" if arm == "D" else "id"
    return [
        t["id"]
        for t in turns
        if t["who"] != who
        and t[order] < adoption[order]
        and t["stage"] != "vote"
        and who in t["audience"]
        and key(t["formula"]) == key(final)
    ]


def individual(who, initial, final, turns, calls, arm, truth, pts):
    """How one scientist moved between the preliminary proposal and the ballot."""
    first, last = score(initial, truth, pts), score(final, truth, pts)
    change = "unscored"
    if None not in (first["accuracy"], last["accuracy"]):
        gain = last["accuracy"] - first["accuracy"]
        change = "improved" if gain > 0 else "declined" if gain < 0 else "level"
    own = [c for c in calls if c["who"] == who]
    return {
        "initial": initial,
        "final": final,
        "first": first,
        "last": last,
        "change": change,
        "peer_matches": peer_matches(who, initial, final, turns, arm),
        "changed": key(initial) != key(final) if initial and final else None,
        "lost": first["exact"] and not last["exact"] and bool(final),
        "gained": last["exact"] and not first["exact"] and bool(initial),
        "tps": sum(c["tokens"] for c in own)
        / max(0.001, sum(c["seconds"] for c in own)),
    }


def summarize(turns, calls, old, truth, arm, elapsed, inference, peer=None):
    """The result record: group vote, individual changes and communication totals."""
    queries = [tuple(r[:3]) for t in turns for r in t["rows"]]
    seen = set(INITIAL + queries + list(map(tuple, old["points"])))
    if peer:
        seen.update(map(tuple, peer["queries"]))
    pts = common(seen)

    def slate(stage):
        return {t["who"]: t["formula"] for t in turns if t["stage"] == stage}

    before, after = slate("proposal"), slate("vote")
    winner, agreement = vote(after, TIE)
    stats = diversity(after)
    if stats["valid"] == 1:
        agreement = "Sole valid ballot"
    rows = compare_scores(old, peer, arm, winner, truth, pts)
    individuals = {
        who: individual(who, before[who], after[who], turns, calls, arm, truth, pts)
        for who in NAMES
    }
    ballots = [t for t in turns if t["stage"] == "vote"]
    discussion = [t for t in turns if t["stage"] == "discussion" and t["note"]]
    consensus = stats["valid"] == 4 and stats["unique"] == 1
    generated = sum(c["tokens"] for c in calls)
    return {
        "arm": arm,
        "truth": truth,
        "tests": pts,
        "queries": queries,
        "formula": winner,
        "agreement": agreement,
        "consensus": ("correct" if key(winner) == key(truth) else "incorrect")
        if consensus
        else "none",
        "novel": bool(winner)
        and all(
            key(t["formula"]) != key(winner) for t in turns if t["stage"] != "vote"
        ),
        "new_since_disclosure": bool(winner)
        and key(winner) not in map(key, before.values()),
        "accuracy": rows[-1]["accuracy"],
        "comparison": rows,
        "individuals": individuals,
        "initial": diversity(before),
        "final": stats,
        "unique_queries": len(set(queries)),
        "redundant": len(queries) - len(set(queries) - set(INITIAL)),
        "duplicate_notes": sum(bool(t["repeat"]) for t in discussion),
        "discussion_notes": len(discussion),
        "revisions": [t["id"] for t in turns if t["revision"]],
        "contradictions": [t["id"] for t in turns if t["conflict"]],
        "suspect_claims": [t["id"] for t in turns if t["suspect"]],
        "invalid": [t["who"] for t in ballots if t["status"] == "invalid"],
        "abstentions": [t["who"] for t in ballots if t["status"] == "abstain"],
        "communication_chars": sum(len(t["note"]) for t in discussion),
        "generated": generated,
        "inputs": sum(c["inputs"] for c in calls),
        "discussion_inputs": sum(
            c["inputs"] for c in calls if c["stage"] == "discussion"
        ),
        "discussion_outputs": sum(
            c["tokens"] for c in calls if c["stage"] == "discussion"
        ),
        "wall": elapsed,
        "inference": inference,
        "tps": generated / max(0.001, inference),
    }
