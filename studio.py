"""Local readout. Workers cannot access observer or evaluator state via prompts."""

import argparse
import json
import platform
import subprocess
import threading
import time
import traceback
import webbrowser
from dataclasses import asdict
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import parallel
import runtime
from lab import SEED, TIE
from mathbox import CONTROL, SECRET
from measure import history
from protocol import PLAN, Settings, execute
from telemetry import comparison, timeline

lock = threading.RLock()
skip = threading.Event()
events = []
state = {
    "status": "ready",
    "paused": False,
    "delay": 3,
    "live": {},
    "gpu": {},
    "elapsed": 0,
}
folder = None
started = 0


def emit(kind, **data):
    with lock:
        stamp = time.monotonic() - started
        if kind == "begin":
            state["live"] = {
                a: {"text": "", "tokens": 0, "speed": 0, "done": False}
                for a in data["active"]
            }
        elif kind == "release":
            state["live"] = {}
        if kind == "result":
            data["result"]["sample_peak"] = dict(peak)
            data["result"]["paired"] = comparison(
                events + [{"kind": "result", "gpu": state["gpu"], **data}], baseline
            )
        event = dict(kind=kind, at=stamp, gpu=state["gpu"], **data)
        with (folder / "events.jsonl").open("a", encoding="utf8") as file:
            print(json.dumps(event), file=file)
        events.append(event)


peak = {}


def notify(who, feedback):
    with lock:
        state["live"][who]["feedback"] = feedback


def stream(who, text, tokens, speed=0):
    with lock:
        item = state["live"][who]
        if text is None:
            item["done"] = True
        else:
            item.update(text=text, tokens=tokens, speed=round(speed, 1))


def monitor():
    while True:
        try:
            sample = parallel.resources()
            with lock:
                state["gpu"] = sample
                if state["status"] == "running":
                    for k, v in sample.items():
                        peak[k] = max(peak.get(k, 0), v)
        except (OSError, ValueError, subprocess.SubprocessError):
            state["gpu"] = {}
        time.sleep(1)


def gate():
    if events[-1]["kind"] == "release":
        skip.wait(state["delay"])
    skip.clear()
    while state["paused"]:
        time.sleep(0.1)


def report(r):
    lines = [
        "# Agora 002 · " + r["arm"],
        "",
        f"Rule `{r['truth']}` · vote `{r['formula']}` · {r['agreement']}",
        "",
        "|Run|Reported|Common accuracy|MAE|Verdict|",
        "|---|---|---|---|---|",
    ]
    for row in r["comparison"]:
        lines.append(
            "|"
            + "|".join(
                str(row[k]) for k in ("label", "original", "accuracy", "mae", "verdict")
            )
            + "|"
        )
    lines += ["", "## Individual votes", ""]
    for name, d in r["individuals"].items():
        lines.append(
            f"- {name} · `{d['initial']}` → `{d['final']}` · {d['change']} · earlier peer matches {d['peer_matches']}"
        )
    lines += ["", "## Measurements", ""]
    lines += [
        f"- {k} = {v}"
        for k, v in r.items()
        if k not in ("comparison", "individuals", "tests", "queries", "paired")
    ]
    lines += ["", "## Paired readout", "", "|Measure|Saved|Current|", "|---|---|---|"]
    lines += ["|" + "|".join(map(str, row)) + "|" for row in r["paired"]]
    lines += [
        "",
        "Common cases exclude both runs. Matching observed data does not prove recovery. Responses describe subsequent submissions, without attributing cause.",
        "",
    ] + timeline(events)
    lines += ["", "## Notebook", ""]
    for e in events:
        for t in e.get("turns", []):
            lines.append(
                f"- #{t['id']} {t['who']} → {t['to']} · {t['status']} · `{t['formula']}` · "
                + t["note"].replace("<", "&lt;").replace("\n", " ")
            )
            for x in t["feedback"]:
                lines.append(
                    f"  - Prompt contained #{x['source']} · {x['formula']} predicts {x['predicted']} vs measurement {x['row']} → {x['response']}"
                )
    (folder / "report.md").write_text("\n".join(lines), encoding="utf8")


def run():
    global folder, started
    try:
        folder = Path("runs") / (
            ("smoke2-" if args.control else "exp2-")
            + cfg.arm
            + "-"
            + datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        )
        folder.mkdir(parents=True)
        state["path"] = str(folder)
        config = {
            "settings": asdict(cfg),
            "model": parallel.MODEL,
            "options": parallel.OPTIONS,
            "sampling": runtime.SAMPLING,
            "plan": PLAN,
            "source": old["source"],
            "truth": truth,
            "seed": SEED,
            "tie_seed": TIE,
            "os": platform.platform(),
            "cpu": platform.processor(),
            "hardware": subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=name,driver_version,memory.total",
                    "--format=csv",
                ],
                text=True,
                timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW,
            ).strip(),
            "peer": args.compare,
            "build": parallel.get("/props").get("build_info"),
            "gpu": state["gpu"],
        }
        (folder / "config.json").write_text(json.dumps(config, indent=2))
        started = time.monotonic()
        result = execute(truth, cfg, old, emit, gate, stream, peer=peer, notify=notify)
        report(result)
        state.update(status="complete", elapsed=result["wall"])
    except Exception as exc:  # noqa: BLE001 - expose worker failures to the local observer
        traceback.print_exc()
        state.update(status="error", error=str(exc))


def load(path):
    return [
        json.loads(line)
        for line in (Path(path) / "events.jsonl")
        .read_text(encoding="utf8")
        .splitlines()
    ]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, data, mime="application/json"):
        body = json.dumps(data).encode() if mime == "application/json" else data
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != origin[7:]:
            return self.send_error(403)
        url = urlsplit(self.path)
        if url.path == "/":
            return self.send(
                Path("studio.html").read_bytes(), "text/html; charset=utf-8"
            )
        if url.path == "/report" and folder and (folder / "report.md").exists():
            return self.send(
                (folder / "report.md").read_bytes(), "text/plain; charset=utf-8"
            )
        if url.path == "/state":
            idx = parse_qs(url.query).get("from", ["0"])[0]
            with lock:
                if state["status"] == "running" and started:
                    state["elapsed"] = time.monotonic() - started
                return self.send(
                    dict(state, events=events[int(idx) if idx.isdecimal() else 0 :])
                )
        self.send_error(404)

    def do_POST(self):
        if self.headers.get("Origin") != origin or args.replay:
            return self.send_error(403)
        with lock:
            if self.path == "/start" and state["status"] == "ready":
                state["status"] = "running"
                threading.Thread(target=run, daemon=True).start()
            elif self.path == "/pause":
                state["paused"] = not state["paused"]
            elif self.path == "/next":
                skip.set()
            elif self.path in ["/delay/" + str(n) for n in (0, 1, 3, 7, 15)]:
                state["delay"] = int(self.path.split("/")[-1])
                skip.set()
            else:
                return self.send_error(409)
        self.send(True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay")
    parser.add_argument("--control", choices=["linear", "interaction"])
    parser.add_argument(
        "--smoke", action="store_true", help="Run a control only, without the browser"
    )
    parser.add_argument("--arm", choices=["D", "C2"], default="D")
    parser.add_argument("--compare")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--discourage-repeat", action="store_true")
    parser.add_argument("--degree", type=int, choices=range(1, 5), default=4)
    parser.add_argument("--scale", type=int, choices=[1, 2], default=1)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    port = (
        8774
        if args.replay
        else 8773
        if args.control
        else 8772
        if args.arm == "C2"
        else 8775
        if args.verify
        else 8771
    )
    origin = f"http://127.0.0.1:{port}"
    if args.replay:
        folder = (
            max(p.parent for p in Path("runs").glob("exp2-*/report.md"))
            if args.replay == "latest"
            else Path(args.replay)
        )
        config = json.loads((folder / "config.json").read_text())
        events.extend(load(folder))
        state.update(
            status="replay",
            path=str(folder),
            settings=config["settings"],
            model=config["model"],
            control=folder.name.startswith("smoke2-"),
            historical=events[0]["historical"],
        )
    else:
        cfg = Settings(
            args.arm, args.verify, args.discourage_repeat, args.scale, args.degree
        )
        truth = {"linear": CONTROL, "interaction": "x*z+y-1"}.get(args.control, SECRET)
        old = (
            history(truth)
            if not args.control
            else {"source": "", "points": [], "scores": []}
        )
        baseline = load(args.compare) if args.compare else None
        peer = baseline[-1]["result"] if baseline else None
        if peer and peer["truth"] != truth:
            raise ValueError("Different tasks")
        size = parallel.boot()
        if baseline and cfg.verify and cfg.arm == "D":
            saved = json.loads((Path(args.compare) / "config.json").read_text())
            expected = {
                "settings": dict(asdict(cfg), verify=False),
                "model": parallel.MODEL,
                "options": parallel.OPTIONS,
                "sampling": runtime.SAMPLING,
                "plan": list(map(list, PLAN)),
                "source": old["source"],
                "truth": truth,
                "seed": SEED,
                "tie_seed": TIE,
                "build": parallel.get("/props").get("build_info"),
            }
            differences = [k for k, v in expected.items() if saved.get(k) != v]
            if differences or size != 6144:
                raise ValueError(f"Unmatched baseline: {differences}, context {size}")
            state["baseline"] = Path(args.compare).name
        state.update(
            settings=asdict(cfg),
            model=parallel.MODEL,
            control=args.control,
            historical=old["scores"],
        )
        threading.Thread(target=monitor, daemon=True).start()
    if args.smoke:
        if not args.control or args.replay:
            parser.error("--smoke requires a separate --control, without replay")
        state.update(status="running", delay=0)
        run()
        print(folder, state["status"])
        raise SystemExit(int(state["status"] != "complete"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(origin, flush=True)
    if args.open:
        webbrowser.open(origin)
    server.serve_forever()
