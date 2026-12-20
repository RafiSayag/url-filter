import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";

import { Application } from "../src/application.ts";
import { FakePort } from "./fake_port.ts";

const POLICY = { version: 1, allow: [] };
const ALLOWED = { kind: "verdict", verdict: "ALLOWED" };
const UNAVAILABLE = { kind: "unavailable" };

let ports: FakePort[];
let events: string[];
let application: Application;
const port = () => ports.at(-1)!;

beforeEach(() => {
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout"] });
  ports = [];
  events = [];
  application = new Application(
    () => {
      ports.push(new FakePort());
      return port();
    },
    { stateChanged: () => events.push(application.state), reconnected: () => events.push("reconnected") },
  );
});

test("is not started before connect()", async () => {
  assert.deepEqual(await application.check(POLICY, "a"), UNAVAILABLE);
  assert.equal(ports.length, 0);
});

test("a check", async () => {
  application.connect();
  const result = application.check(POLICY, "example.com");
  assert.deepEqual(port().requests, [{ id: 1, policy: POLICY, domain: "example.com" }]);
  port().send({ id: 1, verdict: "ALLOWED" });
  assert.deepEqual(await result, ALLOWED);
  assert.deepEqual(events, ["STARTING", "RUNNING"]);
});

test("answers are matched by id, and others are ignored", async () => {
  application.connect();
  const first = application.check(POLICY, "a");
  const second = application.check(POLICY, "b");
  port().send({ id: 2, verdict: "BLOCKED" });
  port().send({ id: 99, verdict: "BLOCKED" });
  port().send({ id: null, error: { code: "INVALID_REQUEST" } });
  port().send({ id: 1, verdict: "ALLOWED" });
  assert.deepEqual([await first, await second], [ALLOWED, { kind: "verdict", verdict: "BLOCKED" }]);
});

test("errors, and answers that make no sense, are never a verdict", async () => {
  application.connect();
  for (const answer of [{ error: { code: "INVALID_DOMAIN", message: "m" } }, { verdict: "allowed" }, { verdict: true }, {}]) {
    const result = application.check(POLICY, "a");
    port().send({ id: port().requests.at(-1)!.id, ...answer });
    assert.equal((await result).kind, "error");
  }
});

test("no answer within 5 seconds", async () => {
  application.connect();
  const result = application.check(POLICY, "a");
  mock.timers.tick(4_999);
  assert.equal(port().disconnected, false);
  mock.timers.tick(1);
  assert.deepEqual(await result, UNAVAILABLE);
  assert.equal(port().disconnected, true);
  assert.equal(application.state, "NOT_RUNNING");
});

test("a long queue is fine as long as answers keep coming", async () => {
  application.connect();
  const results = [1, 2, 3].map(() => application.check(POLICY, "a"));
  for (const id of [1, 2, 3]) {
    mock.timers.tick(4_000);
    port().send({ id, verdict: "ALLOWED" });
  }
  assert.deepEqual(await Promise.all(results), [ALLOWED, ALLOWED, ALLOWED]);
  mock.timers.tick(60_000); // nothing is waiting, so there is no limit
  assert.equal(application.state, "RUNNING");
});

test("a crash fails the waiting checks, and the application is started again", async () => {
  application.connect();
  const result = application.check(POLICY, "a");
  port().crash();
  assert.deepEqual(await result, UNAVAILABLE);
  mock.timers.tick(999);
  assert.equal(ports.length, 1);
  mock.timers.tick(1);
  assert.equal(ports.length, 2);
  assert.equal(events.at(-1), "reconnected");
});

test("waits longer after each failure, up to 10 seconds", () => {
  application.connect();
  for (const delay of [1_000, 2_000, 5_000, 10_000, 10_000]) {
    const count = ports.length;
    port().crash();
    mock.timers.tick(delay - 1);
    assert.equal(ports.length, count);
    mock.timers.tick(1);
    assert.equal(ports.length, count + 1);
  }
  assert.deepEqual(events.filter((e) => e !== "reconnected"), ["STARTING", "NOT_RUNNING"]);
});

test("an answer makes the next wait short again", async () => {
  application.connect();
  port().crash();
  mock.timers.tick(1_000);
  port().crash();
  mock.timers.tick(2_000);
  const result = application.check(POLICY, "a");
  port().send({ id: port().requests.at(-1)!.id, verdict: "ALLOWED" });
  await result;
  const count = ports.length;
  port().crash();
  mock.timers.tick(1_000);
  assert.equal(ports.length, count + 1);
});

test("a check does not wait for the next attempt", async () => {
  application.connect();
  port().crash();
  const result = application.check(POLICY, "a");
  assert.equal(ports.length, 2);
  port().send({ id: 1, verdict: "ALLOWED" });
  assert.deepEqual(await result, ALLOWED);
  mock.timers.tick(60_000);
  assert.equal(ports.length, 2); // the planned attempt was cancelled
});

test("a port that closes while we write to it", async () => {
  application.connect();
  port().broken = true;
  assert.deepEqual(await application.check(POLICY, "a"), UNAVAILABLE);
  assert.equal(application.state, "NOT_RUNNING");
});

test("disconnect() stops everything", async () => {
  application.connect();
  const result = application.check(POLICY, "a");
  application.disconnect();
  assert.deepEqual(await result, UNAVAILABLE);
  assert.equal(port().disconnected, true);
  mock.timers.tick(60_000);
  assert.equal(ports.length, 1);
});

test("events of an old port are ignored", async () => {
  application.connect();
  const old = port();
  old.crash();
  mock.timers.tick(1_000);
  const result = application.check(POLICY, "a");
  old.send({ id: 1, verdict: "BLOCKED" });
  old.crash();
  port().send({ id: 1, verdict: "ALLOWED" });
  assert.deepEqual(await result, ALLOWED);
});
