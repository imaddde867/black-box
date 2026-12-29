"""Loopback-only Basalt 0.11.0 transport and qualification identity."""

import hashlib
import json
import os
import runpy
import threading
from functools import cache, partial
from pathlib import Path

import runtime

URL = "http://127.0.0.1:18464"
MODEL = "agora-qwen4-nvfp4"
PACK = "Qwen4-35B-A3B-NVFP4.basalt"
SHA = "09bc931b1a7b8e2544fcc2b9d8c567f72e778fd4b4cbad0d7c21f7a74e3d07c0"
VERSION = "0.11.0"
CTX = 8192
SESSION = Path("runs/basalt-session.json")
PROOF = Path("runs/basalt-qualified.json")


def request(route, body=None):
    if not route.startswith("/"):
        raise ValueError("Invalid local route")
    req = runtime.Request(
        URL + route,
        None if body is None else json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )
    with runtime.http.open(req, timeout=15) as response:
        return json.load(response)


def reasoning_limit(limit):
    # Qwen4 control ballots exceeded 381 visible tokens. Only the
    # vote has a 660-token first attempt and a 390-token length retry.
    room = {660: 480, 390: 320}.get(limit, 256)
    return max(1, limit - room)


def controls(thinking, limit):
    return {
        "reasoning_effort": "high" if thinking else "none",
        "reasoning_budget_tokens": reasoning_limit(limit) if thinking else 0,
        "return_progress": True,
    }


_encoder_lock = threading.Lock()


def encoder():
    # runpy temporarily registers a module. Concurrent first loads race
    # during dataclass initialization, even with functools.cache.
    with _encoder_lock:
        return _load_encoder()


@cache
def _load_encoder():
    # The release's self-contained encoder provides the exact special-token boundaries.
    src = (
        Path(os.environ["LOCALAPPDATA"])
        / "Agora"
        / "basalt"
        / f"basalt-v{VERSION}-windows-x64"
        / "serve"
        / "models"
        / "qwen4_encoding.py"
    )
    try:
        source = src.read_bytes()
    except (PermissionError, FileNotFoundError):
        src = Path("runs/qwen4_encoding.py")
        source = src.read_bytes()
    if (
        hashlib.sha256(source).hexdigest()
        != "23472038a0a350f80821e792daffb69695a9558bed0c55d731a947b88a193375"
    ):
        raise RuntimeError("Unexpected Basalt template encoder")
    return runpy.run_path(str(src))["Qwen4ChatEncoder"]()


def segments(messages, thinking):
    return encoder().encode(
        messages,
        None,
        enable_thinking=thinking,
        reasoning_effort="high" if thinking else "off",
        add_generation_prompt=True,
    )


def count(text, schema, thinking, limit):
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": text}],
        "response_format": runtime.response_format(schema),
        **controls(thinking, limit),
    }
    rendered = request("/apply-template", body)["prompt"]
    chunks = segments(body["messages"], thinking)
    if rendered != "".join(c.text for c in chunks) or text not in rendered:
        raise ValueError("Basalt template or effort mismatch")
    return sum(
        len(
            request(
                "/tokenize",
                {"content": chunk.text, "parse_special": chunk.allow_special},
            )["tokens"]
        )
        for chunk in chunks
        if chunk.text
    )


def preflight(text, schema, thinking, limit):
    n = count(text, schema, thinking, limit)
    if n <= 0 or n + limit > CTX:
        raise ValueError("Basalt context overflow. No history trimmed")
    return n


def engine(thinking):
    return partial(
        runtime.generate,
        endpoint=URL,
        model=MODEL,
        thinking=thinking,
        timeout=240,
        basalt_controls=controls,
    )


def slots():
    return [
        s for s in request("/slots") if s["is_processing"] and s["state"] != "preempted"
    ]


def configured(cfg):
    opts = cfg.get("options", {})
    return (
        cfg.get("model") == MODEL
        and cfg.get("build") == VERSION
        and opts.get("sha256") == SHA
        and opts.get("version") == VERSION
        and opts.get("binary", "").lower()
        == "f9607dbf2e8f905bdaba8405bfe109c1b00009e17519738dc77a17f850c22fb6"
        and opts.get("archive", "").lower()
        == "9858b53058cb57808cb44b49049cc90360767dee3efe430eceeefa06fdb1db65"
        and opts.get("answer_room") == 256
        and opts.get("wrap") == "bare"
        and opts.get("workers") in (1, 2, 4)
        and opts.get("context") == CTX
        and opts.get("kv") == "int8"
        and opts.get("spec") == 0
        and opts.get("reserve") in (700, 1200)
    )


def validate(official=False, *, probe=False):
    info = json.loads(SESSION.read_text(encoding="utf-8-sig"))
    check = info
    if probe:
        if (
            official
            or info["workers"] != 1
            or info["kv"] not in ("fp16", "int8")
            or info["spec"] not in (0, 8)
        ):
            raise ValueError("Unexpected tuning session")
        check = dict(info, kv="int8", spec=0)
    if not configured({"model": MODEL, "build": VERSION, "options": check}):
        raise ValueError("Unrecognized Basalt installation")
    if os.name == "nt":
        import ctypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = kernel.OpenProcess(0x1000, False, info["pid"])
        if not handle:
            raise RuntimeError("Managed Basalt process is absent")
        kernel.CloseHandle(ctypes.c_void_p(handle))
    props = request("/props")
    if (
        str(props["basalt"]["version"]).lstrip("v") != VERSION
        or "qwen4 encoder" not in props["chat_template"]
        or props["model_alias"] != MODEL
        or Path(props["model_path"]).name != PACK
        or props["default_generation_settings"]["n_ctx"] != CTX
        or props["total_slots"] < info["workers"]
        or props["is_sleeping"]
        or request("/api/monitor")["capacity"] != 0
        or MODEL not in [m["id"] for m in request("/v1/models")["data"]]
    ):
        raise RuntimeError(
            "Wrong engine, pack, context, slots or privacy configuration"
        )
    if slots():
        raise RuntimeError("Basalt busy")
    if official:
        proof = json.loads(PROOF.read_text())
        if proof.get("session") != info or proof.get("passed") != ["C", "D"]:
            raise RuntimeError(
                "Complete both controls in the current Basalt session first"
            )
    return info
