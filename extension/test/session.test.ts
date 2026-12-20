import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import type { LoginResult, PolicyResult } from "../src/server.ts";
import { type Session, SessionManager } from "../src/session.ts";

const POLICY = { version: 1, allow: [] };
const GOOD_LOGIN: LoginResult = { ok: true, token: "t", expiresInSeconds: 60 };
const GOOD_POLICY: PolicyResult = { kind: "policy", policy: POLICY, etag: '"a"' };

/** Stands in for Chrome and the web server. */
class World {
  stored: Session | undefined;
  alarm: number | null = null;
  time = 1_000_000;
  slow = false; // storing takes a while, as in Chrome
  loginReply: LoginResult | Promise<LoginResult> = GOOD_LOGIN;
  policyReply: PolicyResult | Promise<PolicyResult> = GOOD_POLICY;
  policyRequests: (string | undefined)[][] = [];

  /** A new manager on the same storage is what happens when Chrome restarts the background. */
  manager(): SessionManager {
    return new SessionManager({
      load: async () => this.stored,
      save: async (value) => {
        if (this.slow) await settle();
        this.stored = value;
      },
      scheduleExpiry: async (time) => void (this.alarm = time),
      login: async () => this.loginReply,
      fetchPolicy: async (token, etag) => {
        this.policyRequests.push([token, etag]);
        return this.policyReply;
      },
      now: () => this.time,
    });
  }
}

let world: World;
let session: SessionManager;

beforeEach(() => {
  world = new World();
  session = world.manager();
});

/** Lets everything that is ready to run finish. */
const settle = () => new Promise((resolve) => setImmediate(resolve));

test("starts logged out", async () => {
  assert.deepEqual(await session.status(), { state: "LOGGED_OUT" });
});

test("login", async () => {
  assert.deepEqual(await session.login("dana", "pw"), { state: "ACTIVE", username: "dana" });
  assert.deepEqual(world.stored, {
    state: "ACTIVE", username: "dana", token: "t", expiresAt: 1_060_000, policy: POLICY, etag: '"a"',
  });
  assert.equal(world.alarm, 1_060_000);
});

test("the password is not stored", async () => {
  await session.login("dana", "my-password");
  assert.ok(!JSON.stringify(world.stored).includes("my-password"));
});

test("failed logins give the reason", async () => {
  for (const error of ["INVALID_CREDENTIALS", "SERVER_UNREACHABLE", "SERVER_ERROR"] as const) {
    world.loginReply = { ok: false, error };
    assert.deepEqual(await session.login("dana", "pw"), { state: "LOGGED_OUT", reason: error });
  }
});

test("a login without a policy fails", async () => {
  world.policyReply = { kind: "error", error: "SERVER_UNREACHABLE" };
  assert.deepEqual(await session.login("dana", "pw"), { state: "LOGGED_OUT", reason: "SERVER_UNREACHABLE" });
  world.policyReply = { kind: "error", error: "INVALID_TOKEN" };
  assert.deepEqual(await session.login("dana", "pw"), { state: "LOGGED_OUT", reason: "SERVER_ERROR" });
});

test("shows progress during a login", async () => {
  const reply = Promise.withResolvers<LoginResult>();
  world.loginReply = reply.promise;
  const login = session.login("dana", "pw");
  await settle();
  assert.deepEqual(await session.status(), { state: "LOGGING_IN" });
  reply.resolve(GOOD_LOGIN);
  assert.equal((await login).state, "ACTIVE");
});

test("a logout during a login wins", async () => {
  const reply = Promise.withResolvers<LoginResult>();
  world.loginReply = reply.promise;
  const login = session.login("dana", "pw");
  await settle();
  await session.logout();
  reply.resolve(GOOD_LOGIN);
  assert.deepEqual(await login, { state: "LOGGED_OUT" });
  assert.deepEqual(world.stored, { state: "LOGGED_OUT" });
});

test("a second login replaces the first", async () => {
  const slow = Promise.withResolvers<LoginResult>();
  world.loginReply = slow.promise;
  const first = session.login("dana", "pw");
  await settle();
  world.loginReply = GOOD_LOGIN;
  await session.login("noam", "pw");
  slow.resolve(GOOD_LOGIN);
  assert.deepEqual(await first, { state: "ACTIVE", username: "noam" });
});

test("logout", async () => {
  await session.login("dana", "pw");
  assert.deepEqual(await session.logout(), { state: "LOGGED_OUT" });
  assert.deepEqual(world.stored, { state: "LOGGED_OUT" });
  assert.equal(world.alarm, null);
});

test("expiry", async () => {
  await session.login("dana", "pw");
  world.time = 1_059_999;
  assert.equal((await session.status()).state, "ACTIVE");
  world.time = 1_060_000;
  assert.deepEqual(await session.status(), { state: "LOGGED_OUT", reason: "EXPIRED" });
  assert.deepEqual(world.stored, { state: "LOGGED_OUT", reason: "EXPIRED" });
  world.policyRequests = [];
  await session.refresh();
  assert.deepEqual(world.policyRequests, []);
});

test("refresh: unchanged", async () => {
  await session.login("dana", "pw");
  const before = world.stored;
  world.policyReply = { kind: "unchanged" };
  assert.deepEqual(await session.refresh(), { status: { state: "ACTIVE", username: "dana" }, refresh: "UNCHANGED" });
  assert.deepEqual(world.policyRequests.at(-1), ["t", '"a"']);
  assert.equal(world.stored, before);
});

test("refresh: changed", async () => {
  await session.login("dana", "pw");
  world.policyReply = { kind: "policy", policy: { version: 1, deny: [] }, etag: '"b"' };
  assert.equal((await session.refresh()).refresh, "UPDATED");
  assert.deepEqual(world.stored, {
    state: "ACTIVE", username: "dana", token: "t", expiresAt: 1_060_000, policy: { version: 1, deny: [] }, etag: '"b"',
  });
});

test("refresh: server not available keeps the policy", async () => {
  await session.login("dana", "pw");
  const before = world.stored;
  for (const error of ["SERVER_UNREACHABLE", "SERVER_ERROR"] as const) {
    world.policyReply = { kind: "error", error };
    assert.deepEqual(await session.refresh(), { status: { state: "ACTIVE", username: "dana" }, refresh: "FAILED" });
    assert.equal(world.stored, before);
  }
});

test("refresh: token rejected ends the login", async () => {
  await session.login("dana", "pw");
  world.policyReply = { kind: "error", error: "INVALID_TOKEN" };
  assert.deepEqual(await session.refresh(), { status: { state: "LOGGED_OUT", reason: "REJECTED" } });
});

test("a policy that arrives after logout is discarded", async () => {
  await session.login("dana", "pw");
  const reply = Promise.withResolvers<PolicyResult>();
  world.policyReply = reply.promise;
  const refresh = session.refresh();
  await settle();
  await session.logout();
  reply.resolve(GOOD_POLICY);
  assert.deepEqual(await refresh, { status: { state: "LOGGED_OUT" } });
  assert.deepEqual(world.stored, { state: "LOGGED_OUT" });
});

test("the login survives a restart of the background", async () => {
  await session.login("dana", "pw");
  assert.deepEqual(await world.manager().status(), { state: "ACTIVE", username: "dana" });
});

test("a policy error that is reported during a logout does not undo it", async () => {
  await session.login("dana", "pw");
  world.slow = true;
  const logout = session.logout(); // not stored yet
  await Promise.all([session.reportPolicyError('"a"', "bad"), logout]);
  assert.deepEqual(await session.status(), { state: "LOGGED_OUT" });
});

test("a policy error that is reported during a refresh does not undo it", async () => {
  await session.login("dana", "pw");
  world.policyReply = { kind: "policy", policy: { version: 1, deny: [] }, etag: '"b"' };
  world.slow = true;
  await Promise.all([session.refresh(), session.reportPolicyError('"a"', "bad")]);
  assert.deepEqual(await session.status(), { state: "ACTIVE", username: "dana" });
});
