"""Who sees what. Every read of the shared ledger by a scientist goes through here."""

from agents import NAMES
from mathbox import predict


def audience(sender, stage, recipient):
    """Names that may read a message. Proposals go to the whole team by design."""
    if stage == "proposal" or recipient == "All":
        return NAMES
    if recipient == "Self":
        return [sender]
    return [sender, recipient]


def visible_notes(who, ledger):
    """Turns whose message reached this scientist. Ballots stay private, even one's own."""
    return [t for t in ledger if who in t["audience"] and t["stage"] != "vote"]


def visible_rows(who, ledger, seeds):
    """Measurements this scientist may use.

    Private rows marked share_rows open to everyone once all four proposals are in.
    """
    disclosed = sum(t["stage"] == "proposal" for t in ledger) == len(NAMES)
    return seeds + [
        r
        for t in ledger
        if who in t["audience"] or (disclosed and t.get("share_rows"))
        for r in t["rows"]
    ]


def visible_repeats(who, ledger):
    """Turns that repeat an earlier note, where this scientist can see both."""
    return [
        t["id"]
        for t in ledger
        if who in t["audience"]
        and t["repeat"]
        and any(u["id"] == t["repeat"] and who in u["audience"] for u in ledger)
    ]


def rotate(ledger):
    """Rotate within simultaneous releases only. Every recipient sees the same ordering."""
    offset = (len(ledger) // 4) % 4
    return sorted(
        ledger, key=lambda t: (t["wave"], (NAMES.index(t["who"]) - offset) % 4)
    )


def latest_theory(who, turns):
    """The scientist's most recent turn that carried a formula, or None."""
    return next((t for t in reversed(turns) if t["who"] == who and t["formula"]), None)


def conflict(formula, rows):
    """First measurement the formula gets wrong, or None."""
    if not formula:
        return None
    return next((r for r in rows if predict(formula, r[:3]) != r[3]), None)
