"""Bounded integer polynomials. Canonical keys are sorted monomials."""

import ast
import random
import re
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import product
from pathlib import Path

RULE_FILE = Path(__file__).with_name(".agora-rule")
SECRET = RULE_FILE.read_text().strip() if RULE_FILE.exists() else "x*x + y*z - 4"
CONTROL = "x + 2*y - z"
INITIAL = [
    (0, 0, 0),
    (1, 0, 0),
    (0, 1, 0),
    (0, 0, 1),
    (2, 1, -1),
    (-1, 2, 2),
    (3, -2, 1),
    (-3, 3, -3),
]


def combine(a, b, op):
    """Add, subtract or multiply two polynomials held as {monomial: coefficient}."""
    result = defaultdict(int)
    if op == "*":
        for left, u in a.items():
            for right, v in b.items():
                if len(left + right) > 4:
                    raise ValueError
                result["".join(sorted(left + right))] += u * v
    else:
        result.update(a)
        for monomial, v in b.items():
            result[monomial] += v if op == "+" else -v
    if any(abs(v) > 10**12 for v in result.values()):
        raise ValueError
    return {k: v for k, v in result.items() if v}


def parse(n):
    """Turn a syntax tree into {monomial: coefficient}. Anything else raises ValueError."""
    if isinstance(n, ast.Constant) and type(n.value) is int and 0 <= n.value <= 9999:
        return {"": n.value} if n.value else {}
    if isinstance(n, ast.Name) and n.id in ("x", "y", "z"):
        return {n.id: 1}
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
        return combine({}, parse(n.operand), "-" if isinstance(n.op, ast.USub) else "+")
    if isinstance(n, ast.BinOp):
        a = parse(n.left)
        if (
            isinstance(n.op, ast.Pow)
            and isinstance(n.right, ast.Constant)
            and n.right.value in range(5)
        ):
            out = {"": 1}
            for _ in range(n.right.value):
                out = combine(out, a, "*")
            return out
        op = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*"}.get(type(n.op))
        if op:
            return combine(a, parse(n.right), op)
    raise ValueError


@lru_cache(maxsize=1024)
def key(s):
    """Canonical form, equal for algebraically equal formulas. None if invalid."""
    if not isinstance(s, str) or not re.fullmatch(r"[xyz0-9 +*()^-]{1,120}", s):
        return None
    try:
        return tuple(
            sorted(
                parse(ast.parse(s.strip().replace("^", "**"), mode="eval").body).items()
            )
        )
    except (ValueError, SyntaxError, TypeError, RecursionError):
        return None


def predict(formula, p):
    """Evaluate a valid formula at one (x, y, z) point."""
    x, y, z = p
    return sum(
        c * x ** m.count("x") * y ** m.count("y") * z ** m.count("z")
        for m, c in key(formula)
    )


def vote(ballots, seed):
    """Plurality over canonical forms. Returns the shortest winning spelling and a label."""
    groups = Counter(key(f) for f in ballots.values() if key(f) is not None)
    if not groups:
        return "", "No valid votes"
    high = max(groups.values())
    tied = sorted(k for k, n in groups.items() if n == high)
    winner = random.Random(seed).choice(tied)
    formula = min(
        (f for f in ballots.values() if key(f) == winner), key=lambda s: (len(s), s)
    )
    return formula, f"{high}/{len(ballots)} agree" + (
        f" · {len(tied)}-way seeded tie" if len(tied) > 1 else ""
    )


def cases(seen):
    """128 held-out points, half near the origin and half beyond the query range."""
    rng = random.Random(7731)
    inner = list(product(range(-2, 3), repeat=3))
    rng.shuffle(inner)
    tests = [p for p in inner if p not in seen][:64]
    while len(tests) < 128:
        p = tuple(rng.randint(-25, 25) for _ in range(3))
        if max(map(abs, p)) > 8 and p not in tests and p not in seen:
            tests.append(p)
    return tests


def score(f, truth, tests):
    """Compare a formula with the truth, symbolically and on the test points."""
    if key(f) is None:
        return {"exact": False, "accuracy": None, "mae": None, "verdict": "Invalid"}
    errors = [abs(predict(f, p) - predict(truth, p)) for p in tests]
    exact = key(f) == key(truth)
    accuracy = errors.count(0) / len(errors)
    if exact:
        verdict = "Exact recovery"
    elif accuracy == 1:
        verdict = "Sample match"
    else:
        verdict = "Partial" if accuracy else "Incorrect"
    return {
        "exact": exact,
        "accuracy": accuracy,
        "mae": sum(errors) / len(errors),
        "verdict": verdict,
    }
