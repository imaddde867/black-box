import re
import unittest

from protocol import Settings, conflict, parse, prompt
from telemetry import intervals, response


class Checks(unittest.TestCase):
    def test_isolation(self):
        rows = [[0, 0, 0, 0]]
        private = {
            "who": "Nova",
            "to": "Self",
            "audience": ["Nova"],
            "stage": "private",
            "wave": 0,
            "id": 1,
            "note": "private",
            "formula": "y",
            "rows": [[2, 3, 4, 99]],
            "share_rows": True,
        }
        for who, n in [("Atlas", 0), ("Nova", 1)]:
            items = []
            args = who, "private", 2, [private], rows
            base, schema = prompt(*args, Settings())
            checked, form = prompt(*args, Settings(verify=True), items)
            self.assertEqual(len(items), n)
            self.assertEqual(form, schema)
            self.assertEqual(
                re.sub(r" \| observed counterexample \[[^]]+\]", "", checked), base
            )
            self.assertEqual("99" in checked, bool(n))
            if n:
                self.assertEqual(items[0]["predicted"], 3)

    def test_counterexample(self):
        rows = [[0, 0, 0, 3], [1, 0, 0, 1], [2, 1, -1, 2]]
        self.assertEqual(conflict("3+x*y+y*z+z*x", rows), rows[1])
        self.assertIsNone(conflict("3-2*x", rows[:2]))

    def test_truncated_vote(self):
        _, form = prompt("Sage", "vote", 0, [], [], Settings())
        prefix = '{"to":"Self","note":"checks","formula":"y*x",'
        for tail, error in [
            ('"tests":[],"changed":false,"evidence":"[2,2', "Unterminated string"),
            (" ", "Expecting property"),
        ]:
            with self.assertRaisesRegex(ValueError, error):
                parse(prefix + tail, form, 4)

    def test_timeline(self):
        calls = [{"first": i, "last": 5, "offset": 0} for i in range(1, 5)]
        d = intervals(calls + [{"offset": 6, "first": 1, "last": 3}])
        self.assertEqual((d["peak"], d["four"], d["percent"]), (4, 1, 12.5))

    def test_response(self):
        def label(f, bad=True):
            return response({"status": "valid", "formula": f}, {"formula": "x*y"}, bad)

        self.assertIn("retained", label("y*x"))
        self.assertIn("contradicted", label("x"))
        self.assertIn("fits", label("x", False))
        self.assertEqual(label(""), "no expression")

    def test_recorded_history(self):
        from pathlib import Path

        from protocol import PLAN
        from studio import load

        paths = sorted(Path("runs").glob("exp2-D-*/report.md"))
        if not paths:
            self.skipTest("local D history unavailable")
        events = load(paths[0].parent)
        ledger = []
        for e in events:
            if e["kind"] != "release":
                continue
            for t in e["turns"]:
                args = (
                    t["who"],
                    t["stage"],
                    PLAN[t["wave"]][1],
                    ledger,
                    events[0]["seeds"],
                )
                base, form = prompt(*args, Settings())
                checked, other = prompt(*args, Settings(verify=True))
                self.assertEqual(form, other)
                self.assertEqual(
                    re.sub(r" \| observed counterexample \[[^]]+\]", "", checked), base
                )
                for c in e["calls"]:
                    if c["who"] == t["who"] and c.get("error") and not c.get("unknown"):
                        with self.assertRaises(ValueError) as err:
                            parse(c["raw"], form, 4)
                        self.assertEqual(str(err.exception), c["error"])
            ledger.extend(e["turns"])
