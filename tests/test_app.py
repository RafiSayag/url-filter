"""Tests the application from the outside. See docs/verification.md, section 3."""
import json
import struct
import time
from pathlib import Path

import pytest
from native_client import NativeClient, frame

CASES = Path(__file__).parent / "cases"
ALLOW_ALL = {"version": 1, "deny": []}
ALLOW_NONE = {"version": 1, "allow": []}
MIB = 1024 * 1024


def load(name):
    return json.loads((CASES / name).read_text())


def by_name(case):
    return case["name"]


def request(id=1, policy=ALLOW_ALL, domain="example.com"):
    return json.dumps({"id": id, "policy": policy, "domain": domain})


def error_of(reply):
    """The stable part of an error, after checking the reply's shape."""
    assert set(reply) == {"id", "error"}
    assert set(reply["error"]) == {"code", "detail", "message"}
    assert reply["error"]["message"]
    return reply["error"]["code"], reply["error"]["detail"]


# Data files

@pytest.mark.parametrize("case", load("matching.json"), ids=by_name)
def test_matching(app, case):
    replies = {domain: app.ask(case["policy"], domain) for domain in case["expect"]}
    assert replies == {domain: {"id": 1, "verdict": verdict} for domain, verdict in case["expect"].items()}
    assert app.finish() == 0


@pytest.mark.parametrize("case", load("invalid_policies.json"), ids=by_name)
def test_invalid_policy(app, case):
    reply = app.ask(case["policy"], "example.com", id=5)
    assert error_of(reply) == ("INVALID_POLICY", case["detail"])
    assert reply["id"] == 5


@pytest.mark.parametrize("domain", load("invalid_domains.json"), ids=repr)
def test_invalid_domain(app, domain):
    assert error_of(app.ask(ALLOW_ALL, domain)) == ("INVALID_DOMAIN", "BAD_NAME")


@pytest.mark.parametrize("case", load("invalid_requests.json"), ids=by_name)
def test_invalid_request(app, case):
    app.send_text(case["request_text"])
    reply = app.receive()
    assert error_of(reply) == ("INVALID_REQUEST", case["detail"])
    assert reply["id"] == case["id"]


def test_policy_fault_is_reported_before_domain_fault(app):
    assert error_of(app.ask({"version": 1}, "not valid")) == ("INVALID_POLICY", "LIST_COUNT")


# Framing and process behaviour

def test_replies_come_in_order(app):
    for id in range(20):
        app.send_text(request(id))
    assert [app.receive()["id"] for _ in range(20)] == list(range(20))
    assert app.finish() == 0


def test_two_frames_at_once(app):
    app.write(frame(request(1).encode()) + frame(request(2).encode()))
    assert [app.receive()["id"], app.receive()["id"]] == [1, 2]


def test_frame_in_small_pieces(app):
    for byte in frame(request(3).encode()):
        app.write(bytes([byte]))
    assert app.receive() == {"id": 3, "verdict": "ALLOWED"}


def test_continues_after_a_faulty_request(app):
    app.send_text("{")
    error_of(app.receive())
    assert app.ask(ALLOW_ALL, "example.com") == {"id": 1, "verdict": "ALLOWED"}


def test_requests_do_not_affect_each_other(app):
    for _ in range(5):
        assert app.ask(ALLOW_ALL, "example.com")["verdict"] == "ALLOWED"
        assert app.ask(ALLOW_NONE, "example.com")["verdict"] == "BLOCKED"


def test_invalid_utf8(app):
    app.write(frame(b'{"id": 1, "policy": {}, "domain": "\xff\xfe"}'))
    reply = app.receive()
    assert (reply["id"], *error_of(reply)) == (None, "INVALID_REQUEST", "BAD_JSON")
    assert app.ask(ALLOW_ALL, "example.com")["verdict"] == "ALLOWED"


@pytest.mark.parametrize("byte", [0x0A, 0x0D, 0x1A])
def test_special_byte_in_the_length(app, byte):
    # Windows changes these bytes in text mode
    body = request().encode()
    body += b" " * ((byte - len(body)) % 256)
    assert frame(body)[0] == byte
    app.write(frame(body))
    assert app.receive()["verdict"] == "ALLOWED"


def test_line_ends_in_the_body(app):
    app.send_text(json.dumps(json.loads(request()), indent=1).replace("\n", "\r\n"))
    assert app.receive()["verdict"] == "ALLOWED"


def test_end_of_input_between_frames(app):
    assert app.finish() == 0


@pytest.mark.parametrize("data", [b"\x10", b"\x10\x00\x00", b"\x10\x00\x00\x00", b"\x10\x00\x00\x00{}"],
                         ids=["1 byte of length", "3 bytes of length", "no body", "part of the body"])
def test_end_of_input_inside_a_frame(app, data):
    app.write(data)
    assert app.finish() == 1


def test_longest_frame(app):
    app.write(frame(request().encode().ljust(MIB)))
    assert app.receive()["verdict"] == "ALLOWED"


@pytest.mark.parametrize("length", [MIB + 1, 0xFFFFFFFF])
def test_too_long_frame(app, length):
    app.write(struct.pack("=I", length))
    reply = app.receive()
    assert (reply["id"], *error_of(reply)) == (None, "INVALID_REQUEST", "BAD_JSON")
    assert app.finish() == 1


def test_works_without_arguments(app_path):
    client = NativeClient(app_path, args=[])
    assert client.ask(ALLOW_ALL, "example.com")["verdict"] == "ALLOWED"
    assert client.finish() == 0


# Hostile input must give an error, not a crash

def test_long_texts_are_shortened_in_messages(app):
    reply = app.ask({"version": 1, "allow": [], "\u05d0" * 100000: 1}, "example.com")
    assert error_of(reply) == ("INVALID_POLICY", "UNKNOWN_FIELD")
    assert len(reply["error"]["message"]) < 200


def test_deeply_nested_json(app):
    app.send_text("[" * 500000)
    assert error_of(app.receive()) == ("INVALID_REQUEST", "BAD_JSON")
    app.send_text('{"id":1,"domain":"a","policy":{"version":1,"allow":%s}}' % ("[" * 200000 + "]" * 200000))
    assert error_of(app.receive()) == ("INVALID_POLICY", "BAD_FIELD")


REGEX_LIMIT = 1000
HOSTILE = {
    "open groups": "(" * 1000,
    "nested groups": "(" * 500 + ")" * 500,
    "nested repeats": "(" * 333 + ")*" * 333,
    "nested repeats of a letter": "(" * 80 + "a" + ")*" * 80 + "-",
    "nested choices": "(a|" * 250 + ")" * 250,
    "long": "a" * 1000,
    "large counts": "(((a{999}){999}){999})",
    "optional letters": "a?" * 333 + "a" * 333,
    "many wildcards": ".*" * 499 + "-",
    "overlapping choices": "(a|aa)+-",
    "repeated repeats": "((a*)*)*-",
    "back references": r"(.*)(.*)(.*)(.*)\1\2\3\4-",
    "endless recursion": "(?R)",
    "recursion": "a*(?R)?-",
}
LONGEST = ".".join(["a" * 62 + "-", "a" * 63, "a" * 63, "a" * 49, "example.com"])


@pytest.mark.parametrize("shape", HOSTILE)
def test_hostile_regex(app, shape):
    assert len(HOSTILE[shape]) <= REGEX_LIMIT and len(LONGEST) == 253
    policy = {"version": 1, "deny": [{"domain": "example.com", "subdomains": HOSTILE[shape]}]}
    for domain in ["example.com", "www.example.com", LONGEST]:
        start = time.perf_counter()
        reply = app.ask(policy, domain)
        assert time.perf_counter() - start < 2.5, "must stay well below the extension's limit of 5 seconds"
        assert "verdict" in reply or error_of(reply) in [("INVALID_POLICY", "BAD_REGEX"),
                                                         ("INTERNAL_ERROR", "REGEX_FAILED")]


def test_too_many_steps_affects_only_that_domain(app):
    policy = {"version": 1, "deny": [{"domain": "example.com", "subdomains": "((a*)*)*-"}]}
    reply = app.ask(policy, LONGEST)
    assert error_of(reply) == ("INTERNAL_ERROR", "REGEX_FAILED")
    assert "'example.com'" in reply["error"]["message"]
    assert app.ask(policy, "www.example.com")["verdict"] == "ALLOWED"
    assert app.ask(policy, "example.org")["verdict"] == "ALLOWED"


@pytest.mark.parametrize("regex, longest_matches", [
    (".*", True), ("(?!ads$).*", True), ("www|api|cdn[0-9]+", False), ("([a-z0-9-]+\\.)*[a-z0-9-]+", True),
    (".*a.*a.*", True), ("[a-z]+\\.[a-z]+", False),
])
def test_ordinary_regexes_stay_within_the_steps(app, regex, longest_matches):
    policy = {"version": 1, "allow": [{"domain": "example.com", "subdomains": regex}]}
    assert app.ask(policy, LONGEST)["verdict"] == ("ALLOWED" if longest_matches else "BLOCKED")


@pytest.mark.parametrize("length", [REGEX_LIMIT + 1, 500000])
def test_too_long_regex(app, length):
    policy = {"version": 1, "allow": [{"domain": "example.com", "subdomains": "a" * length}]}
    assert error_of(app.ask(policy, "www.example.com")) == ("INVALID_POLICY", "BAD_REGEX")


# Speed: reported, not judged

def test_speed(app, app_path, note):
    entries = [{"domain": f"site{i}.example", "subdomains": "www|api|cdn[0-9]+"} for i in range(1000)]
    policy = {"version": 1, "allow": entries}
    count = 0
    start = time.perf_counter()
    while count < 100 and time.perf_counter() - start < 5:
        assert app.ask(policy, "www.site999.example")["verdict"] == "ALLOWED"
        count += 1
    per_check = (time.perf_counter() - start) / count * 1000
    note(f"{app_path}: {per_check:.1f} ms per check with a policy of {len(entries)} regex entries")
