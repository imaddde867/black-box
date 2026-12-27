"""Count saved D1 prompts with the local tokenizer. Never calls generation."""

import json
import sys
from pathlib import Path

import parallel
from protocol import PLAN, Settings, prompt


def audit(events):
    ledger = []
    records = []
    for e in events:
        if e["kind"] != "release":
            continue
        for c in e["calls"]:
            args = c["who"], c["stage"], PLAN[c["wave"]][1], ledger, events[0]["seeds"]
            previous = [
                d
                for d in e["calls"]
                if d["who"] == c["who"] and d["attempt"] < c["attempt"]
            ]
            suffix = "".join(
                f"\nRetry: {d['error']}. Use short valid JSON and explicit *."
                for d in previous
            )
            base, schema = prompt(*args, Settings())
            counts = []
            for mode in (False, True, "explicit"):
                items = []
                text, form = prompt(*args, Settings(verify=mode), items)
                clean = text
                for item in items:
                    clean = clean.replace(" | " + item["text"], "", 1)
                assert clean == base and form == schema
                if mode:
                    assert [
                        {k: v for k, v in x.items() if k != "text"} for x in items
                    ] == c["feedback"]
                counts.append(parallel.token_count(text + suffix))
            assert counts[1] == c["inputs"], (counts, c["inputs"])
            spare = 6144 - counts[2] - PLAN[c["wave"]][2]
            records.append(
                [
                    c["wave"] + 1,
                    c["who"],
                    *counts,
                    counts[2] - counts[1],
                    spare,
                    [(i["source"], i["row"]) for i in items],
                ]
            )
        ledger += e["turns"]
    return records


if __name__ == "__main__":
    path = Path(sys.argv[1]) / "events.jsonl"
    rows = audit([json.loads(s) for s in path.read_text(encoding="utf8").splitlines()])
    print(
        "Wave, agent, off, implicit, explicit, delta, free after full wave cap, sources and measurements"
    )
    for row in rows:
        print(*row)
    print(
        "Totals",
        *[sum(r[i] for r in rows) for i in range(2, 6)],
        "minimum spare",
        min(r[6] for r in rows),
    )
