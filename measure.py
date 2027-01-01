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
                "points": [p for e in events if e["kind"] == "turn" for p in e["tests"]],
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


def summarize(turns, calls, old, truth, arm, elapsed, inference, peer=None):
    queries = [tuple(r[:3]) for t in turns for r in t["rows"]]
    seen = set(INITIAL + queries + list(map(tuple, old["points"])))
    if peer:
        seen.update(map(tuple, peer["queries"]))
    pts = common(seen)

    def slate(stage):
        return {t["who"]: t["formula"] for t in turns if t["stage"] == stage}

    before, after = slate("proposal"), slate("vote")
    f, agreement = vote(after, TIE)
    stats = diversity(after)
    if stats["valid"] == 1:
        agreement = "Sole valid ballot"
    rows = []
    for r in old["scores"]:
        rows.append(
            dict(
                label=r["mode"] + " · historical",
                original=r["accuracy"],
                formula=r["formula"],
                **score(r["formula"], truth, pts),
            )
        )
    if peer:
        rows.append(
            dict(
                label=peer["arm"] + " · saved",
                original=peer["accuracy"],
                formula=peer["formula"],
                **score(peer["formula"], truth, pts),
            )
        )
    rows.append(dict(label=arm + " · new", original=None, formula=f, **score(f, truth, pts)))
    individuals = {}
    for who in NAMES:
        a, b = before[who], after[who]
        first, last = score(a, truth, pts), score(b, truth, pts)
        changes = "unscored"
        if None not in (first["accuracy"], last["accuracy"]):
            d = last["accuracy"] - first["accuracy"]
            changes = "improved" if d > 0 else "declined" if d < 0 else "level"
        own = [c for c in calls if c["who"] == who]
        adoption = next(
            (
                t
                for t in turns
                if t["who"] == who
                and t["stage"] in ("discussion", "vote")
                and key(t["formula"]) == key(b) is not None
            ),
            None,
        )
        matches = [
            t["id"]
            for t in turns
            if t["who"] != who
            and adoption
            and (t["wave"] < adoption["wave"] if arm == "D" else t["id"] < adoption["id"])
            and t["stage"] != "vote"
            and who in t["audience"]
            and key(t["formula"]) == key(b) is not None
            and key(a) != key(b)
        ]
        individuals[who] = {
            "initial": a,
            "final": b,
            "first": first,
            "last": last,
            "change": changes,
            "peer_matches": matches,
            "changed": key(a) != key(b) if a and b else None,
            "lost": first["exact"] and not last["exact"] and bool(b),
            "gained": last["exact"] and not first["exact"] and bool(a),
            "tps": sum(c["tokens"] for c in own) / max(0.001, sum(c["seconds"] for c in own)),
        }
    discussion = [t for t in turns if t["stage"] == "discussion" and t["note"]]
    consensus = stats["valid"] == 4 and stats["unique"] == 1
    generated = sum(c["tokens"] for c in calls)
    return {
        "arm": arm,
        "truth": truth,
        "tests": pts,
        "queries": queries,
        "formula": f,
        "agreement": agreement,
        "consensus": ("correct" if key(f) == key(truth) else "incorrect") if consensus else "none",
        "novel": bool(f)
        and all(key(t["formula"]) != key(f) for t in turns if t["stage"] != "vote"),
        "new_since_disclosure": bool(f) and key(f) not in map(key, before.values()),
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
        "invalid": [t["who"] for t in turns if t["stage"] == "vote" and t["status"] == "invalid"],
        "abstentions": [
            t["who"] for t in turns if t["stage"] == "vote" and t["status"] == "abstain"
        ],
        "communication_chars": sum(len(t["note"]) for t in discussion),
        "generated": generated,
        "inputs": sum(c["inputs"] for c in calls),
        "discussion_inputs": sum(c["inputs"] for c in calls if c["stage"] == "discussion"),
        "discussion_outputs": sum(c["tokens"] for c in calls if c["stage"] == "discussion"),
        "wall": elapsed,
        "inference": inference,
        "tps": generated / max(0.001, inference),
    }
