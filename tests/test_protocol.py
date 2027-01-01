import json
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from legacy import lab
from mathbox import CONTROL, key
from measure import common, diversity
from protocol import PLAN, Settings, execute, parse, prompt
from studio import load


class ProtocolTests(unittest.TestCase):
    def simulate(self, delay=0, fault=None, arm="D"):
        events, prompts, streams = [], {}, []
        barrier = threading.Barrier(4, timeout=3)
        finished = set()

        def mock(text, cap, seed, callback, form):
            wave, rem = divmod(seed - lab.SEED, 100)
            wave -= 1
            index, retry = divmod(rem, 2)
            who = lab.NAMES[index]
            prompts[wave, who, retry] = text
            if arm == "D" and not retry:
                barrier.wait()
            fields = form["properties"]
            a = {
                "to": fields["to"]["enum"][0],
                "formula": "x*y" if index % 2 else "y*x",
                "note": f"note_{wave}_{who}",
                "tests": [[index, 1, 1]] * fields["tests"]["maxItems"],
            }
            if wave == 2:
                a.update(confidence=52, contradictions="none")
            if wave == 3 and who == "Atlas":
                a.update(to="Nova", note="direct_secret", tests=[[7, 7, 7]])
            if wave in (4, 5):
                a.update(note="repeated")
            if wave == 6:
                a.update(changed=False, evidence="private_final")
                if fault and index == 0:
                    finished.add((wave, who))
                    raise TimeoutError
                if fault and index == 1:
                    a["formula"] = "ABSTAIN"
                if fault and index == 2:
                    a["formula"] = ""
            callback(json.dumps(a))
            finished.add((wave, who))
            return {
                "raw": json.dumps(a),
                "tokens": cap,
                "inputs": 42,
                "seconds": 0.1,
                "seed": seed,
                "limit": cap,
            }

        def emit(kind, **e):
            if kind == "release" and arm == "D":
                self.assertTrue(all((e["wave"], a) in finished for a in lab.NAMES))
                self.assertEqual(len(e["turns"]), 4)
            events.append(dict(kind=kind, **e))

        result = execute(
            CONTROL,
            Settings(arm=arm),
            {"points": [[2, 2, 2]], "scores": []},
            emit,
            lambda: time.sleep(delay),
            lambda *a: streams.append(a),
            mock,
        )
        self.assertNotIn("private_final", str(streams))
        self.assertNotIn(CONTROL, str(prompts))
        return result, events, prompts

    def test_barriers_privacy_and_dm(self):
        r, _events, p = self.simulate()
        for a in lab.NAMES:
            for b in lab.NAMES:
                if a != b:
                    self.assertNotIn("note_0_" + b, p[2, a, 0])
                    self.assertNotIn("note_1_" + b, p[3, a, 0])
                self.assertIn("note_2_" + b, p[3, a, 0])
                self.assertNotIn("note_6_" + b, p[6, a, 0])
            self.assertNotIn("direct_secret", p[3, a, 0])
            self.assertEqual("direct_secret" in p[4, a, 0], a in ("Atlas", "Nova"))
            self.assertEqual("[7, 7, 7," in p[4, a, 0], a in ("Atlas", "Nova"))
        self.assertEqual(len(p), 28)
        self.assertEqual(r["initial"]["agree"], 6)
        self.assertEqual(r["duplicate_notes"], 7)
        self.assertEqual(len(r["queries"]), 24)
        self.assertLessEqual(r["generated"], 8000)
        self.assertEqual(r["inputs"], 28 * 42)
        self.assertFalse(set(map(tuple, r["queries"] + [[2, 2, 2]])) & set(r["tests"]))

    def test_failure_retry_abstention(self):
        r, _ev, p = self.simulate(fault=True)
        self.assertEqual(r["invalid"], ["Atlas", "Orion"])
        self.assertEqual(r["unknown_bound"], 220)
        self.assertIn((6, "Orion", 1), p)
        self.assertLessEqual(r["generated"] + r["unknown_bound"], 8000)
        self.assertEqual(r["abstentions"], ["Nova"])
        self.assertEqual(r["agreement"], "Sole valid ballot")
        self.assertEqual(r["consensus"], "none")

    def test_old_empty_ballot_and_new_parser(self):
        payload = {
            "to": "Ballot",
            "note": "Evidence",
            "formula": "",
            "tests": [],
            "ready": True,
        }
        with self.assertRaisesRegex(ValueError, "invalid polynomial"):
            lab.decode(json.dumps(payload), ["Ballot"], 0, True)
        form = prompt("Atlas", "vote", 0, [], [], Settings())[1]
        del payload["ready"]
        payload.update(to="Self", changed=True, evidence="measurement")
        with self.assertRaisesRegex(ValueError, "empty formula"):
            parse(json.dumps(payload), form, 4)
        payload["formula"] = "ABSTAIN"
        self.assertEqual(parse(json.dumps(payload), form, 4)["status"], "abstain")
        payload.update(formula="x", tests=[[1, 2, 3]])
        with self.assertRaises(ValueError):
            parse(json.dumps(payload), form, 4)

    def test_replay_and_delay(self):
        r, ev, p = self.simulate()
        slower, _, p2 = self.simulate(0.003)
        self.assertEqual(p, p2)
        for k in (
            "formula",
            "queries",
            "tests",
            "initial",
            "final",
            "generated",
            "accuracy",
        ):
            self.assertEqual(r[k], slower[k])
        with patch.object(
            Path, "read_text", return_value="\n".join(map(json.dumps, ev))
        ):
            self.assertEqual(load("saved"), json.loads(json.dumps(ev)))

    def test_original_regression_if_available(self):
        files = sorted(Path("runs").glob("agora-*/events.jsonl"))
        if not files:
            self.skipTest("Local archive absent")
        source = files[0].read_bytes()
        for event in load(files[0].parent):
            if (
                event.get("error") == "invalid polynomial"
                and json.loads(event["raw"]).get("to") == "Ballot"
            ):
                with self.assertRaisesRegex(ValueError, "invalid polynomial"):
                    lab.decode(event["raw"], ["Ballot"], 0, True)
        self.assertEqual(source, files[0].read_bytes())

    def test_matched_c(self):
        r, _, p = self.simulate(arm="C2")
        self.assertIn("note_0_Atlas", p[0, "Nova", 0])
        self.assertNotIn("note_6_Atlas", p[6, "Nova", 0])
        self.assertEqual(len(r["queries"]), 24)

    def test_math(self):
        self.assertEqual(
            diversity({"a": "x*y", "b": "y*x", "c": "", "d": "1"}),
            {"unique": 2, "valid": 3, "pairs": 3, "agree": 1},
        )
        self.assertEqual(len(set(common(set()))), 128)
        self.assertEqual(sum(n for _, _, n in PLAN), 2000)
        self.assertEqual(sum(n for _, n, _ in PLAN), 6)
        self.assertEqual(key("x*(y+z)"), key("z*x+x*y"))

    def test_paired_release(self):
        import tempfile

        import studio

        _, saved, _ = self.simulate()
        for e in saved:
            e.update(gpu={}, at=1)
        with (
            tempfile.TemporaryDirectory() as path,
            patch.multiple(
                studio,
                events=saved[:-1],
                folder=Path(path),
                baseline=saved,
                create=True,
            ),
        ):
            result = saved[-1]["result"].copy()
            studio.emit("result", result=result)
            studio.report(result)
            self.assertTrue(all(left == right for _, left, right in result["paired"]))
            self.assertEqual(load(path)[0]["result"]["paired"], result["paired"])
            self.assertIn(
                "Execution timeline",
                (Path(path) / "report.md").read_text(encoding="utf8"),
            )

    def test_three_arm_report(self):
        import tempfile

        import studio

        _, saved, _ = self.simulate()
        for e in saved:
            e.update(gpu={}, at=1)
        result = saved[-1]["result"].copy()
        result["comparison"] = result["comparison"] * 3
        with (
            tempfile.TemporaryDirectory() as path,
            patch.multiple(
                studio,
                events=saved[:-1],
                folder=Path(path),
                baseline=saved,
                off=saved,
                implicit_cost=0,
                create=True,
            ),
            patch.dict(studio.state, settings={"verify": "explicit"}),
        ):
            studio.emit("result", result=result)
            studio.report(result)
            self.assertTrue(all(a == b == c for _, a, b, c in result["trio"]))
            self.assertIn(
                "|D0|D1|D2|", (Path(path) / "report.md").read_text(encoding="utf8")
            )
