"""One local llama.cpp slot. No tools, remote providers or proxy discovery."""

import json
import os
import subprocess
import time
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

MODEL = "Qwen3-8B-Q6_K.gguf"
SERVER_FILE = Path(__file__).with_name(".agora-server")
SERVER = os.environ.get("AGORA_SERVER") or (
    SERVER_FILE.read_text().strip() if SERVER_FILE.exists() else "llama-server"
)
URL = "http://127.0.0.1:18461"
OPTIONS = [
    "-m",
    MODEL,
    "--alias",
    MODEL,
    "--host",
    "127.0.0.1",
    "--port",
    "18461",
    "--offline",
    "--no-webui",
    "--no-slots",
    "-ngl",
    "99",
    "-fa",
    "on",
    "-np",
    "1",
    "-c",
    "16384",
    "--reasoning",
    "off",
]
LOGS = Path("runs/logs")
SAMPLING = {"temperature": 0.6, "top_p": 0.9, "top_k": 20}
http = build_opener(ProxyHandler({}))


def ready():
    try:
        with http.open(URL + "/v1/models", timeout=2) as r:
            return json.load(r)["data"][0]["id"] == MODEL
    except OSError:
        return False


def open_log(name):
    LOGS.mkdir(parents=True, exist_ok=True)
    return (LOGS / name).open("a")


def boot():
    if ready():
        return None
    with open_log("engine.log") as log:
        proc = subprocess.Popen(
            ["wsl.exe", "-d", "Ubuntu-24.04", "-e", SERVER, *OPTIONS],
            stdout=log,
            stderr=log,
        )
    for _ in range(180):
        if proc.poll() is not None:
            break
        if ready():
            return proc
        time.sleep(1)
    raise RuntimeError("Local model unavailable. See runs/logs/engine.log")


def response_format(schema):
    return {"type": "json_schema", "json_schema": {"name": "turn", "schema": schema}}


def generate(
    prompt,
    limit,
    seed,
    callback=lambda *args: None,
    schema=None,
    *,
    endpoint=URL,
    model=MODEL,
    timeout=180,
    thinking=None,
    basalt_controls=None,
):
    data = dict(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=limit,
        seed=seed,
        stream=True,
        stream_options={"include_usage": True},
        chat_template_kwargs={"enable_thinking": False},
        **SAMPLING,
    )
    if endpoint != URL:
        data["timings_per_token"] = True
    if thinking is not None:
        data["chat_template_kwargs"]["enable_thinking"] = thinking
        data["reasoning_budget_tokens"] = max(1, limit - 256) if thinking else 0
        data["cache_prompt"] = False
    if schema:
        data["response_format"] = response_format(schema)
    if basalt_controls:
        for field in ("chat_template_kwargs", "timings_per_token", "cache_prompt"):
            data.pop(field, None)
        data.update(basalt_controls(thinking, limit))
    request = Request(
        endpoint + "/v1/chat/completions",
        json.dumps(data).encode(),
        {"Content-Type": "application/json"},
    )
    start = time.monotonic()
    first = last = None
    answer = ""
    hidden = ""
    reasoning_start = visible_start = None
    usage = timings = finish = None
    done = False
    with http.open(request, timeout=timeout) as stream:
        for line in stream:
            if line.strip() == b"data: [DONE]":
                done = True
                break
            if not line.startswith(b"data: "):
                continue
            obj = json.loads(line[6:])
            if obj.get("error") or (basalt_controls and obj.get("model") != model):
                raise RuntimeError("Generation failed or unexpected model")
            if basalt_controls and obj.get("prompt_progress") and not first:
                callback("", {"phase": "Processing prompt"})
            usage = obj.get("usage") or usage
            timings = obj.get("timings") or timings
            for choice in obj.get("choices", []):
                finish = choice.get("finish_reason") or finish
                part = choice["delta"]
                if thinking is not None and part.get("reasoning_content"):
                    if not thinking:
                        raise RuntimeError("Unexpected reasoning")
                    hidden += part["reasoning_content"]
                    last = time.monotonic()
                    first = first or last
                    reasoning_start = reasoning_start or last
                    callback("", dict(timings or {}, phase="Reasoning"))
                delta = part.get("content")
                if not delta:
                    continue
                last = time.monotonic()
                first = first or last
                answer += delta
                if thinking is not None:
                    visible_start = visible_start or last
                    if "<think>" in answer or "</think>" in answer:
                        raise RuntimeError("Unseparated reasoning")
                    callback(answer, dict(timings or {}, phase="Structured answer"))
                elif endpoint == URL:
                    callback(answer)
                else:
                    callback(answer, timings or {})
    if basalt_controls and (
        not done
        or not usage
        or usage.get("total_tokens")
        != usage["prompt_tokens"] + usage["completion_tokens"]
    ):
        raise RuntimeError("Incomplete Basalt stream or usage")
    if not usage or not 0 < usage["completion_tokens"] <= limit:
        raise RuntimeError("Unverified token count. Stopping to protect budget.")
    extra = {}
    if thinking is not None:

        def count(fragment):
            if not fragment:
                return 0
            req = Request(
                endpoint + "/tokenize",
                json.dumps({"content": fragment, "add_special": False}).encode(),
                {"Content-Type": "application/json"},
            )
            with http.open(req, timeout=10) as res:
                return len(json.load(res)["tokens"])

        details = usage.get("completion_tokens_details") or {}
        if basalt_controls:
            n = details.get("reasoning_tokens")
            if (
                type(n) != int
                or not 0 <= n <= usage["completion_tokens"]
                or (n > 0) != bool(hidden)
            ):
                raise RuntimeError("Unverified Basalt reasoning accounting")
        extra = {
            "reasoning": details.get("reasoning_tokens"),
            "wrap_up": details.get("reasoning_wrap_up"),
            "reasoning_est": count(hidden),
            "visible_est": count(answer),
            "mode_verified": bool(hidden) == thinking,
            "reasoning_seconds": (visible_start or last) - reasoning_start
            if reasoning_start
            else 0,
            "answer_start": visible_start - start if visible_start else None,
        }
    return dict(
        **extra,
        finish=finish,
        raw=answer,
        tokens=usage["completion_tokens"],
        inputs=usage["prompt_tokens"],
        first=(first or start) - start,
        last=(last or start) - start,
        seconds=time.monotonic() - start,
        timings=timings,
        seed=seed,
        limit=limit,
    )


if __name__ == "__main__":
    boot()
    result = generate(
        "Explain in 100 words how to distinguish a quadratic from a linear function using finite differences.",
        144,
        123,
    )
    Path("runs").mkdir(exist_ok=True)
    Path("runs/benchmark.json").write_text(json.dumps(result, indent=2))
    print(result)
