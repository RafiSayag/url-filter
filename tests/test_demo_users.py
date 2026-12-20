"""Runs the demo users' policies through the application."""
from pathlib import Path

import pytest

from users import UserStore

STORE = UserStore(Path(__file__).parent.parent / "server" / "users.json")
A, B = "ALLOWED", "BLOCKED"


@pytest.mark.parametrize("user, expected", {
    "student": {"www.example.com": A, "en.wikipedia.org": A, "upload.wikimedia.org": A, "example.org": B},
    "employee": {"www.example.com": A, "ads.example.com": B, "tracker7.example.com": B, "www.youtube.com": B},
    "admin": {"example.com": A, "www.youtube.com": A},
    "custom": {"github.com": A, "gist.github.com": A, "api.github.com": B, "avatars.githubusercontent.com": A},
}.items())
def test_demo_user(app, user, expected):
    policy = STORE.policy(user)
    assert {domain: app.ask(policy, domain).get("verdict") for domain in expected} == expected


def test_demo_user_with_an_invalid_policy(app):
    error = app.ask(STORE.policy("broken"), "example.com")["error"]
    assert (error["code"], error["detail"]) == ("INVALID_POLICY", "BAD_REGEX")
