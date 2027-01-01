"""Run with python -m legacy.observer from the project root. The observer and model are separate localhost services."""

import json
import platform
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import runtime
from legacy import lab
from mathbox import CONTROL, INITIAL, SECRET

events = []
state = {
    "status": "ready",
    "draft": "",
    "gpu": "—",
    "delay": 1,
    "paused": False,
    "path": "",
}
lock = threading.RLock()
skip = threading.Event()
smoke = "--smoke" in sys.argv
truth = CONTROL if smoke else SECRET
port = 8766 if "--replay" in sys.argv else 8765
folder = None


def command(*args):
    return subprocess.check_output(
        args,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=10,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ).strip()


def monitor():
    while True:
        try:
            load, used, total = (
                command(
                    "nvidia-smi",
                    "--query-gpu=utilization.gpu,memory.used,memory.total",
                    "--format=csv,noheader,nounits",
                )
                .splitlines()[0]
                .split(",")
            )
            state["gpu"] = (
                f"{load}% · {int(used) / 1024:.1f}/{int(total) / 1024:.1f} GiB"
            )
        except Exception:  # noqa: BLE001 - a missing GPU reading must not stop the monitor
            state["gpu"] = "Unavailable"
        time.sleep(2)


def emit(kind, **fields):
    with lock:
        event = dict(
            id=len(events) + 1, kind=kind, time=time.time(), gpu=state["gpu"], **fields
        )
        with (folder / "events.jsonl").open("a", encoding="utf-8") as file:
            print(json.dumps(event), file=file)
        events.append(event)
        state["draft"] = ""
        return event


def gate():
    if events and events[-1]["kind"] == "turn":
        skip.wait(state["delay"])
    skip.clear()
    while state["paused"]:
        time.sleep(0.15)


def report(results):
    lines = [
        "# Agora 001 · " + folder.name,
        "",
        runtime.MODEL + " · exploratory demonstration",
        "",
        "|Configuration|Formula|Truth|Exact|Accuracy|MAE|Queries|Generated|Prompt|Wall s|Inference s|Revisions|Agreement|",
        "|---|" + "---|" * 12,
    ]
    for r in results:
        lines.append(
            "|"
            + "|".join(
                map(
                    str,
                    [
                        lab.MODES[r["mode"]],
                        "`" + r["formula"] + "`",
                        "`" + truth + "`",
                        *[
                            r[k]
                            for k in (
                                "exact",
                                "accuracy",
                                "mae",
                                "queries",
                                "tokens",
                                "inputs",
                                "wall",
                                "inference",
                                "revisions",
                                "agreement",
                            )
                        ],
                    ],
                )
            )
            + "|"
        )
    lines += [
        "",
        "128 held-out points per arm, excluding its own observations. Wall includes pauses. IDs refer to events.jsonl.",
    ]
    for e in events:
        if e["kind"] == "result":
            lines += ["", "## " + e["result"]["mode"], ""]
            lines += [
                f"- {a} voted `{f or 'invalid'}`"
                for a, f in e["result"]["ballots"].items()
            ]
            lines += ["- " + s for s in e["analysis"]]
    lines += ["", "## Scientific notes", ""]
    for e in events:
        if e["kind"] == "turn":
            lines.append(
                f"- #{e['id']} {e['who']} → {e['to']} · `{e['formula']}` · "
                + e["note"].replace("<", "&lt;").replace("\n", " ")
            )
    (folder / "report.md").write_text("\n".join(lines), encoding="utf-8")


def run():
    global folder
    try:
        folder = Path("runs") / (
            ("control-" if smoke else "agora-")
            + datetime.now().astimezone().strftime("%Y%m%d-%H%M%S-%f")
        )
        folder.mkdir(parents=True)
        state["path"] = str(folder)
        config = {
            "model": runtime.MODEL,
            "options": runtime.OPTIONS,
            "sampling": runtime.SAMPLING,
            "version": command(
                "wsl.exe", "-d", "Ubuntu-24.04", "-e", runtime.SERVER, "--version"
            ),
            "gpu": command(
                "nvidia-smi",
                "--query-gpu=name,driver_version,memory.total",
                "--format=csv",
            ),
            "os": platform.platform(),
            "cpu": platform.processor(),
            "python": sys.version,
            "truth": truth,
            "names": lab.NAMES,
            "initial": INITIAL,
            "tokens": lab.TOKENS,
            "queries": lab.QUERIES,
            "rounds": 1 if smoke else lab.ROUNDS,
            "seed": lab.SEED,
            "tiebreak": lab.TIE,
            "reserve": lab.RESERVE,
        }
        (folder / "config.json").write_text(json.dumps(config, indent=2))
        results = []
        for mode in lab.MODES:
            results.append(
                lab.run_mode(
                    mode, truth, smoke, emit, gate, lambda s: state.update(draft=s)
                )
            )
            report(results)
        emit("complete", truth=truth)
        state["status"] = "complete"
    except Exception as exc:  # noqa: BLE001 - expose worker failures to the local observer
        traceback.print_exc()
        state.update(status="error", error=str(exc))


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
        if self.headers.get("Host") != f"127.0.0.1:{port}":
            return self.send_error(403)
        url = urlsplit(self.path)
        if url.path == "/":
            return self.send(
                Path(__file__).with_name("index.html").read_bytes(),
                "text/html; charset=utf-8",
            )
        if url.path == "/report" and folder and (folder / "report.md").exists():
            return self.send(
                (folder / "report.md").read_bytes(), "text/plain; charset=utf-8"
            )
        if url.path == "/truth":
            return self.send(truth)
        if url.path == "/state":
            params = parse_qs(url.query)
            start = int(params.get("from", ["0"])[0])
            if params.get("run", [""])[0] != state["path"]:
                start = 0
            with lock:
                snapshot = dict(
                    state,
                    events=events[start:],
                    model=runtime.MODEL,
                    names=lab.NAMES,
                    tokens=lab.TOKENS,
                    queries=lab.QUERIES,
                    offline=port == 8766,
                )
            return self.send(snapshot)
        self.send_error(404)

    def do_POST(self):
        if self.headers.get("Origin") != f"http://127.0.0.1:{port}" or port != 8765:
            return self.send_error(403)
        with lock:
            if self.path == "/reset" and state["status"] in ("complete", "error"):
                state.update(status="ready", error="", path="", draft="", paused=False)
                events.clear()
            elif self.path == "/start" and state["status"] == "ready":
                events.clear()
                state.update(status="running", paused=False, path="")
                threading.Thread(target=run, daemon=True).start()
            elif self.path == "/pause":
                state["paused"] = not state["paused"]
            elif self.path == "/skip":
                skip.set()
            elif self.path in ("/delay/0", "/delay/1", "/delay/4", "/delay/8"):
                state["delay"] = int(self.path[-1])
                skip.set()
        self.send(True)


if __name__ == "__main__":
    if smoke:
        state.update(delay=0, status="running")
        runtime.boot()
        run()
        print(folder, state["status"])
        sys.exit(int(state["status"] != "complete"))
    if port == 8766:
        arg = sys.argv[sys.argv.index("--replay") + 1]
        folder = (
            max(p.parent for p in Path("runs").glob("agora-*/report.md"))
            if arg == "latest"
            else Path(arg)
        )
        config = json.loads((folder / "config.json").read_text())
        truth = config["truth"]
        lab.NAMES, lab.TOKENS, lab.QUERIES = (
            config["names"],
            config["tokens"],
            config["queries"],
        )
        runtime.MODEL = config["model"]
        events.extend(
            json.loads(s) for s in (folder / "events.jsonl").read_text().splitlines()
        )
        state.update(status="replay", path=str(folder))
    else:
        runtime.boot()
        threading.Thread(target=monitor, daemon=True).start()
    print(f"http://127.0.0.1:{port}", flush=True)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    if "--open" in sys.argv:
        import webbrowser

        webbrowser.open(f"http://127.0.0.1:{port}")
    server.serve_forever()
