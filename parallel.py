"""Four independent streams sharing a single local CUDA model."""

import ctypes
import json
import os
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import URLError

import runtime

URL = "http://127.0.0.1:18462"
MODEL = os.getenv("AGORA_MODEL", runtime.MODEL)
OPTIONS = [
    "-m",
    MODEL,
    "--alias",
    MODEL,
    "--host",
    "127.0.0.1",
    "--port",
    "18462",
    "--offline",
    "--no-webui",
    "-ngl",
    "99",
    "-fa",
    "on",
    "-np",
    "4",
    "-cb",
    "-c",
    "24576",
    "--no-kv-unified",
    "-ctk",
    "q8_0",
    "-ctv",
    "q8_0",
    "--reasoning",
    "off",
]


def get(path):
    with runtime.http.open(URL + path, timeout=3) as r:
        return json.load(r)


def boot():
    try:
        info = get("/props")
    except URLError:
        if runtime.ready():
            raise RuntimeError("Stop the single-slot engine with legacy\\Stop-Agora.ps1 first")
        with runtime.open_log("parallel.log") as out:
            proc = subprocess.Popen(
                ["wsl.exe", "-d", "Ubuntu-24.04", "-e", runtime.SERVER, *OPTIONS],
                stdout=out,
                stderr=out,
            )
        for _ in range(180):
            if proc.poll() is not None:
                raise RuntimeError("See runs/logs/parallel.log")
            time.sleep(1)
            try:
                info = get("/props")
                break
            except URLError:
                continue
        else:
            raise TimeoutError("GPU startup")
    if get("/v1/models")["data"][0]["id"] != MODEL or info["total_slots"] != 4:
        raise RuntimeError("Unexpected server or model on 18462")
    size = info["default_generation_settings"]["n_ctx"]
    if size < 6144:
        raise RuntimeError("Insufficient context")
    return size


def infer(prompt, limit, seed, callback=lambda s, t: None, schema=None):
    return runtime.generate(
        prompt, limit, seed, callback, schema, endpoint=URL, model=MODEL, timeout=90
    )


def resources(power=False):
    gpu = subprocess.check_output(
        [
            "nvidia-smi",
            "--query-gpu=memory.used,utilization.gpu"
            + (",power.draw" if power else ""),
            "--format=csv,noheader,nounits",
        ],
        text=True,
        timeout=4,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    parts = gpu.splitlines()[0].split(",")
    vram, load = map(int, parts[:2])
    mem = (ctypes.c_ulonglong * 8)()
    mem[0] = 64
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))
    sample = {"vram": vram, "load": load, "ram": round((mem[1] - mem[2]) / 2**30, 2)}
    if power:
        sample["available"] = round(mem[2] / 2**30, 2)
        if parts[2].strip().replace(".", "", 1).isdigit():
            sample["watts"] = float(parts[2])
    return sample


def token_count(text, thinking=False):
    """Use the same local chat template and tokenizer as generation."""

    def post(path, **body):
        req = runtime.Request(
            URL + path, json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        with runtime.http.open(req, timeout=15) as result:
            return json.load(result)

    formatted = post(
        "/apply-template",
        messages=[{"role": "user", "content": text}],
        chat_template_kwargs={"enable_thinking": thinking},
    )["prompt"]
    return len(
        post("/tokenize", content=formatted, add_special=True, parse_special=True)[
            "tokens"
        ]
    )


def preflight(text, limit, thinking=False):
    n = token_count(text, thinking) if thinking else token_count(text)
    if n + limit > 6144:
        raise ValueError(
            f"Context overflow: {n} prompt + {limit} reserved > 6144. Stopped without trimming."
        )
    return n


def bench(n):
    barrier = threading.Barrier(n)
    start = time.monotonic()

    def worker(i):
        prompt = f"Trial {n} scientist {i}. " + " ".join(
            f"Sample {j}: {j * i + n}." for j in range(48)
        )
        barrier.wait(timeout=10)
        t = time.monotonic() - start
        result = infer(
            prompt + " Write 500 words on experimental design.", 160, 730 + i
        )
        result.pop("raw")
        return dict(start=t, **result)

    samples = []
    with ThreadPoolExecutor(n) as pool:
        futures = [pool.submit(worker, i) for i in range(n)]
        while not all(f.done() for f in futures):
            samples.append(
                dict(**resources(), busy=sum(s["is_processing"] for s in get("/slots")))
            )
            time.sleep(0.16)
        rows = [f.result() for f in futures]
    elapsed = max(r["start"] + r["seconds"] for r in rows) - min(
        r["start"] for r in rows
    )
    overlap = min(r["start"] + r["last"] for r in rows) - max(
        r["start"] + r["first"] for r in rows
    )
    return {
        "n": n,
        "elapsed": elapsed,
        "overlap": overlap,
        "tps": sum(r["tokens"] for r in rows) / elapsed,
        "peaks": {k: max(s[k] for s in samples) for k in samples[0]},
        "rows": rows,
    }


if __name__ == "__main__":
    ctx = boot()
    print("Context per slot", ctx, flush=True)
    data = [bench(i) for i in (1, 2, 4)]
    Path("runs").mkdir(exist_ok=True)
    Path("runs/parallel-bench.json").write_text(json.dumps(data, indent=2))
    for b in data:
        print(b["n"], b["tps"], b["overlap"], b["peaks"])
