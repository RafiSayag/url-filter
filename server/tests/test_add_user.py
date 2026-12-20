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
    answers = ["long secret", "long secret"]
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
    assert "long secret" not in users_file.read_text()


def test_with_policy(users_file, typed, tmp_path):
    add_user.add_user(users_file, "noam", policy_file=policy_file(tmp_path, json.dumps(POLICY)))
    assert UserStore(users_file).policy("noam") == POLICY


def test_added_user_can_log_in(users_file, typed):
    client = create_app(UserStore(users_file), "x" * 32).test_client()
    add_user.add_user(users_file, "dana", role="student")
    assert client.post("/login", json={"username": "dana", "password": "long secret"}).status_code == 200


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


@pytest.mark.parametrize("name", ["", "two words", "a/b", "dana\n", "d\u00e1na", "a" * 65])
def test_unusable_name_is_refused(users_file, typed, name):
    with pytest.raises(UsersError, match="user name"):
        add_user.add_user(users_file, name, role="student")


@pytest.mark.parametrize("name", ["a", "Dana.Levi-2_x", "a" * 64])
def test_usable_name(users_file, typed, name):
    add_user.add_user(users_file, name, role="student")
    assert UserStore(users_file).policy(name) is not None


@pytest.mark.parametrize("passwords", [["", ""], ["7 chars", "7 chars"], ["password one", "password two"]])
def test_unusable_password_is_refused(users_file, typed, passwords):
    typed[:] = passwords
    with pytest.raises(UsersError):
        add_user.add_user(users_file, "dana", role="student")
    assert json.loads(users_file.read_text())["users"] == {}
