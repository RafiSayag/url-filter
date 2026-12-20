"""See docs/verification.md, section 5."""
import json
import os
import time

import jwt
import pytest
from werkzeug.security import generate_password_hash

from users import UsersError, UserStore, save_users
from web_server import create_app

SECRET = "test-secret-" + "x" * 32
PASSWORD = "correct horse"
STUDENT = {"version": 1, "allow": [{"domain": "example.com"}]}
OWN = {"version": 1, "deny": [{"domain": "example.org", "subdomains": "www|api"}]}


@pytest.fixture(scope="session")
def password_hash():
    return generate_password_hash(PASSWORD)


@pytest.fixture
def data(password_hash):
    return {"roles": {"student": STUDENT, "admin": {"version": 1, "deny": []}},
            "users": {"dana": {"password_hash": password_hash, "role": "student"},
                      "noam": {"password_hash": password_hash, "policy": OWN}}}


@pytest.fixture
def users_file(tmp_path, data):
    path = tmp_path / "users.json"
    save_users(path, data)
    return path


@pytest.fixture
def reports():
    return []


@pytest.fixture
def client(users_file, reports):
    return create_app(UserStore(users_file, reports.append), SECRET, token_seconds=100).test_client()


def login(client, name="dana", password=PASSWORD):
    return client.post("/login", json={"username": name, "password": password})


def get_policy(client, token, etag=None):
    headers = {"Authorization": f"Bearer {token}"}
    if etag:
        headers["If-None-Match"] = etag
    return client.get("/policy", headers=headers)


def rewrite(path, data):
    """Changes the file, making sure that its time differs on any file system."""
    save_users(path, data)
    later = time.time_ns() + 10**9
    os.utime(path, ns=(later, later))


def make_token(secret=SECRET, algorithm="HS256", **changes):
    now = int(time.time())
    claims = {"sub": "dana", "iat": now, "exp": now + 100, **changes}
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, secret, algorithm=algorithm)


# Login

def test_login(client):
    reply = login(client)
    assert reply.status_code == 200
    assert set(reply.json) == {"token", "expires_in"}
    assert reply.json["expires_in"] == 100
    claims = jwt.decode(reply.json["token"], SECRET, algorithms=["HS256"])
    assert set(claims) == {"sub", "iat", "exp"}
    assert claims["sub"] == "dana" and claims["exp"] - claims["iat"] == 100


def test_wrong_password_and_unknown_user_look_the_same(client):
    wrong, unknown = login(client, password="wrong"), login(client, name="nobody")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json == unknown.json == {"error": "INVALID_CREDENTIALS"}


@pytest.mark.parametrize("body", [b"", b"{", b"[]", b'"x"', b"{}", b'{"username":"dana"}',
                                  b'{"username":"dana","password":5}', b'{"username":null,"password":"x"}',
                                  b'{"username":"dana","password":"x","more":1}'])
def test_malformed_login(client, body):
    reply = client.post("/login", data=body, content_type="application/json")
    assert (reply.status_code, reply.json) == (400, {"error": "BAD_REQUEST"})


def test_login_needs_json_content_type(client):
    body = json.dumps({"username": "dana", "password": PASSWORD})
    assert client.post("/login", data=body, content_type="text/plain").status_code == 400


# Token

def test_valid_token(client):
    assert get_policy(client, make_token()).status_code == 200


def altered(token):
    head, _, signature = token.split(".")
    payload = make_token(sub="noam").split(".")[1]
    return ".".join([head, payload, signature])


@pytest.mark.parametrize("token", [
    "", "x", altered(make_token()),
    make_token(iat=1000, exp=2000),
    make_token(secret="another-secret-" + "x" * 32),
    make_token(algorithm="HS512", secret=SECRET + "x" * 32),
    make_token(algorithm="none", secret=None),
    make_token(sub="removed-user"),
    make_token(exp=None),
    make_token(sub=None),
], ids=["empty", "garbage", "altered", "expired", "other secret", "other algorithm", "unsigned",
        "removed user", "without expiry", "without user"])
def test_invalid_token(client, token):
    reply = get_policy(client, token)
    assert (reply.status_code, reply.json) == (401, {"error": "INVALID_TOKEN"})


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Basic ZGFuYTp4"}, {"Authorization": make_token()}])
def test_missing_token(client, headers):
    assert client.get("/policy", headers=headers).status_code == 401


# Policy and refresh

@pytest.mark.parametrize("name, expected", [("dana", STUDENT), ("noam", OWN)])
def test_policy_of_role_and_user(client, name, expected):
    reply = get_policy(client, login(client, name).json["token"])
    assert reply.status_code == 200
    assert reply.json == expected
    assert reply.headers["ETag"]


def test_refresh_without_change(client):
    etag = get_policy(client, make_token()).headers["ETag"]
    reply = get_policy(client, make_token(), etag)
    assert (reply.status_code, reply.data) == (304, b"")


@pytest.mark.parametrize("change", ["role policy", "user's role"])
def test_refresh_after_change(client, users_file, data, change):
    etag = get_policy(client, make_token()).headers["ETag"]
    if change == "role policy":
        data["roles"]["student"] = expected = {"version": 1, "allow": []}
    else:
        data["users"]["dana"]["role"], expected = "admin", data["roles"]["admin"]
    rewrite(users_file, data)
    reply = get_policy(client, make_token(), etag)
    assert (reply.status_code, reply.json) == (200, expected)
    assert reply.headers["ETag"] != etag


def test_changed_policy_still_needs_a_valid_token(client):
    etag = get_policy(client, make_token()).headers["ETag"]
    assert get_policy(client, "x", etag).status_code == 401


def test_user_removed_after_login(client, users_file, data):
    token = login(client).json["token"]
    del data["users"]["dana"]
    rewrite(users_file, data)
    assert get_policy(client, token).status_code == 401


def test_faulty_change_keeps_the_previous_content(client, users_file, reports):
    users_file.write_text("{")
    assert get_policy(client, make_token()).json == STUDENT
    assert len(reports) == 1 and "still using the previous content" in reports[0]


# Other replies

def test_errors_are_json(client):
    assert (client.get("/x").status_code, client.get("/x").json) == (404, {"error": "NOT_FOUND"})
    assert client.get("/login").json == {"error": "METHOD_NOT_ALLOWED"}


def test_web_pages_may_not_read_the_replies(client):
    reply = client.get("/policy", headers={"Origin": "https://example.com", "Authorization": f"Bearer {make_token()}"})
    assert "Access-Control-Allow-Origin" not in reply.headers


# Users file

@pytest.mark.parametrize("text, reason", [
    ("{", "Expecting"),
    ("[]", "exactly 'roles' and 'users'"),
    ('{"users": {}}', "exactly 'roles' and 'users'"),
    ('{"roles": {}, "users": {"a": {"password_hash": "x", "role": "none"}}}', "does not exist"),
    ('{"roles": {}, "users": {"a": {"password_hash": "x"}}}', "exactly one"),
    ('{"roles": {"r": {}}, "users": {"a": {"password_hash": "x", "role": "r", "policy": {}}}}', "exactly one"),
    ('{"roles": {}, "users": {"a": {"policy": {}}}}', "password_hash"),
    ('{"roles": {}, "users": {"a": {"password_hash": "x", "policy": {}, "password": "y"}}}', "unknown field"),
    ('{"roles": {}, "users": {"a": {"password_hash": "x", "policy": {"allow": [], "allow": []}}}}', "repeated field 'allow'"),
    ('{"roles": {"r": {}}, "users": {"two words": {"password_hash": "x", "role": "r"}}}', "user name"),
    ('{"roles": {}, "users": {}, "users": {}}', "repeated field 'users'"),
])
def test_faulty_users_file_is_refused(tmp_path, text, reason):
    path = tmp_path / "users.json"
    path.write_text(text)
    with pytest.raises(UsersError, match=reason):
        UserStore(path)


def test_missing_users_file_is_refused(tmp_path):
    with pytest.raises(UsersError):
        UserStore(tmp_path / "none.json")
