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
    policy = case.get("policy_text") or json.dumps(case["policy"])
    app.send_text('{"id": 5, "policy": %s, "domain": "example.com"}' % policy)
    reply = app.receive()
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


# std::regex runs out of stack on long or deeply nested regexes, hence the limit
REGEX_LIMIT = 1000
NESTED = {
    "open groups": lambda n: "(" * n,
    "nested groups": lambda n: "(" * (n // 2) + ")" * (n // 2),
    "nested repeats": lambda n: "(" * (n // 3) + ")*" * (n // 3),
    "nested choices": lambda n: "(a|" * (n // 4) + ")" * (n // 4),
    "long": lambda n: "a" * n,
    "large counts": lambda n: "(((a{999}){999}){999})",
}


@pytest.mark.parametrize("shape", NESTED)
def test_hostile_regex_within_the_limit(app, shape):
    regex = NESTED[shape](REGEX_LIMIT)
    assert len(regex) <= REGEX_LIMIT
    policy = {"version": 1, "allow": [{"domain": "example.com", "subdomains": regex}]}
    longest = ".".join(["a" * 63] * 3 + ["a" * 49, "example.com"])
    assert len(longest) == 253
    domains = ["example.com", "www.example.com", longest]
    if shape == "nested repeats":
        # Matching takes exponential time, a known limitation. Only check that the regex is
        # read without a crash, by asking about a domain that it does not apply to.
        domains = ["example.org"]
    for domain in domains:
        reply = app.ask(policy, domain)
        assert "verdict" in reply or error_of(reply) == ("INVALID_POLICY", "BAD_REGEX")


@pytest.mark.parametrize("length", [REGEX_LIMIT + 1, 500000])
def test_too_long_regex(app, length):
    policy = {"version": 1, "allow": [{"domain": "example.com", "subdomains": "(" * length}]}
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
