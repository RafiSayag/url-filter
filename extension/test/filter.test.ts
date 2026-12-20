import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";

import { Application } from "../src/application.ts";
import { Filter } from "../src/filter.ts";
import { Approvals } from "../src/rules.ts";
import type { PolicyResult } from "../src/server.ts";
import { type Session, SessionManager } from "../src/session.ts";
import { FakePort } from "./fake_port.ts";
import { FakeRules } from "./fake_rules.ts";

const FIRST = { version: 1, allow: [] };
const SECOND = { version: 1, deny: [] };

let ports: FakePort[];
let chromeRules: FakeRules;
let stored: Session | undefined;
let policyReply: PolicyResult;
let session: SessionManager;
let application: Application;
let filter: Filter;

/** The parts are put together as in background.ts. */
beforeEach(() => {
  ports = [];
  chromeRules = new FakeRules();
  stored = undefined;
  policyReply = { kind: "policy", policy: FIRST, etag: '"1"' };
  session = new SessionManager({
    load: async () => stored,
    save: async (value) => {
      await filter.clear();
      stored = value;
      await filter.clear();
      void filter.sessionChanged();
    },
    scheduleExpiry: async () => {},
    login: async () => ({ ok: true, token: "t", expiresInSeconds: 60 }),
    fetchPolicy: async () => policyReply,
    now: () => 0,
  });
  application = new Application(
    () => {
      ports.push(new FakePort());
      return ports.at(-1)!;
    },
    { stateChanged: () => {}, reconnected: () => void filter.probe() },
  );
  filter = new Filter(session, application, new Approvals(chromeRules));
});

afterEach(() => application.disconnect()); // no timers left behind

const settle = () => new Promise((resolve) => setImmediate(resolve));
const requests = () => ports.at(-1)!.requests;
const answer = (id: number, body: object) => ports.at(-1)!.send({ id, ...body });

/** Logs in and answers the probe. */
async function logIn() {
  await session.login("dana", "pw");
  await settle();
  answer(1, { verdict: "BLOCKED" });
  await settle();
}

test("nothing is asked before login", async () => {
  await filter.sessionChanged();
  assert.deepEqual(await filter.check("http://example.com/"), { cause: "NOT_LOGGED_IN" });
  assert.equal(ports.length, 0);
});

test("login starts the application and tries the policy", async () => {
  await session.login("dana", "pw");
  await settle();
  assert.deepEqual(requests(), [{ id: 1, policy: FIRST, domain: "probe.invalid" }]);
});

test("an allowed domain is approved in Chrome, and not asked about again", async () => {
  await logIn();
  const result = filter.check("https://user@Example.com:8443/path?q#f");
  await settle();
  assert.equal(requests().at(-1)!.domain, "example.com");
  answer(2, { verdict: "ALLOWED" });
  assert.deepEqual(await result, { verdict: "ALLOWED" });
  assert.deepEqual(chromeRules.filters, ["|http://example.com^", "|https://example.com^"]);
  assert.equal(filter.isApproved("http://example.com/other"), true);
  assert.equal(filter.isApproved("http://www.example.com/"), false);
  assert.deepEqual(await filter.check("http://example.com/"), { verdict: "ALLOWED" });
  assert.equal(requests().length, 2);
});

test("a blocked domain is not approved, and not asked about again", async () => {
  await logIn();
  const result = filter.check("http://example.com/");
  await settle();
  answer(2, { verdict: "BLOCKED" });
  assert.deepEqual(await result, { verdict: "BLOCKED" });
  assert.deepEqual(await filter.check("https://example.com/x"), { verdict: "BLOCKED" });
  assert.equal(requests().length, 2);
  assert.deepEqual(chromeRules.rules, []);
});

test("many requests for one new domain are one question", async () => {
  await logIn();
  const results = ["http://a/1", "https://a/2", "ws://a/"].map((url) => filter.check(url));
  await settle();
  assert.equal(requests().length, 2);
  answer(2, { verdict: "ALLOWED" });
  await Promise.all(results);
  assert.equal(chromeRules.rules.length, 4); // http, https, ws, wss
});

test("approvals and verdicts end with the login and with the policy", async () => {
  await logIn();
  for (const change of [() => session.refresh(), () => session.logout()]) {
    const result = filter.check("http://example.com/");
    await settle();
    answer(requests().at(-1)!.id, { verdict: "ALLOWED" });
    await result;
    assert.equal(chromeRules.rules.length, 2);
    policyReply = { kind: "policy", policy: SECOND, etag: '"2"' };
    await change();
    assert.deepEqual(chromeRules.rules, []);
    assert.equal(filter.isApproved("http://example.com/"), false);
    await settle();
  }
});

test("other addresses are not checked", async () => {
  await logIn();
  for (const url of ["ftp://example.com/", "file:///c:/", "chrome://settings/", "javascript:0"]) {
    assert.equal("cause" in (await filter.check(url)), true);
  }
  assert.equal(requests().length, 1);
});

test("an invalid address is not asked", async () => {
  await logIn();
  assert.equal("cause" in (await filter.check("no address")), true);
  assert.equal(requests().length, 1);
});

test("an invalid policy blocks everything, until there is a new one", async () => {
  await session.login("dana", "pw");
  await settle();
  answer(1, { error: { code: "INVALID_POLICY", detail: "BAD_REGEX", message: "bad" } });
  await settle();
  const status = { state: "POLICY_ERROR", username: "dana", message: "bad" };
  assert.deepEqual(await session.status(), status);
  assert.deepEqual(await filter.check("http://example.com/"), { cause: "POLICY_ERROR", message: "bad" });
  assert.equal(requests().length, 1);

  policyReply = { kind: "unchanged" };
  assert.deepEqual(await session.refresh(), { status, refresh: "UNCHANGED" });

  policyReply = { kind: "policy", policy: SECOND, etag: '"2"' };
  assert.deepEqual(await session.refresh(), { status: { state: "ACTIVE", username: "dana" }, refresh: "UPDATED" });
  await settle();
  assert.deepEqual(requests().at(-1), { id: 2, policy: SECOND, domain: "probe.invalid" });
});

test("other errors concern only the one domain", async () => {
  await logIn();
  const result = filter.check("http://[::1]/");
  await settle();
  answer(2, { error: { code: "INVALID_DOMAIN", detail: "BAD_NAME", message: "m" } });
  assert.deepEqual(await result, { cause: "CHECK_FAILED", message: "m" });
  assert.equal((await session.status()).state, "ACTIVE");
});

test("an answer for the old policy is not used", async () => {
  await logIn();
  const result = filter.check("http://example.com/");
  await settle();
  policyReply = { kind: "policy", policy: SECOND, etag: '"2"' };
  await session.refresh();
  await settle();
  answer(2, { verdict: "ALLOWED" }); // for the first policy
  await settle();
  const last = requests().at(-1)!;
  assert.deepEqual([last.domain, last.policy], ["example.com", SECOND]);
  answer(last.id, { verdict: "BLOCKED" });
  assert.deepEqual(await result, { verdict: "BLOCKED" });
});

test("logout ends the application and the waiting checks", async () => {
  await logIn();
  const result = filter.check("http://example.com/");
  await settle();
  await session.logout();
  assert.deepEqual(await result, { cause: "NOT_LOGGED_IN" });
  assert.equal(ports.at(-1)!.disconnected, true);
});

test("application not running", async () => {
  await logIn();
  const result = filter.check("http://example.com/");
  await settle();
  ports.at(-1)!.crash();
  assert.deepEqual(await result, { cause: "APPLICATION_NOT_RUNNING" });
});
