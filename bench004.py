"""Replay only a linear control's vote prompts. No official generation."""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import parallel
from factorial import engine
from lab import NAMES
from mathbox import CONTROL
from protocol import Settings, parse, prompt
from studio import load


def batch(path, n, thinking, scale):
    config = json.loads((path / "config.json").read_text())
    if not path.name.startswith("smoke4-") or config["truth"] != CONTROL:
        raise ValueError("Expected linear control")
    events = load(path)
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
    if not challenged(order[0]):
        raise ValueError("Control needs at least one challenged ballot")
    barrier = Barrier(n)
    start = time.monotonic()

    def worker(i):
        feedback = []
        text, schema = prompt(
            order[i],
            "vote",
            0,
            ledger,
            events[0]["seeds"],
            Settings(verify="explicit"),
            feedback,
        )
        cap = 220 * scale
        expected = parallel.preflight(text, cap, thinking)
        barrier.wait(15)
        offset = time.monotonic() - start
        r = engine(thinking)(text, cap, 801 + i, schema=schema)
        raw = r.pop("raw")
        if expected != r["inputs"]:
            raise ValueError("Template mismatch")
        try:
            parse(raw, schema, 4)
            valid = r["finish"] == "stop" and r["mode_verified"]
        except ValueError:
            valid = False
        return dict(r, offset=offset, valid=valid, agent=order[i])

    samples = []
    with ThreadPoolExecutor(n) as pool:
        futures = [pool.submit(worker, i) for i in range(n)]
        while not all(f.done() for f in futures):
            slots = sum(s["is_processing"] for s in parallel.get("/slots"))
            samples.append(
                dict(
                    slots=slots,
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
