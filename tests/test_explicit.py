import json
import unittest
from unittest.mock import patch

import parallel
from evidence import outcome
from agents import NAMES
from measure import summarize
from protocol import Settings, parse, prompt


class Explicit(unittest.TestCase):
    def test_only_annotation(self):
        rows = [[0, 0, 0, 3], [1, 0, 0, 1], [3, 2, 1, -1]]
        ledger = [
            {
                "id": i,
                "who": who,
                "wave": 0,
                "audience": [who],
                "to": "Self",
                "note": who + " note",
                "stage": "private",
                "formula": "3-x",
                "rows": [[5, 5, 5, 77 + i]],
                "share_rows": True,
            }
            for i, who in enumerate(NAMES)
        ]
        args = "Atlas", "private", 2, ledger, rows
        base, schema = prompt(*args, Settings())
        for mode in (True, "explicit"):
            log = []
            text, form = prompt(*args, Settings(verify=mode), log)
            self.assertEqual(form, schema)
            self.assertEqual(len(log), 1)
            item = log[0]
            self.assertEqual(item["row"], rows[1])
            self.assertEqual(item["predicted"], 2)
            self.assertEqual(text.replace(" | " + item["text"], ""), base)
            self.assertNotIn("Nova", text)
            self.assertNotIn("[5, 5, 5, 78]", text)
            self.assertEqual(
                "absolute error 1: CONTRADICTED" in text, mode == "explicit"
            )

    def test_recipient(self):
        t = {
            "id": 1,
            "wave": 3,
            "stage": "discussion",
            "who": "Nova",
            "to": "Atlas",
            "audience": ["Nova", "Atlas"],
            "formula": "-2*x",
            "rows": [[2, 0, 0, 6]],
            "note": "private test",
        }
        for who in NAMES:
            items = []
            text, _ = prompt(
                who, "vote", 0, [t], [], Settings(verify="explicit"), items
            )
            self.assertEqual(
                "predicted -4, measured 6, absolute error 10" in text,
                who in t["audience"],
            )
            self.assertEqual("private test" in text, who in t["audience"])

    def test_fit(self):
        with patch.object(parallel, "token_count", return_value=6000):
            self.assertEqual(parallel.preflight("text", 144), 6000)
            with self.assertRaisesRegex(ValueError, "overflow"):
                parallel.preflight("text", 145)

    def test_outcomes(self):
        rows = [[1, 0, 0, 2], [0, 0, 0, 0]]
        for f, prefix in [
            ("x+0", "same"),
            ("3*x", "different"),
            ("2", "point resolved"),
            ("x+x", "fits"),
            ("", "no proposal"),
        ]:
            self.assertTrue(
                outcome(
                    {"status": "valid", "formula": f},
                    {"formula": "x", "row": rows[0]},
                    rows,
                ).startswith(prefix)
            )

    def test_wrong_vote_allowed(self):
        _, form = prompt(
            "Atlas", "vote", 0, [], [[1, 0, 0, 9]], Settings(verify="explicit")
        )
        ballot = {
            "formula": "x",
            "note": "test",
            "tests": [],
            "to": "Self",
            "changed": False,
            "evidence": "test",
        }
        self.assertEqual(parse(json.dumps(ballot), form, 4)["status"], "valid")

    def test_common(self):
        turns = [
            {
                "who": a,
                "stage": s,
                "wave": w,
                "formula": "x",
                "rows": [[1, 1, 1, 1]],
                "revision": False,
                "conflict": None,
                "suspect": False,
                "status": "valid",
                "audience": NAMES,
                "id": i,
            }
            for i, a in enumerate(NAMES)
            for w, s in [(2, "proposal"), (6, "vote")]
        ]
        r = summarize(
            turns,
            [],
            {"points": [[2, 2, 2]], "scores": []},
            "x",
            "D",
            1,
            1,
            {"queries": [[3, 3, 3]], "arm": "D", "accuracy": 1, "formula": "x"},
        )
        self.assertEqual(len(set(r["tests"])), 128)
        self.assertFalse(set(r["tests"]) & {(i, i, i) for i in range(1, 4)})
