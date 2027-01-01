"""Replay approved control histories only. No official generation."""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import parallel
from agents import NAMES
from archive import load
from factorial import engine
from mathbox import CONTROL, INITIAL, SECRET, key, predict
from protocol import Settings, parse, prompt


def batch(path, n, thinking, scale, *, backend=None, short=False):
    config = json.loads((path / "config.json").read_text())
    if (
        not path.name.startswith("smoke4-")
        or config["truth"] not in (CONTROL, "x*z+y-1")
        or key(config["truth"]) == key(SECRET)
    ):
        raise ValueError("Expected a known control")
    events = load(path)
    if events[0]["seeds"] != [[*p, predict(config["truth"], p)] for p in INITIAL]:
        raise ValueError("Unexpected seed observations")
    ledger = [t for e in events for t in e.get("turns", []) if t["wave"] < 6]
    if len(ledger) != 24:
        raise ValueError("Incomplete control")

    def challenged(name):
        checks = []
        prompt(
            name,
            "vote",
            0,
            ledger,
            events[0]["seeds"],
            Settings(verify="explicit"),
            checks,
        )
        return bool(checks)

    order = sorted([NAMES[-1], *NAMES[:-1]], key=challenged, reverse=True)
    if not short and not challenged(order[0]):
        raise ValueError("Control needs at least one challenged ballot")
    barrier = Barrier(n)
    start = time.monotonic()

    def worker(i):
        feedback = []
        text, schema = prompt(
            order[i],
            "private" if short else "vote",
            2 if short else 0,
            [] if short else ledger,
            events[0]["seeds"],
            Settings(verify="explicit"),
            feedback,
        )
        cap = (290 if short else 220) * scale
        expected = (
            backend.preflight(text, schema, thinking, cap)
            if backend
            else parallel.preflight(text, cap, thinking)
        )
        barrier.wait(15)
        offset = time.monotonic() - start
        infer = backend.engine(thinking) if backend else engine(thinking)
        r = infer(text, cap, 801 + i, schema=schema)
        raw = r.pop("raw")
        if expected != r["inputs"]:
            raise ValueError("Template mismatch")
        try:
            obj = json.loads(raw)
            r["json_fields"] = isinstance(obj, dict) and set(obj) == set(
                schema["properties"]
            )
        except ValueError:
            r["json_fields"] = False
        try:
            parse(raw, schema, 4)
            valid = r["finish"] == "stop" and r["mode_verified"]
        except ValueError as exc:
            r["parser_error"] = str(exc)
            valid = False
        return dict(r, offset=offset, valid=valid, agent=order[i])

    samples = []
    with ThreadPoolExecutor(n) as pool:
        futures = [pool.submit(worker, i) for i in range(n)]
        while not all(f.done() for f in futures):
            if backend:
                active = backend.slots()
                slots = len(active)
                decoding = sum(s["state"] == "decoding" for s in active)
            else:
                slots = sum(s["is_processing"] for s in parallel.get("/slots"))
                decoding = None
            samples.append(
                dict(
                    slots=slots,
                    decoding=decoding,
                    at=time.monotonic() - start,
                    **parallel.resources(power=True),
                )
            )
            time.sleep(0.15)
        rows = [f.result() for f in futures]
    elapsed = max(r["offset"] + r["seconds"] for r in rows) - min(
        r["offset"] for r in rows
    )
    overlap = max(
        0,
        min(r["offset"] + r["last"] for r in rows)
        - max(r["offset"] + r["first"] for r in rows),
    )
    return {
        "n": n,
        "short": short,
        "backend": "basalt" if backend else "llama.cpp",
        "thinking": thinking,
        "scale": scale,
        "rows": rows,
        "samples": samples,
        "elapsed": elapsed,
        "overlap": overlap,
        "tps": sum(r["tokens"] for r in rows) / elapsed,
    }


if __name__ == "__main__":
    parallel.boot()
    out = Path("runs") / f"bench004-{time.time_ns()}.jsonl"
    for scale in [3, 4]:
        for thinking in [False, True]:
            for n in [1, 2, 4]:
                data = batch(Path(sys.argv[1]), n, thinking, scale)
                with out.open("a") as f:
                    print(json.dumps(data), file=f)
                print(
                    scale,
                    thinking,
                    n,
                    round(data["tps"], 1),
                    data["overlap"],
                    max(s["slots"] for s in data["samples"]),
                    flush=True,
                )
