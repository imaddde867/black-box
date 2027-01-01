import io
import json
import unittest
from unittest.mock import patch

import factorial
import parallel
import protocol
import runtime
import studio
from mathbox import CONTROL
from telemetry import intervals


class Campaign(unittest.TestCase):
    def test_ceiling_and_identity(self):
        self.assertEqual(sum(p[2] for p in protocol.PLAN) * 3 * 4, 24000)
        self.assertEqual(sum(p[1] for p in protocol.PLAN) * 4, 24)
        for stage, n, _ in protocol.PLAN:
            args = ("Atlas", stage, n, [], [[1, 2, 3, 7]])
            self.assertEqual(
                protocol.prompt(*args, protocol.Settings(verify="explicit")),
                protocol.prompt(*args, protocol.Settings(verify="explicit", scale=3)),
            )

    def test_separated_stream(self):
        for thinking in [True, False]:
            requests = []
            seen = []

            def fake(req, requests=requests, thinking=thinking, **kw):
                requests.append(json.loads(req.data))
                if req.full_url.endswith("/tokenize"):
                    return io.BytesIO(b'{"tokens":[1,2]}')
                parts = [{"reasoning_content": "PRIVATE"}] if thinking else []
                parts.append({"content": "{}"})
                records = [{"choices": [{"delta": x}]} for x in parts]
                records.append(
                    {
                        "choices": [{"delta": {}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 5, "completion_tokens": 9},
                    }
                )
                return io.BytesIO(
                    b"".join(
                        b"data: " + json.dumps(x).encode() + b"\n" for x in records
                    )
                )

            with patch.object(runtime.http, "open", fake):
                r = factorial.engine(thinking)(
                    "probe",
                    660,
                    7,
                    lambda *x, seen=seen: seen.append(x),
                    {"type": "object"},
                )
            self.assertNotIn("PRIVATE", str((seen, r)))
            self.assertEqual(r["tokens"], 9)
            self.assertEqual(r["reasoning_est"], 2 if thinking else 0)
            self.assertTrue(r["mode_verified"])
            self.assertEqual(
                requests[0]["reasoning_budget_tokens"], 404 if thinking else 0
            )
            self.assertEqual(
                requests[0]["chat_template_kwargs"]["enable_thinking"], thinking
            )
            self.assertIn("json_schema", requests[0]["response_format"])

    def test_private_guard(self):
        with self.assertRaises(ValueError):
            factorial.validate_task(factorial.SECRET, "linear")

    def test_campaign_replay_if_available(self):
        from pathlib import Path

        for path in Path("runs").glob("smoke4-*/report.md"):
            events = studio.load(path.parent)
            result = events[-1]["result"]
            metrics = factorial.diagnostics(
                events, result, json.loads((path.parent / "config.json").read_text())
            )
            self.assertEqual(len(metrics["waves"]), 7)
            self.assertNotIn("reasoning_content", json.dumps(events))
            if "campaign" in result:
                for k, v in metrics.items():
                    if k not in result["campaign"]:
                        continue
                    self.assertEqual(v, result["campaign"][k])

    def test_overflow(self):
        with patch.object(parallel, "token_count", return_value=6000):
            for mode in (False, True):
                with self.assertRaises(ValueError):
                    parallel.preflight("unchanged", 145, mode)

    def test_reject_other_runtime(self):
        with (
            patch.object(parallel, "get", return_value={"model_ftype": "Q4"}),
            self.assertRaises(ValueError),
        ):
            studio.validate_server()

    def test_contrasts(self):
        results = {
            arm: {
                "truth": CONTROL,
                "formula": CONTROL if arm in "BD" else "0",
                "queries": [[i, 1, 1]],
                "comparison": [{"original": i}],
                "individuals": {},
            }
            for i, arm in enumerate("ABCD")
        }
        report = factorial.compare(results)
        self.assertEqual(report["contrasts"]["exact"]["interaction"], 0)
        self.assertEqual(report["contrasts"]["exact"]["B-A"], 1)
        self.assertEqual(report["arms"]["C"]["original"]["original"], 2)
        for i in range(4):
            self.assertNotIn((i, 1, 1), report["points"])
        results["C"]["truth"] = "x"
        with self.assertRaises(ValueError):
            factorial.compare(results)

    def test_failure_charge_and_barriers(self):
        events = []
        with patch.object(parallel, "token_count", return_value=200):
            result = protocol.execute(
                CONTROL,
                protocol.Settings(verify="explicit", scale=3),
                {"points": [], "scores": []},
                lambda kind, **x: events.append((kind, x)),
                lambda: None,
                lambda *a: None,
                infer=unavailable,
                thinking=True,
            )
        self.assertEqual(len(result["invalid"]), 4)
        self.assertEqual(result["unknown_bound"], 24000 - 4 * 390)
        releases = [v for k, v in events if k == "release"]
        self.assertEqual(len(releases), 7)
        self.assertTrue(all(len(x["turns"]) == 4 for x in releases))
        self.assertFalse(
            factorial.diagnostics(
                [dict(kind="release", **x) for x in releases], result
            )["verified"]
        )

    def test_stream_overlap(self):
        calls = [{"first": 0.2, "last": 2, "offset": i * 0.1} for i in range(4)]
        self.assertAlmostEqual(intervals(calls)["four"], 1.5)
        calls[0]["offset"] = 3
        self.assertEqual(intervals(calls)["four"], 0)


def unavailable(*args):
    raise TimeoutError
