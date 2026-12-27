"""Bounded integer polynomials. Canonical keys are sorted monomials."""
import ast
from pathlib import Path
import random
import re
from collections import defaultdict, Counter
from functools import lru_cache
from itertools import product

RULE_FILE = Path(__file__).with_name('.agora-rule')
SECRET = RULE_FILE.read_text().strip() if RULE_FILE.exists() else 'x*x + y*z - 4'
CONTROL = "x + 2*y - z"
INITIAL = [(0,0,0), (1,0,0), (0,1,0), (0,0,1), (2,1,-1), (-1,2,2), (3,-2,1), (-3,3,-3)]


def combine(a, b, op):
    result = defaultdict(int)
    if op == "*":
        for i, u in a.items():
            for j, v in b.items():
                if len(i+j) > 4:
                    raise ValueError
                result["".join(sorted(i+j))] += u*v
    else:
        result.update(a)
        for i, u in b.items():
            result[i] += u if op == "+" else -u
    if any(abs(v) > 10**12 for v in result.values()):
        raise ValueError
    return {k:v for k,v in result.items() if v}


def parse(n):
    if isinstance(n, ast.Constant) and type(n.value) is int and 0 <= n.value <= 9999:
        return {"": n.value} if n.value else {}
    if isinstance(n, ast.Name) and n.id in ("x","y","z"):
        return {n.id:1}
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
        return combine({}, parse(n.operand), "-" if isinstance(n.op, ast.USub) else "+")
    if isinstance(n, ast.BinOp):
        a = parse(n.left)
        if isinstance(n.op, ast.Pow) and isinstance(n.right, ast.Constant) and n.right.value in range(5):
            out = {"":1}
            for _ in range(n.right.value):
                out = combine(out,a,"*")
            return out
        op = {ast.Add:"+", ast.Sub:"-", ast.Mult:"*"}.get(type(n.op))
        if op:
            return combine(a,parse(n.right),op)
    raise ValueError


@lru_cache(maxsize=1024)
def key(s):
    if not isinstance(s,str) or not re.fullmatch(r"[xyz0-9 +*()^-]{1,120}", s):
        return None
    try:
        return tuple(sorted(parse(ast.parse(s.strip().replace("^","**"), mode="eval").body).items()))
    except (ValueError, SyntaxError, TypeError, RecursionError):
        return None


def predict(formula, p):
    x,y,z = p
    return sum(c*x**m.count("x")*y**m.count("y")*z**m.count("z") for m,c in key(formula))


def vote(ballots, seed):
    groups = Counter(key(f) for f in ballots.values() if key(f) is not None)
    if not groups:
        return "", "No valid votes"
    high = max(groups.values())
    tied = sorted(k for k,n in groups.items() if n == high)
    winner = random.Random(seed).choice(tied)
    formula = min((f for f in ballots.values() if key(f)==winner), key=lambda s:(len(s),s))
    return formula, f"{high}/{len(ballots)} agree" + (f" · {len(tied)}-way seeded tie" if len(tied)>1 else "")


def cases(seen):
    rng = random.Random(7731)
    inner = list(product(range(-2,3), repeat=3))
    rng.shuffle(inner)
    tests = [p for p in inner if p not in seen][:64]
    while len(tests)<128:
        p = tuple(rng.randint(-25,25) for _ in range(3))
        if max(map(abs,p))>8 and p not in tests and p not in seen:
            tests.append(p)
    return tests


def score(f, truth, tests):
    if key(f) is None:
        return dict(exact=False, accuracy=None, mae=None, verdict="Invalid")
    errors = [abs(predict(f,p)-predict(truth,p)) for p in tests]
    exact = key(f)==key(truth)
    acc = errors.count(0)/len(errors)
    return dict(exact=exact, accuracy=acc, mae=sum(errors)/len(errors),
                verdict="Exact recovery" if exact else "Sample match" if acc==1 else "Partial" if acc else "Incorrect")

