"""Local-only qualification. Never opens an official run or sends START."""

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import basalt
import factorial
import runtime
from bench004 import batch
from studio import load


def placement():
    """Only numeric placement and performance counters. Omit prompts and request logs."""
    import re
    from urllib.request import Request

    req = Request(basalt.URL + "/metrics", headers={"Accept": "text/plain"})
    with runtime.http.open(req, timeout=10) as response:
        lines = response.read().decode().splitlines()
    out = {}
    for line in lines:
        if line.startswith(
            (
                "basalt_gpu_memory_part_bytes",
                "basalt_ram_experts_bytes",
                "basalt_kv_cache_capacity_tokens",
                "basalt_request_slots",
            )
        ):
            name = line.split("{")[0].split()[0]
            m = re.search(r'part="([a-zA-Z0-9_-]+)"', line)
            out[name + ("_" + m[1] if m else "")] = float(line.split()[-1])
    return out


def smoke(arm, task):
    cmd = [sys.executable, "studio.py", "--four", arm, "--control", task, "--smoke"]
    run = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=1800)
    if run.returncode:
        raise RuntimeError(
            f"Control {arm} failed. Inspect private smoke4 events. " + run.stdout[-180:]
        )
    path = Path(run.stdout.strip().splitlines()[-1].removesuffix(" complete"))
    if not path.name.startswith("smoke4-" + arm + "-"):
        raise ValueError("Unexpected control output")
    events = load(path)
    config = json.loads((path / "config.json").read_text())
    result = events[-1]["result"]
    audited = factorial.diagnostics(events, result, config)
    if (
        not audited["eligible"]
        or audited["truncated"]
        or audited["successful_requests"] < 28
    ):
        raise ValueError(f"{arm} failed execution checks in {path}")
    if not all(audited[k] == result["campaign"][k] for k in audited):
        raise ValueError("Replay audit mismatch")
    for e in events:
        if e["kind"] == "release" and (
            len(e["turns"]) != 4
            or not any(t["status"] != "invalid" for t in e["turns"])
        ):
            raise ValueError("No usable structured output in wave")
    print(
        arm,
        task,
        path,
        result["generated"],
        "generated",
        audited["reasoning_reported"],
        "reasoning",
        round(result["inference"], 2),
        "s",
        audited["invalid_ballots"],
        "invalid ballots",
        flush=True,
    )
    return path


def sample_host(stop, output):
    # Windows performance data is optional. Do not equate commit usage with paging.
    cmd = """$m=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
    $p=Get-Process -Name 'basalt*' -ErrorAction SilentlyContinue
    [pscustomobject]@{pages_in_s=$m.PagesInputPersec; pages_out_s=$m.PagesOutputPersec;
    available_mib=$m.AvailableMBytes;basalt_working_set=($p | Measure-Object WorkingSet64 -Sum).Sum} | ConvertTo-Json -Compress"""
    while not stop.is_set():
        try:
            row = json.loads(
                subprocess.check_output(
                    ["powershell.exe", "-NoProfile", "-Command", cmd],
                    timeout=12,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            )
            row.update(epoch=time.time(), **placement())
            with output.open("a") as f:
                print(json.dumps(row), file=f)
        except (OSError, ValueError, subprocess.SubprocessError):
            return
        stop.wait(3)


def qualify(info, root):
    width = info["workers"]
    print("Checking", width, "worker(s), placement", placement(), flush=True)
    candidate = None
    for task in ("interaction", "linear"):
        for arm in ("C", "D"):
            path = smoke(arm, task)
            if task == "interaction" and arm == "C":
                candidate = path
    # Prefer the same challenged control as the reference if locally available.
    for p in sorted(Path("runs").glob("smoke4-A-*/report.md")):
        cfg = json.loads(p.with_name("config.json").read_text())
        if cfg["truth"] == "x*z+y-1":
            candidate = p.parent
            break
    for repeat in range(2):
        for short in (True, False):
            for thinking in (False, True):
                for n in (1, 2, 4):
                    if n > width:
                        continue
                    data = batch(candidate, n, thinking, 3, backend=basalt, short=short)
                    rows = data["rows"]
                    peak = max((s["slots"] for s in data["samples"]), default=0)
                    print(
                        repeat,
                        "short" if short else "ballot",
                        "D" if thinking else "C",
                        n,
                        round(data["tps"], 1),
                        "tok/s",
                        peak,
                        "slots",
                        sum(r["valid"] for r in rows),
                        "accepted",
                        flush=True,
                    )
                    with (root / "bench.jsonl").open("a") as f:
                        print(json.dumps(data), file=f)
                    if any(
                        not r["json_fields"]
                        or not r["mode_verified"]
                        or r["finish"] != "stop"
                        or r["reasoning"] is None
                        for r in rows
                    ):
                        raise RuntimeError(
                            "Incomplete benchmark generation or invalid mode"
                        )
                    if not short and (peak < n or (n > 1 and data["overlap"] <= 0)):
                        raise RuntimeError("Concurrent decoding not demonstrated")
    if basalt.validate() != info:
        raise RuntimeError("Session changed")
    proof = {"passed": ["C", "D"], "session": info, "evidence": str(root)}
    tmp = root / "proof.tmp"
    tmp.write_text(json.dumps(proof))
    tmp.replace(basalt.PROOF)
    print("Control qualification passed. Official runs still require manual START.")


if __name__ == "__main__":
    info = basalt.validate()
    root = Path("runs") / f"qualification-{time.time_ns()}"
    root.mkdir()
    (root / "session.json").write_text(json.dumps(info))
    stop = threading.Event()
    sampler = threading.Thread(
        target=sample_host, args=(stop, root / "memory.jsonl"), daemon=True
    )
    sampler.start()
    try:
        qualify(info, root)
    finally:
        stop.set()
        sampler.join(15)
