"""Checks that docs/policy.schema.json agrees with the test cases."""
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).parent.parent
SCHEMA = json.loads((ROOT / "docs/policy.schema.json").read_text())
VALIDATOR = Draft202012Validator(SCHEMA)


def load(name):
    return json.loads((ROOT / "tests/cases" / name).read_text())


def test_schema_is_valid():
    Draft202012Validator.check_schema(SCHEMA)


@pytest.mark.parametrize("case", load("matching.json"), ids=lambda c: c["name"])
def test_accepts_valid_policy(case):
    assert VALIDATOR.is_valid(case["policy"])


@pytest.mark.parametrize("case", load("invalid_policies.json"), ids=lambda c: c["name"])
def test_rejects_invalid_policy(case):
    policy = json.loads(case["policy_text"]) if "policy_text" in case else case["policy"]
    # Some faults cannot be expressed in a schema. If one becomes detectable, update the case.
    assert VALIDATOR.is_valid(policy) == (not case.get("schema_detects", True))
