import json
import unittest

from agents import NAMES, TIE
from legacy.lab import MODES, context, run_mode
from mathbox import CONTROL, INITIAL, cases, key, predict, score, vote


class Tests(unittest.TestCase):
    def test_parser(self):
        for f in [
            "__import__('os')",
            "x**999",
            "x.y",
            "z**2**9",
            "1/2",
            "x^5",
            "3" * 99,
            "1e7",
            "x[1]",
            "xy",
            "",
        ]:
            self.assertIsNone(key(f))
        self.assertEqual(key("x*(y+z)"), key("z*x+x*y"))
        self.assertEqual(key("0"), key("x-x"))
        self.assertEqual(predict("x^2-2*y", (-4, 3, 7)), 10)

    def test_vote(self):
        a = {"a": "x*y", "b": "y*x", "c": "z", "d": ""}
        self.assertEqual(key(vote(a, TIE)[0]), key("x*y"))
        a["d"] = "z"
        self.assertEqual(vote(a, TIE), vote(dict(reversed(list(a.items()))), TIE))

    def test_cases(self):
        seen = set(INITIAL)
        pts = cases(seen)
        self.assertEqual(len(set(pts) - seen), 128)
        self.assertTrue(all(max(map(abs, p)) > 8 for p in pts[64:]))
        self.assertTrue(score("2*y+x-z", CONTROL, pts)["exact"])
        self.assertIsNone(score("", CONTROL, pts)["mae"])
        self.assertEqual(score("0", "x", [(0, 1, 2)])["verdict"], "Sample match")

    def test_isolation(self):
        t = [
            {
                "who": "Atlas",
                "to": "Nova",
                "note": "classified",
                "formula": "x",
                "final": False,
            }
        ]
        rows = [("Atlas", [1, 2, 3], 9988)]

        def prompt(m, a):
            return context(t, rows, m, a, NAMES, 1, 1, 2, False)[0]

        self.assertNotIn("classified", prompt("B", "Nova"))
        self.assertNotIn("9988", prompt("B", "Nova"))
        self.assertNotIn("classified", prompt("C", "Orion"))
        self.assertIn("9988", prompt("C", "Orion"))
        self.assertIn("classified", prompt("C", "Nova"))
        t[0]["final"] = True
        self.assertNotIn("classified", prompt("C", "Nova"))

    def test_budgets(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                self.check_budgets(mode)

    def check_budgets(self, mode):
        events = []

        def emit(kind, **data):
            e = dict(kind=kind, id=len(events) + 1, **data)
            events.append(e)
            return e

        def mock(prompt, limit, seed, live, schema):
            self.assertNotIn(CONTROL, prompt)
            fields = schema["properties"]
            raw = json.dumps(
                {
                    "to": fields["to"]["enum"][0],
                    "note": "",
                    "formula": "x",
                    "tests": [[1, 1, 1]] * fields["tests"]["maxItems"],
                    "ready": False,
                }
            )
            return {
                "raw": raw if events[-1]["id"] != 2 else "bad",
                "tokens": limit,
                "inputs": 11,
                "seconds": 1,
            }

        r = run_mode(mode, CONTROL, False, emit, lambda: None, None, mock)
        self.assertLessEqual(r["tokens"], 8000)
        self.assertLessEqual(r["queries"], 24)
        self.assertTrue(all(r["ballots"].values()))
        self.assertEqual(r["inputs"], 11 * sum(e["kind"] == "usage" for e in events))
        self.assertTrue(any(e.get("retry") for e in events))
        if mode == "B":
            for a in NAMES:
                self.assertLessEqual(
                    sum(e.get("tokens", 0) for e in events if e.get("who") == a),
                    2000,
                )
                self.assertLessEqual(
                    sum(
                        len(e.get("tests", []))
                        for e in events
                        if e.get("who") == a and e["kind"] == "turn"
                    ),
                    6,
                )
