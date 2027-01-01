"""The shared team: four scientists, their seeds and the reply contract they all use."""

import json

from mathbox import key

NAMES = ["Atlas", "Nova", "Orion", "Sage"]
SEED = 41017
TIE = 1807


def schema(recipients, count):
    """JSON schema of a reply that may address these recipients and ask for count tests."""
    text = {"type": "string"}
    fields = {
        "to": {"enum": recipients},
        "note": text,
        "formula": text,
        "tests": {
            "type": "array",
            "maxItems": count,
            "items": {
                "type": "array",
                "minItems": 3,
                "maxItems": 3,
                "items": {"type": "integer"},
            },
        },
        "ready": {"type": "boolean"},
    }
    return {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }


def decode(raw, recipients, count, final):
    """Validate a reply. A final reply must carry a formula."""
    a = json.loads(raw)
    if not isinstance(a, dict) or set(a) != {"to", "note", "formula", "tests", "ready"}:
        raise ValueError("missing or extra fields")
    if (
        a["to"] not in recipients
        or type(a["ready"]) is not bool
        or not isinstance(a["note"], str)
    ):
        raise ValueError("invalid address or note")
    f = a["formula"]
    if not isinstance(f, str) or ((f or final) and key(f) is None):
        raise ValueError("invalid polynomial")
    tests = a["tests"]
    if (
        not isinstance(tests, list)
        or len(tests) > count
        or any(
            not isinstance(p, list)
            or len(p) != 3
            or any(type(i) != int or abs(i) > 8 for i in p)
            for p in tests
        )
    ):
        raise ValueError("invalid query")
    return a
