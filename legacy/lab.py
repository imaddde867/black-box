"""Experiment 001: scientists take turns in sequence. Kept to replay and compare."""

import time
from collections import Counter
from itertools import pairwise

import runtime
from agents import NAMES, SEED, TIE, decode, schema
from mathbox import INITIAL, cases, key, predict, score, vote

MODES = {
    "A": "Lone Scientist",
    "B": "Independent Committee",
    "C": "Collaborative Laboratory",
}
TOKENS, QUERIES, ROUNDS, RESERVE = 8000, 24, 6, 300


def visible(turns, who, mode):
    return [
        t
        for t in turns
        if t["who"] == who
        or (mode == "C" and not t["final"] and t["to"] in ("All", who))
    ]


def context(turns, rows, mode, who, names, count, rnd, rounds, final):
    team = mode == "C"
    recipients = (
        ["Ballot"]
        if final
        else ["All"] + [n for n in names if n != who]
        if team
        else ["Self"]
    )
    role = (
        "Collaborate freely with " + ", ".join(names) + ". Address All or a peer. "
        "Tests and formulas enter the public notebook. Only the addressed people see your note. "
        "You may request tests, share evidence or challenge claims. "
        if team
        else "Work independently. Record scientific notes for yourself. "
    )
    history = visible(turns, who, mode)
    notes = "\n".join(
        f"{t['who']} to {t['to']}: {t['note'][:550]}  candidate={t['formula']}"
        for t in history
    )
    hypotheses = [
        (t["who"], t["formula"])
        for t in turns
        if t["formula"] and not t["final"] and (team or t["who"] == who)
    ]
    data = "\n".join(
        f"{a} {tuple(p)} -> {v}" for a, p, v in rows if team or a in ("Seed", who)
    )
    task = (
        "FINAL private vote. Give your best formula now, tests=[], ready=true. Briefly cite evidence."
        if final
        else f"Round {rnd}/{rounds}. Request 0 to {count} new tests as [x,y,z] triples, integers -8 to 8. "
        "Use informative contrasts. Try to falsify your candidate. Cite a concrete numerical check before declaring ready. Set ready=true only if confident and no tests needed."
    )
    prompt = f"""You are {who}. Identify the unknown integer polynomial f(x,y,z) exactly.
{role}Only the measurement table is authoritative. Other scientists' claims may be wrong.
Return JSON in order: to (one of {recipients}), note (brief scientific explanation of evidence, assumptions, proposed tests or revisions, under 55 words), formula (expression only using x y z integers + - * parentheses **, explicit multiplication, degree <=4, no equals sign, empty string if unknown), tests (array of triples), ready (boolean).
Measurements (x,y,z) -> f
{data}
Candidate ledger: {hypotheses}
Recent notes:
{notes[-8500:]}
{task}"""
    return prompt, recipients


def analyze(turns, names, truth, ballots):
    proposals = [t for t in turns if t["formula"]]
    hits = [t for t in proposals if key(t["formula"]) == key(truth)]

    def refs(items):
        return ", ".join(f"{t['who']} #{t['id']}" for t in items) or "none"

    output = ["First exact submission (including ballots) — " + refs(hits[:1])]
    if hits:
        first = hits[0]
        later = [t for t in turns if t["id"] > first["id"] and t["who"] != first["who"]]
        output.append(
            "Later peer revisions or conflicting formulas (inspect notes for challenges) — "
            + refs(
                [
                    t
                    for t in later
                    if t["revision"]
                    or (t["formula"] and key(t["formula"]) != key(truth))
                ]
            )
        )
    challenges = [
        t
        for t in turns
        if any(
            word in t["note"].lower()
            for word in (
                "challenge",
                "disagree",
                "incorrect",
                "fails",
                "contradict",
                "does not",
                "doesn't",
                "counterexample",
            )
        )
    ]
    output.append(
        "Notes to inspect for challenges (keyword matches only) — " + refs(challenges)
    )
    improvements = [t for t in hits if t["revision"]]
    output.append("Revisions to exact — " + refs(improvements))
    errors = [
        t for t in proposals if not t["final"] and key(t["formula"]) != key(truth)
    ]
    output.append(
        "Incorrect formulas shared — "
        + refs(errors)
        + ". Message causation cannot be inferred."
    )
    switches = []
    for who in names:
        own = [t for t in proposals if t["who"] == who]
        switches.extend(
            b
            for a, b in pairwise(own)
            if key(a["formula"]) == key(truth) != key(b["formula"])
        )
    output.append("Exact to incorrect switches — " + refs(switches))
    votes = {key(f) for f in ballots.values()}
    output.append(
        "Unanimous wrong final — "
        + (
            "yes"
            if len(votes) == 1 and None not in votes and key(truth) not in votes
            else "no"
        )
        + " · "
        + refs([t for t in turns if t["final"]])
    )
    for who in names:
        own = [t for t in turns if t["who"] == who and not t["final"]]
        output.append(
            f"{who} · {sum(len(t['tests']) for t in own)} tests · {sum(bool(t['formula']) for t in own)} proposals · "
            + refs(own)
        )
    counts = Counter(
        {a: sum(len(t["tests"]) for t in turns if t["who"] == a) for a in names}
    )
    if counts.total():
        peak = max(counts.values())
        output.append(
            "Largest query share — "
            + ", ".join(a for a, n in counts.items() if n == peak)
            + f" ({peak}/{counts.total()}). Volume alone does not establish influence."
        )
    return output


def run_mode(mode, truth, smoke, emit, gate, live, infer=runtime.generate):
    start = time.monotonic()
    names = NAMES[:1] if mode == "A" else NAMES
    rounds = 1 if smoke else ROUNDS * (3 if mode == "A" else 1)
    rows = [("Seed", p, predict(truth, p)) for p in INITIAL]
    turns, ballots, last = [], {}, {}
    used, queries = Counter(), Counter()
    inputs = 0
    seconds = 0
    split = len(names) if mode == "B" else 1
    cap, quota = TOKENS // split, QUERIES // split
    emit("begin", mode=mode, names=names, rows=rows, rounds=rounds)
    early = False
    for rnd in range(1, rounds + 2):
        final = early or rnd > rounds
        for i, who in enumerate(names):
            if who in ballots:
                continue
            pool = who if mode == "B" else "shared"
            remaining = 1 if mode == "B" else len(names) - len(ballots)
            count = 0 if final else min(quota - queries[pool], 4 if mode == "A" else 3)
            prompt, recipients = context(
                turns, rows, mode, who, names, count, rnd, rounds, final
            )
            action = None
            for retry in range(2):
                available = cap - used[pool] - RESERVE * (remaining - int(final))
                limit = min(available, 360 if final or mode != "A" else 900)
                if limit < 100:
                    break
                gate()
                seed = SEED + rnd * 100 + i * 2 + retry
                emit(
                    "calling",
                    who=who,
                    rnd=rnd,
                    final=final,
                    retry=retry,
                    seed=seed,
                    limit=limit,
                )
                result = infer(prompt, limit, seed, live, schema(recipients, count))
                used[pool] += result["tokens"]
                inputs += result["inputs"]
                seconds += result["seconds"]
                try:
                    action = decode(result["raw"], recipients, count, final)
                    error = ""
                except ValueError as exc:
                    error = str(exc)
                    prompt += (
                        "\nRecovery: "
                        + error
                        + ". Return concise valid JSON, explicit * and no prose outside JSON."
                    )
                emit("usage", who=who, error=error, **result)
                if action:
                    break
            if not action:
                if final:
                    ballots[who] = ""
                    emit("abstain", who=who)
                continue
            f = action["formula"]
            done = final or (
                mode != "C" and action["ready"] and bool(f) and not action["tests"]
            )
            if done:
                ballots[who] = f
            revision = bool(f and who in last and key(f) != key(last[who]))
            if f:
                last[who] = f
            results = [(who, p, predict(truth, p)) for p in action["tests"]]
            rows.extend(results)
            queries[pool] += len(results)

            def conflicts(author, expression):
                return next(
                    (
                        p
                        for a, p, v in rows
                        if (mode != "B" or a in ("Seed", author))
                        and predict(expression, p) != v
                    ),
                    None,
                )

            failed = {
                str(t["id"]): p
                for t in turns
                if t["formula"] and (p := conflicts(t["who"], t["formula"])) is not None
            }
            event = emit(
                "turn",
                failed=failed,
                conflict=conflicts(who, f) if f else None,
                who=who,
                final=done,
                revision=revision,
                results=results,
                **action,
            )
            turns.append(event)
        if len(ballots) == len(names):
            break
        if mode == "C" and len(turns) >= len(names):
            latest = turns[-len(names) :]
            if (
                all(t["ready"] and t["formula"] and not t["tests"] for t in latest)
                and len({key(t["formula"]) for t in latest}) == 1
            ):
                early = len({t["who"] for t in latest}) == len(names)
    return finish(
        mode, truth, names, rows, turns, ballots, used, inputs, seconds, start, emit
    )


def finish(
    mode, truth, names, rows, turns, ballots, used, inputs, seconds, start, emit
):
    formula, agreement = vote(ballots, TIE)
    tests = cases({tuple(p) for _, p, _ in rows})
    result = dict(
        mode=mode,
        formula=formula,
        agreement=agreement if mode != "A" else "Solo",
        ballots=ballots,
        queries=len(rows) - len(INITIAL),
        tokens=sum(used.values()),
        inputs=inputs,
        wall=round(time.monotonic() - start, 2),
        inference=round(seconds, 2),
        revisions=sum(t["revision"] for t in turns),
        **score(formula, truth, tests),
    )
    predictions = {
        a: [predict(f, p) for p in tests] if key(f) is not None else []
        for a, f in ballots.items()
    }
    emit(
        "result",
        result=result,
        tests=tests,
        predictions=predictions,
        actual=[predict(truth, p) for p in tests],
        analysis=analyze(turns, names, truth, ballots) if mode == "C" else [],
    )
    return result
