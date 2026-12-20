import json

import pytest

import add_user
from users import UsersError, UserStore, save_users
from web_server import create_app

POLICY = {"version": 1, "allow": [{"domain": "example.com", "subdomains": "www"}]}


@pytest.fixture
def users_file(tmp_path):
    path = tmp_path / "users.json"
    save_users(path, {"roles": {"student": {"version": 1, "allow": []}}, "users": {}})
    return path


@pytest.fixture
def typed(monkeypatch):
    """The passwords that the user types, one per question."""
    answers = ["secret", "secret"]
    monkeypatch.setattr(add_user.getpass, "getpass", lambda prompt: answers.pop(0))
    return answers


def policy_file(tmp_path, text):
    path = tmp_path / "policy.json"
    path.write_text(text)
    return path


def test_with_role(users_file, typed):
    add_user.add_user(users_file, "dana", role="student")
    user = json.loads(users_file.read_text())["users"]["dana"]
    assert user["role"] == "student"
    assert "secret" not in users_file.read_text()


def test_with_policy(users_file, typed, tmp_path):
    add_user.add_user(users_file, "noam", policy_file=policy_file(tmp_path, json.dumps(POLICY)))
    assert UserStore(users_file).policy("noam") == POLICY


def test_added_user_can_log_in(users_file, typed):
    client = create_app(UserStore(users_file), "x" * 32).test_client()
    add_user.add_user(users_file, "dana", role="student")
    assert client.post("/login", json={"username": "dana", "password": "secret"}).status_code == 200


@pytest.mark.parametrize("text, reason", [
    ('{"version": 1, "allow": [{"domain": "example.com", "subdomain": "www"}]}', "subdomain"),
    ('{"version": 1, "allow": [], "allow": []}', "repeated field"),
    ('{"version": 1, "allow": [{"domain": "*.example.com"}]}', r"allow\[0\]\.domain"),
    ("{", "Expecting"),
])
def test_faulty_policy_is_refused(users_file, typed, tmp_path, text, reason):
    before = users_file.read_text()
    with pytest.raises(UsersError, match=reason):
        add_user.add_user(users_file, "noam", policy_file=policy_file(tmp_path, text))
    assert users_file.read_text() == before


def test_existing_user_is_refused(users_file, typed):
    add_user.add_user(users_file, "dana", role="student")
    with pytest.raises(UsersError, match="already exists"):
        add_user.add_user(users_file, "dana", role="student")


def test_unknown_role_is_refused(users_file, typed):
    with pytest.raises(UsersError, match="roles: student"):
        add_user.add_user(users_file, "dana", role="teacher")


@pytest.mark.parametrize("passwords", [["", ""], ["one", "two"]])
def test_unusable_password_is_refused(users_file, typed, passwords):
    typed[:] = passwords
    with pytest.raises(UsersError):
        add_user.add_user(users_file, "dana", role="student")
    assert json.loads(users_file.read_text())["users"] == {}
