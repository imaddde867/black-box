"""Synthetic audit fixtures and Basalt transport contracts. No hardware needed."""

import io
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from time import sleep
from types import SimpleNamespace
from unittest.mock import patch

import basalt
import factorial
import parallel
import protocol
import runtime
from agents import SEED, TIE
from mathbox import CONTROL, key


class Integrity(unittest.TestCase):
    def simulate(self, scenario, workers=4):
        cfg = protocol.Settings(verify="explicit", scale=3)
        events = []
        config = {
            "settings": asdict(cfg),
            "seed": SEED,
            "tie_seed": TIE,
            "plan": protocol.PLAN,
            "model": runtime.MODEL,
            "build": "b11721-ff5a23376",
            "options": parallel.OPTIONS,
            "sampling": runtime.SAMPLING,
            "four": "A",
            "reserve": 256,
        }

        def generate(text, cap, seed, live, schema):
            wave, remainder = divmod(seed - SEED, 100)
            target = wave == 7 and remainder < 2
            if scenario == "timeout" and target:
                raise TimeoutError
            cut = scenario == "all" or (
                target
                and (scenario == "cut" or (scenario == "recover" and remainder == 0))
            )
            fields = schema["properties"]
            payload = {
                "to": fields["to"]["enum"][0],
                "formula": "1",
                "tests": [],
                "note": "observation",
            }
            if wave == 3:
                payload.update(confidence=45, contradictions="none")
            if wave == 7:
                payload.update(changed=False, evidence="test")
            if target and scenario == "abstain":
                payload["formula"] = "ABSTAIN"
            if target and scenario == "reject":
                payload["formula"] = "sin(x)"
            return {
                "finish": "length" if cut else "stop",
                "tokens": cap if cut else 40,
                "inputs": 100,
                "raw": json.dumps(payload),
                "seconds": 0.1,
                "mode_verified": True,
                "reasoning_est": 0,
                "limit": cap,
                "seed": seed,
            }

        with patch.object(parallel, "token_count", return_value=100):
            result = protocol.execute(
                CONTROL,
                cfg,
                {"points": [], "scores": []},
                lambda kind, **data: events.append(dict(kind=kind, **data)),
                lambda: None,
                lambda *a: None,
                infer=generate,
                thinking=False,
                workers=workers,
            )
        return events, result, config

    def test_original_false_positive(self):
        events, r, cfg = self.simulate("wrong")
        calls = [c for e in events for c in e.get("calls", [])]
        self.assertEqual(len(calls), 28)
        for c in calls:
            c["finish"] = "length"
        d = factorial.diagnostics(events, r, cfg)
        self.assertTrue(d["mode_verified"] and d["accounting_verified"])
        self.assertEqual(d["truncated"], 28)
        self.assertFalse(d["requests_complete"] or d["eligible"] or d["verified"])

    def test_invalid_mode_metadata(self):
        events, r, cfg = self.simulate("wrong")
        call = events[2]["calls"][0]
        call.pop("mode_verified")
        self.assertFalse(factorial.audit(events, r, cfg)["eligible"])
        call.update(mode_verified=True, reasoning=call["tokens"] + 1)
        self.assertFalse(factorial.audit(events, r, cfg)["accounting_verified"])

    def test_interrupted_archive(self):
        events, _, _ = self.simulate("wrong")
        self.assertIn("6/7 waves", factorial.archive_warning(events[:-2]))
        self.assertIn(
            "Failed", factorial.archive_warning(events + [{"kind": "failure"}])
        )
        self.assertFalse(factorial.archive_warning(events))

    def test_frozen_polynomial_boundary(self):
        self.assertIsNone(key("(x + y)/2"))
        self.assertEqual(key("x" + " " * 119), key("x"))
        self.assertIsNone(key("x" + " " * 121))
        self.assertIsNone(key("x**5"))

    def test_all_cut(self):
        events, r, cfg = self.simulate("all")
        d = factorial.diagnostics(events, r, cfg)
        self.assertEqual(d["unresolved_requests"], 28)
        self.assertEqual(
            d["truncated"], 32
        )  # four ballot retries also reach their ceiling
        self.assertFalse(d["verified"])
        for release in events:
            if release["kind"] == "release":
                release["calls"] = release["calls"][:4]
        self.assertFalse(factorial.audit(events, r, cfg)["eligible"])

    def test_recovery(self):
        d = factorial.diagnostics(*self.simulate("recover"))
        self.assertTrue(d["eligible"])
        self.assertEqual((d["truncated"], d["recovered_retries"]), (1, 1))
        for scenario in ("timeout", "cut"):
            self.assertFalse(factorial.audit(*self.simulate(scenario))["eligible"])

    def test_scientific_failures(self):
        for scenario in ("abstain", "reject", "wrong"):
            d = factorial.audit(*self.simulate(scenario))
            self.assertTrue(d["eligible"])
            self.assertEqual(d["explicit_abstentions"], int(scenario == "abstain"))
            self.assertEqual(d["invalid_ballots"], int(scenario == "reject"))
            self.assertEqual(d["parser_rejections"], 2 if scenario == "reject" else 0)

    def test_each_gate(self):
        for workers in (1, 2, 4):
            events, r, cfg = self.simulate("wrong", workers)
            self.assertTrue(factorial.audit(events, r, cfg)["verified"])
            self.assertFalse(
                factorial.audit(events, dict(r, inputs=0), cfg)["eligible"]
            )
            self.assertFalse(
                factorial.audit(events, r, dict(cfg, four="B"))["mode_verified"]
            )
            self.assertFalse(
                factorial.audit(events, r, dict(cfg, seed=0))["configuration_verified"]
            )
            events[2]["turns"][0]["who"] = "Nova"
            self.assertFalse(factorial.audit(events, r, cfg)["protocol_complete"])


class BasaltAPI(unittest.TestCase):
    def test_basalt_vote_room(self):
        for limit, reasoning in [(660, 180), (390, 70), (750, 494), (870, 614)]:
            self.assertEqual(
                basalt.controls(True, limit)["reasoning_budget_tokens"], reasoning
            )
            self.assertEqual(
                basalt.controls(False, limit)["reasoning_budget_tokens"], 0
            )

    def test_contract(self):
        for thinking in [False, True]:
            self.check_stream(thinking)

    def check_stream(self, thinking):
        sent = []
        live = []

        def fake(req, **kw):
            body = json.loads(req.data)
            if req.full_url.endswith("/tokenize"):
                return io.BytesIO(b'{"tokens":[3]}')
            sent.append(body)
            deltas = [{"reasoning_content": "NEVER STORE"}] if thinking else []
            deltas.append({"content": "{}"})
            chunks = [
                {
                    "model": basalt.MODEL,
                    "choices": [{"delta": d, "finish_reason": None}],
                }
                for d in deltas
            ]
            chunks.append(
                {
                    "model": basalt.MODEL,
                    "choices": [{"delta": {}, "finish_reason": "stop"}],
                }
            )
            chunks.append(
                {
                    "model": basalt.MODEL,
                    "choices": [],
                    "usage": {
                        "prompt_tokens": 5,
                        "completion_tokens": 10,
                        "total_tokens": 15,
                        "completion_tokens_details": {
                            "reasoning_tokens": 4 if thinking else 0
                        },
                    },
                }
            )
            return io.BytesIO(
                b"".join(b"data: " + json.dumps(x).encode() + b"\n" for x in chunks)
                + b"data: [DONE]\n"
            )

        with patch.object(runtime.http, "open", fake):
            r = basalt.engine(thinking)(
                "probe", 660, 7, lambda *a: live.append(a), {"type": "object"}
            )
        self.assertNotIn("NEVER STORE", str((live, r)))
        self.assertEqual(sent[0]["reasoning_effort"], "high" if thinking else "none")
        self.assertNotIn("chat_template_kwargs", sent[0])
        self.assertEqual(r["reasoning"], 4 if thinking else 0)
        self.assertEqual(r["tokens"], 10)
        self.assertTrue(r["mode_verified"])

    def test_template_includes_schema(self):
        with (
            patch.object(
                basalt,
                "request",
                side_effect=[{"prompt": "test"}, {"tokens": [0] * 8000}],
            ) as send,
            patch.object(
                basalt,
                "segments",
                return_value=[SimpleNamespace(text="test", allow_special=False)],
            ),
            self.assertRaises(ValueError),
        ):
            basalt.preflight("test", {"type": "object"}, True, 660)
        self.assertIn("response_format", send.call_args_list[0].args[1])

    def test_encoder_first_wave(self):
        def load_module(_):
            sleep(0.02)
            return {"Qwen4ChatEncoder": object}

        basalt._load_encoder.cache_clear()
        self.addCleanup(basalt._load_encoder.cache_clear)
        with (
            patch("os.environ", {"LOCALAPPDATA": "."}),
            patch("pathlib.Path.read_bytes", return_value=b"fixture"),
            patch("basalt.hashlib.sha256") as digest,
            patch("runpy.run_path", side_effect=load_module) as load,
            ThreadPoolExecutor(4) as pool,
        ):
            digest.return_value.hexdigest.return_value = (
                "23472038a0a350f80821e792daffb69695a9558bed0c55d731a947b88a193375"
            )
            objects = list(pool.map(lambda _: basalt.encoder(), range(4)))
            self.assertTrue(all(x is objects[0] for x in objects))
            load.assert_called_once()

    @patch.dict("os.environ", {"LOCALAPPDATA": "."})
    def test_private_encoder_fallback_checks_digest(self):
        basalt._load_encoder.cache_clear()
        with (
            patch(
                "pathlib.Path.read_bytes", side_effect=[PermissionError(), b"modified"]
            ) as read,
            patch("runpy.run_path") as execute,
            self.assertRaisesRegex(RuntimeError, "Unexpected Basalt template"),
        ):
            basalt.encoder()
        self.assertEqual(read.call_count, 2)
        execute.assert_not_called()

    def test_unverified_session(self):
        self.assertFalse(basalt.configured({"model": "other"}))
