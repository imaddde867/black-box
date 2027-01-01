"""Local readout. Workers cannot access observer or evaluator state via prompts."""

import argparse
import json
import platform
import socket
import subprocess
import threading
import time
import traceback
import webbrowser
from dataclasses import asdict
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import pairwise
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import basalt
import factorial
import parallel
import runtime
from agents import SEED, TIE
from archive import load
from audit_prompts import audit
from evidence import science
from mathbox import CONTROL, INITIAL, SECRET, predict
from measure import history
from protocol import PLAN, Settings, execute
from telemetry import comparison, metrics, timeline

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
peak = {}
folder = None
started = 0

# Fixed at startup by main(), except args.four, which the observer page can switch.
args = argparse.Namespace()
origin = ""
cfg = None
truth = ""
old = {}
session = None

# Saved runs a new one is compared with: D1 events, its result, and the D0 events.
baseline = None
peer = None
off = None
implicit_cost = 0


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
            enrich(data["result"])
        event = dict(kind=kind, at=stamp, gpu=state["gpu"], **data)
        with (folder / "events.jsonl").open("a", encoding="utf8") as file:
            print(json.dumps(event), file=file)
        events.append(event)


def enrich(result):
    """Add the observer's measurements to a final result."""
    completed = events + [{"kind": "result", "gpu": state["gpu"], "result": result}]
    if state.get("settings", {}).get("verify") == "explicit":
        labels = ["D2 · explicit"]
        if state.get("four"):
            labels = ["004-" + state["four"]]
            add_campaign(result)
        if baseline:
            labels += ["D1 · implicit", "D0 · off"]
        for row, label in zip(reversed(result["comparison"]), labels):
            row["label"] = label
        result["sample_peak"] = dict(peak)
        result["trio"] = common_rows(result, completed)
    result["sample_peak"] = dict(peak)
    result["paired"] = comparison(completed, baseline)


def add_campaign(result):
    config = json.loads((folder / "config.json").read_text())
    result["campaign"] = factorial.diagnostics(events, result, config)
    samples = state.get("samples", [])
    result["gpu_samples"] = samples.copy()
    if samples and all("watts" in v for v in samples):
        result["campaign"]["gpu_wh_sampled"] = sum(
            (b["at"] - a["at"]) * (a["watts"] + b["watts"]) / 7200
            for a, b in pairwise(samples)
        )


def common_rows(result, completed):
    """One row per metric, one column per compared run, scored on the same cases."""
    columns = []
    for run_events in ([off, baseline] if baseline else []) + [completed]:
        params = run_events, result["tests"], result["truth"]
        columns.append({**metrics(*params), **science(*params)})
    overhead = sum(
        c.get("feedback_tokens", 0)
        for e in events
        for c in e.get("calls", [])
        if not c.get("unknown")
    )
    rows = [[k, *[col[k] for col in columns]] for k in columns[0]]
    rows.append(
        [
            "Annotation tokens vs OFF · same histories",
            *([0, implicit_cost] if baseline else []),
            overhead,
        ]
    )
    return rows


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


def validate_server():
    if state.get("four") in ("C", "D"):
        return basalt.validate(official=not args.control)
    props = parallel.get("/props")
    if (
        props.get("model_ftype") != "Q6_K"
        or parallel.MODEL != runtime.MODEL
        or parallel.get("/v1/models")["data"][0]["id"] != runtime.MODEL
        or props["total_slots"] != 4
        or props["default_generation_settings"]["n_ctx"] != 6144
        or props["build_info"] != "b11721-ff5a23376"
    ):
        raise ValueError("Unvalidated runtime, model or slot configuration")
    if any(slot["is_processing"] for slot in parallel.get("/slots")):
        raise RuntimeError("Wait for all slots to be idle")


def monitor():
    while True:
        try:
            sample = parallel.resources(power=bool(state.get("four")))
            if state.get("four"):
                if state["four"] in ("C", "D"):
                    slots = basalt.slots()
                    sample["slots"] = len(slots)
                    sample["decode_tps"] = sum(x.get("tok_s") or 0 for x in slots)
                else:
                    sample["slots"] = sum(
                        x["is_processing"] for x in parallel.get("/slots")
                    )
            with lock:
                state["gpu"] = sample
                if state["status"] == "running":
                    if state.get("four") and started:
                        state.setdefault("samples", []).append(
                            dict(at=time.monotonic() - started, **sample)
                        )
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


def report_title(r):
    if state.get("four"):
        return "# Agora 004-" + state["four"]
    if "trio" in r:
        return "# Agora 003 · D2"
    return "# Agora 002 · " + r["arm"]


def report_heads(trio):
    if len(trio[0]) == 4:
        return ["Metric", "D0", "D1", "D2"]
    return ["Metric", "004-" + state["four"] if state.get("four") else "D2 control"]


def report(r):
    lines = [
        report_title(r),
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
        if k
        not in (
            "comparison",
            "individuals",
            "tests",
            "queries",
            "paired",
            "trio",
            "gpu_samples",
        )
    ]
    if "trio" in r:
        heads = report_heads(r["trio"])
        lines += [
            "",
            "## Common comparison",
            "",
            "|" + "|".join(heads) + "|",
            "|" + "---|" * len(heads),
        ]
        lines += ["|" + "|".join(map(str, row)) + "|" for row in r["trio"]]
    lines += ["", "## Paired readout", "", "|Measure|Saved|Current|", "|---|---|---|"]
    lines += ["|" + "|".join(map(str, row)) + "|" for row in r["paired"]]
    lines += [
        "",
        "Common cases exclude observations across compared runs. Matching observed data does not prove recovery. Responses describe subsequent submissions, without attributing cause.",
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
                    f"  - Prompt contained #{x['source']} · {x['formula']} predicts {x['predicted']} vs measurement {x['row']} → {x.get('outcome', x['response'])}"
                )
    (folder / "report.md").write_text("\n".join(lines), encoding="utf8")


def uses_basalt():
    return args.four in ("C", "D")


def run_name():
    kind = "smoke" if args.control else "exp"
    if args.four:
        prefix = f"{kind}4-{args.four}"
    elif args.explicit:
        prefix = f"{kind}3"
    else:
        prefix = f"{kind}2"
    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S-%f")
    return f"{prefix}-{cfg.arm}-{stamp}"


def hardware():
    return subprocess.check_output(
        [
            "nvidia-smi",
            "--query-gpu=name,driver_version,memory.total",
            "--format=csv",
        ],
        text=True,
        timeout=5,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ).strip()


def build_config():
    q4 = uses_basalt()
    return {
        **({"four": args.four, "reserve": 256} if args.four else {}),
        "settings": asdict(cfg),
        "model": basalt.MODEL if q4 else parallel.MODEL,
        "options": session if q4 else parallel.OPTIONS,
        **({"ballot_room": [480, 320]} if q4 else {}),
        "sampling": runtime.SAMPLING,
        "plan": PLAN,
        "source": old["source"],
        "truth": truth,
        "seed": SEED,
        "tie_seed": TIE,
        "os": platform.platform(),
        "cpu": platform.processor(),
        "hardware": hardware(),
        "peer": args.compare,
        "build": basalt.VERSION if q4 else parallel.get("/props").get("build_info"),
        "gpu": state["gpu"],
    }


def activity(who, phase):
    with lock:
        state["live"][who]["phase"] = phase


def engine_options():
    """Experiment 004 selects its engine. Earlier experiments use execute's defaults."""
    if not args.four:
        return {}
    q4 = uses_basalt()
    thinking = args.four in ("B", "D")
    return {
        "infer": basalt.engine(thinking) if q4 else factorial.engine(thinking),
        "backend": basalt if q4 else None,
        "workers": session["workers"] if q4 else 4,
        "thinking": thinking,
        "activity": activity,
    }


def run():
    global folder, started
    try:
        started = 0
        folder = Path("runs") / run_name()
        folder.mkdir(parents=True)
        state["path"] = str(folder)
        (folder / "config.json").write_text(json.dumps(build_config(), indent=2))
        state["samples"] = []
        started = time.monotonic()
        result = execute(
            truth,
            cfg,
            old,
            emit,
            gate,
            stream,
            peer=peer,
            notify=notify,
            **engine_options(),
        )
        report(result)
        state.update(status="complete", elapsed=result["wall"])
    except Exception as exc:  # noqa: BLE001 - expose worker failures to the local observer
        traceback.print_exc()
        with lock:
            state.update(status="error", error=str(exc), live={})
            if started:
                emit("failure", error=str(exc))


def select_arm(arm):
    if state["status"] != "ready":
        events.clear()
        peak.clear()
        state.update(
            status="ready",
            path="",
            elapsed=0,
            paused=False,
            error="",
            live={},
            samples=[],
        )
        skip.clear()
    args.four = state["four"] = arm


def check_archive_counts():
    """Finish mode allows one attempt per arm, in the order A, B, D."""
    counts = {a: len(list(Path("runs").glob(f"exp4-{a}-*"))) for a in "ABCD"}
    expected = {"A": 0, "B": 0, "C": 1, "D": 1}
    if args.four in ("B", "D"):
        expected["A"] = 1
    if args.four == "D":
        expected["B"] = 1
    if counts != expected:
        raise ValueError(
            "Unexpected archive count. Preserve existing attempts and check run order."
        )


def start():
    """Launch a run. Returns False when the 004 engine or archive checks refuse it."""
    if args.four:
        try:
            if args.finish004:
                check_archive_counts()
            if validate_server() != session:
                raise RuntimeError("Engine changed. Restart observer.")
        except (OSError, ValueError, RuntimeError) as exc:
            state["error"] = str(exc)
            return False
        state["error"] = ""
    state["status"] = "running"
    threading.Thread(target=run, daemon=True).start()
    return True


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
                    dict(
                        state,
                        samples=[],
                        events=events[int(idx) if idx.isdecimal() else 0 :],
                    )
                )
        self.send_error(404)

    def ending(self):
        """The status to stop the server with, or None to keep serving."""
        if (
            args.finish004
            and self.path == "/prepare-d"
            and args.four == "B"
            and state["status"] == "complete"
        ):
            return "switching"
        if args.four and self.path == "/shutdown" and state["status"] != "running":
            return "stopping"
        return None

    def control(self):
        """Apply one observer action. Returns False when it is not allowed now."""
        arms = ("C", "D") if uses_basalt() else ("A", "B")
        if (
            args.four
            and self.path in ["/select/" + arm for arm in arms]
            and state["status"] in ("ready", "complete", "error")
        ):
            select_arm(self.path[-1])
        elif self.path == "/start" and state["status"] == "ready":
            return start()
        elif self.path == "/pause":
            state["paused"] = not state["paused"]
        elif self.path == "/next":
            skip.set()
        elif self.path in ["/delay/" + str(n) for n in (0, 1, 3, 5, 7, 15)]:
            state["delay"] = int(self.path.split("/")[-1])
            skip.set()
        else:
            return False
        return True

    def do_POST(self):
        if (
            self.headers.get("Origin") != origin
            or self.headers.get("Host") != origin[7:]
            or args.replay
        ):
            return self.send_error(403)
        with lock:
            ending = self.ending()
            if ending:
                state["status"] = ending
                self.send(True)
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            if not self.control():
                return self.send_error(409)
        self.send(True)


def build_parser():
    parser = argparse.ArgumentParser()
    parser.add_argument("--four", choices=list("ABCD"))
    parser.add_argument("--pilot-scale", type=int, choices=[3, 4], default=3)
    parser.add_argument("--replay")
    parser.add_argument("--control", choices=["linear", "interaction"])
    parser.add_argument(
        "--smoke", action="store_true", help="Run a control only, without the browser"
    )
    parser.add_argument("--arm", choices=["D", "C2"], default="D")
    parser.add_argument("--compare")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--verify", action="store_true")
    modes.add_argument("--explicit", action="store_true")
    parser.add_argument("--discourage-repeat", action="store_true")
    parser.add_argument("--degree", type=int, choices=range(1, 5), default=4)
    parser.add_argument("--scale", type=int, choices=[1, 2], default=1)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--finish004", action="store_true")
    return parser


def parse_args(parser):
    options = parser.parse_args()
    if options.finish004 and (
        options.control or options.replay or options.four not in ("A", "B", "D")
    ):
        parser.error("Finish mode requires official A, B or D")
    if options.four:
        options.explicit = True
        if (
            options.compare
            or options.verify
            or options.scale != 1
            or (not options.smoke and options.pilot_scale != 3)
        ):
            parser.error("004 uses isolated, fixed settings")
    return options


def choose_port():
    """Each mode has its own port. The PowerShell launchers rely on these numbers."""
    if args.four:
        return 8785 if args.replay else 8784
    if args.replay:
        return 8777 if args.explicit else 8774
    if args.control:
        return 8773
    if args.explicit:
        return 8776
    if args.arm == "C2":
        return 8772
    return 8775 if args.verify else 8771


def latest_replay():
    if args.four:
        prefix = f"exp4-{args.four}"
    else:
        prefix = "exp3" if args.explicit else "exp2"
    return max(p.parent for p in Path("runs").glob(f"{prefix}-*/report.md"))


def setup_replay():
    global folder
    folder = latest_replay() if args.replay == "latest" else Path(args.replay)
    config = json.loads((folder / "config.json").read_text())
    events.extend(load(folder))
    if config.get("four"):
        state["error"] = factorial.archive_warning(events)
        if not state["error"]:
            result = events[-1]["result"]
            result.setdefault("campaign", {}).update(
                factorial.diagnostics(events, result, config)
            )
        state["four"] = config["four"]
        if config["four"] in ("C", "D"):
            state["workers"] = config["options"]["workers"]
    state.update(
        status="replay",
        path=str(folder),
        settings=config["settings"],
        model=config["model"],
        control=folder.name.startswith(("smoke2-", "smoke3-", "smoke4-")),
        historical=[r for r in events[0]["historical"] if "ballots" in r],
    )


def find_implicit_baseline():
    """The earliest completed D1 run, or None."""
    for path in sorted(Path("runs").glob("exp2-D-*/report.md")):
        config = json.loads(path.with_name("config.json").read_text())
        if config["settings"]["verify"] is True:
            return str(path.parent)
    return None


def check_explicit_settings(parser):
    if args.arm != "D" or args.discourage_repeat or args.scale != 1 or args.degree != 4:
        parser.error("D2 requires unchanged D settings")
    if not args.four and not args.control and not args.compare:
        args.compare = find_implicit_baseline()
        if not args.compare:
            parser.error("Missing completed D1 baseline")


def connect_engine(parser):
    """Check Basalt or start llama.cpp. Returns the context size per slot."""
    global session
    if uses_basalt():
        session = validate_server()
        state["workers"] = session["workers"]
        return basalt.CTX
    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1", 18464)) == 0:
            parser.error("Stop Basalt before starting llama.cpp")
    size = parallel.boot()
    if args.four:
        validate_server()
    return size


def match_baseline(size):
    """Refuse a comparison unless the saved run differs only in its verify mode."""
    saved = json.loads((Path(args.compare) / "config.json").read_text())
    expected = {
        "settings": dict(asdict(cfg), verify=args.explicit),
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
    if args.explicit:
        expected["settings"]["verify"] = False
        match_off_run(Path(saved["peer"]), expected)
    state["baseline"] = Path(args.compare).name


def match_off_run(path, expected):
    """Load D0, the run D1 was compared with, as the third column of the readout."""
    global off, implicit_cost
    off = load(path)
    original = json.loads((path / "config.json").read_text())
    seeds = [[*p, predict(truth, p)] for p in INITIAL]
    if (
        any(original.get(k) != v for k, v in expected.items())
        or not seeds == off[0]["seeds"] == baseline[0]["seeds"]
    ):
        raise ValueError("D0 configuration or seed observations differ")
    d0 = off[-1]["result"]
    old["points"] += d0["queries"]
    old["scores"].append(
        {"mode": "D0", "accuracy": d0["accuracy"], "formula": d0["formula"]}
    )
    implicit_cost = sum(row[3] - row[2] for row in audit(baseline))


def setup_live(parser):
    global cfg, truth, old, baseline, peer
    cfg = Settings(
        args.arm,
        "explicit" if args.explicit else args.verify,
        args.discourage_repeat,
        args.scale,
        args.degree,
    )
    truth = {"linear": CONTROL, "interaction": "x*z+y-1"}.get(args.control, SECRET)
    old = (
        history(truth)
        if not args.control and not args.four
        else {"source": "", "points": [], "scores": []}
    )
    if args.explicit:
        check_explicit_settings(parser)
    if args.four:
        cfg = Settings(verify="explicit", scale=args.pilot_scale)
        factorial.validate_task(truth, args.control)
        state["four"] = args.four
    if args.compare:
        baseline = load(args.compare)
        peer = baseline[-1]["result"] if baseline else None
        if peer and peer["truth"] != truth:
            raise ValueError("Different tasks")
    size = connect_engine(parser)
    if baseline and cfg.verify and cfg.arm == "D":
        match_baseline(size)
    state.update(
        settings=asdict(cfg),
        model=basalt.MODEL if session else parallel.MODEL,
        control=args.control,
        historical=[r for r in old["scores"] if "ballots" in r],
    )
    threading.Thread(target=monitor, daemon=True).start()


def smoke(parser):
    """Run one control without the observer page and exit with its outcome."""
    if not args.control or args.replay:
        parser.error("--smoke requires a separate --control, without replay")
    state.update(status="running", delay=0)
    run()
    print(folder, state["status"])
    raise SystemExit(int(state["status"] != "complete"))


def serve(port):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(origin, flush=True)
    if args.open:
        webbrowser.open(origin)
    server.serve_forever()
    server.server_close()
    if state["status"] == "switching":
        # Agora4.ps1 Finish continues with the D rerun on this exit code.
        raise SystemExit(42)


def main():
    global args, origin
    parser = build_parser()
    args = parse_args(parser)
    if args.four:
        state["delay"] = 5
    if args.finish004:
        state["finish004"] = True
    port = choose_port()
    origin = f"http://127.0.0.1:{port}"
    if args.replay:
        setup_replay()
    else:
        setup_live(parser)
    if args.smoke:
        smoke(parser)
    serve(port)


if __name__ == "__main__":
    main()
