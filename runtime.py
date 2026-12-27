"""One local llama.cpp slot. No tools, remote providers or proxy discovery."""
import json
import os
import subprocess
import time
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request

MODEL = "Qwen3-8B-Q6_K.gguf"
SERVER_FILE = Path(__file__).with_name('.agora-server')
SERVER = os.environ.get('AGORA_SERVER') or (SERVER_FILE.read_text().strip() if SERVER_FILE.exists() else 'llama-server')
URL = "http://127.0.0.1:18461"
OPTIONS = ["-m", MODEL, "--alias", MODEL, "--host", "127.0.0.1", "--port", "18461",
           "--offline", "--no-webui", "--no-slots", "-ngl", "99", "-fa", "on",
           "-np", "1", "-c", "16384", "--reasoning", "off"]
SAMPLING = dict(temperature=0.6, top_p=0.9, top_k=20)
http = build_opener(ProxyHandler({}))


def ready():
    try:
        with http.open(URL + "/v1/models", timeout=2) as r:
            return json.load(r)["data"][0]["id"] == MODEL
    except OSError:
        return False


def boot():
    if ready():
        return None
    with open("engine.log", "a") as log:
        proc = subprocess.Popen(["wsl.exe", "-d", "Ubuntu-24.04", "-e", SERVER, *OPTIONS],
                                stdout=log, stderr=log)
    for _ in range(180):
        if proc.poll() is not None:
            break
        if ready():
            return proc
        time.sleep(1)
    raise RuntimeError("Local model unavailable. See engine.log")


def generate(prompt, limit, seed, callback=lambda s: None, schema=None, *, endpoint=URL, model=MODEL, timeout=180):
    data = dict(model=model, messages=[dict(role="user", content=prompt)],
                max_tokens=limit, seed=seed, stream=True, stream_options={"include_usage": True},
                chat_template_kwargs={"enable_thinking": False}, **SAMPLING)
    if endpoint != URL:
        data["timings_per_token"] = True
    if schema:
        data["response_format"] = dict(type="json_schema", json_schema=dict(name="turn", schema=schema))
    request = Request(endpoint + "/v1/chat/completions", json.dumps(data).encode(),
                      {"Content-Type": "application/json"})
    start = time.monotonic()
    first = last = None
    answer = ""
    usage = timings = finish = None
    with http.open(request, timeout=timeout) as stream:
        for line in stream:
            if not line.startswith(b"data: ") or line.strip() == b"data: [DONE]":
                continue
            obj = json.loads(line[6:])
            usage = obj.get("usage") or usage
            timings = obj.get("timings") or timings
            for choice in obj.get("choices", []):
                finish = choice.get('finish_reason') or finish
                delta = choice['delta'].get('content')
                if not delta:
                    continue
                last = time.monotonic()
                first = first or last
                answer += delta
                if endpoint == URL:
                    callback(answer)
                else:
                    callback(answer,timings or {})
    if not usage or not 0 < usage["completion_tokens"] <= limit:
        raise RuntimeError("Unverified token count. Stopping to protect budget.")
    return dict(finish=finish, raw=answer, tokens=usage["completion_tokens"], inputs=usage["prompt_tokens"],
                first=(first or start)-start, last=(last or start)-start,
                seconds=time.monotonic()-start, timings=timings, seed=seed, limit=limit)


if __name__ == "__main__":
    boot()
    result = generate("Explain in 100 words how to distinguish a quadratic from a linear function using finite differences.", 144, 123)
    Path("benchmark.json").write_text(json.dumps(result, indent=2))
    print(result)

