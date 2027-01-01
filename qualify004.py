"""Local-only qualification. Never opens an official run or sends START."""

import ctypes as c
import json
import re
import subprocess
import sys
import threading
import time
from itertools import product
from pathlib import Path
from urllib.request import Request

import basalt
import factorial
import runtime
from archive import load
from bench004 import batch


def placement():
    """Only numeric placement and performance counters. Omit prompts and request logs."""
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
                "basalt_gpu_expert_slots",
                "basalt_expert_lookups_total",
                "basalt_experts_spilled",
                "basalt_prompt_tokens_total",
                "basalt_generation_tokens_total",
                "basalt_prompt_seconds_total",
                "basalt_decode_seconds_total",
                "basalt_prefix_cache_hit_tokens_total",
            )
        ):
            name = line.split("{")[0].split()[0]
            m = re.search(r'(?:tier|part)="([a-zA-Z0-9_-]+)"', line)
            out[name + ("_" + m[1] if m else "")] = float(line.split()[-1])
    return out


def pci_sample():
    """Device-wide instantaneous rates from NVIDIA. Zero is distinct from unavailable."""
    try:
        nv = c.CDLL("nvml.dll")
        if nv.nvmlInit_v2():
            return {}
        try:
            dev = c.c_void_p()
            if nv.nvmlDeviceGetHandleByIndex_v2(0, c.byref(dev)):
                return {}
            sample = {}
            for i, label in enumerate(("pcie_tx_kbs", "pcie_rx_kbs")):
                n = c.c_uint()
                if not nv.nvmlDeviceGetPcieThroughput(dev, i, c.byref(n)):
                    sample[label] = n.value
            return sample
        finally:
            nv.nvmlShutdown()
    except (OSError, AttributeError):
        return {}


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
            row.update(epoch=time.time(), **placement(), **pci_sample())
            with output.open("a") as f:
                print(json.dumps(row), file=f)
        except (OSError, ValueError, subprocess.SubprocessError):
            return
        stop.wait(3)


def known_controls():
    """Completed 004-A controls on the interaction task, earliest first."""
    for report in sorted(Path("runs").glob("smoke4-A-*/report.md")):
        config = json.loads(report.with_name("config.json").read_text())
        if config["truth"] == "x*z+y-1":
            yield report.parent


def check_batch(data, n, short, peak):
    """Stop qualification on incomplete output, prefix reuse or missing concurrency."""
    if any(
        not r["json_fields"]
        or not r["mode_verified"]
        or r["finish"] != "stop"
        or r["reasoning"] is None
        for r in data["rows"]
    ):
        raise RuntimeError("Incomplete benchmark generation or invalid mode")
    if data["delta"].get("basalt_prefix_cache_hit_tokens_total", 0) > 0:
        raise RuntimeError("Unexpected shared prefix reuse")
    if short:
        return
    decoding = max((s["decoding"] for s in data["samples"]), default=0)
    if peak < n or (n > 1 and (data["overlap"] <= 0 or decoding < n)):
        raise RuntimeError("Concurrent decoding not demonstrated")


def qualify(info, root):
    width = info["workers"]
    print("Checking", width, "worker(s), placement", placement(), flush=True)
    controls = {
        (task, arm): smoke(arm, task)
        for task in ("interaction", "linear")
        for arm in ("C", "D")
    }
    # Prefer the same challenged control as the reference if locally available.
    candidate = next(known_controls(), controls["interaction", "C"])
    widths = [n for n in (1, 2, 4) if n <= width]
    for repeat, short, thinking, n in product(
        range(2), (True, False), (False, True), widths
    ):
        before = placement()
        data = batch(candidate, n, thinking, 3, backend=basalt, short=short)
        after = placement()
        data["placement"] = after
        data["delta"] = {
            k: v - before[k] for k, v in after.items() if "_total" in k and k in before
        }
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
            sum(r["valid"] for r in data["rows"]),
            "accepted",
            flush=True,
        )
        with (root / "bench.jsonl").open("a") as f:
            print(json.dumps(data), file=f)
        check_batch(data, n, short, peak)
    if basalt.validate() != info:
        raise RuntimeError("Session changed")
    proof = {"passed": ["C", "D"], "session": info, "evidence": str(root)}
    tmp = root / "proof.tmp"
    tmp.write_text(json.dumps(proof))
    tmp.replace(basalt.PROOF)
    print("Control qualification passed. Official runs still require manual START.")


def probe_ballots(root):
    """Repeat single-worker ballots to compare engine settings. Grants no proof."""
    candidate = next(known_controls())
    for thinking, i in product((False, True), range(3)):
        data = batch(candidate, 1, thinking, 3, backend=basalt, short=False)
        data["placement"] = placement()
        with (root / "probe.jsonl").open("a") as f:
            print(json.dumps(data), file=f)
        r = data["rows"][0]
        print(
            root,
            thinking,
            i,
            round(data["tps"], 1),
            r["finish"],
            r["mode_verified"],
            r["valid"],
            flush=True,
        )
        if not r["mode_verified"] or r["finish"] != "stop" or not r["json_fields"]:
            raise RuntimeError("Probe failed")


if __name__ == "__main__":
    probe = sys.argv[1:] == ["--probe"]
    if sys.argv[1:] and not probe:
        raise SystemExit("Use no arguments for qualification or --probe for tuning")
    info = basalt.validate(probe=probe)
    root = Path("runs") / f"qualification-{time.time_ns()}"
    root.mkdir()
    (root / "session.json").write_text(json.dumps(info))
    stop = threading.Event()
    sampler = threading.Thread(
        target=sample_host, args=(stop, root / "memory.jsonl"), daemon=True
    )
    sampler.start()
    try:
        if probe:
            probe_ballots(root)
        else:
            qualify(info, root)
    finally:
        stop.set()
        sampler.join(15)
