import assert from "node:assert/strict";
import { test } from "node:test";

import { fetchPolicy, login } from "../src/server.ts";

/** A server that gives one reply, and remembers the request. */
function replying(status: number, body: string | null, headers: Record<string, string> = {}) {
  const requests: { url: string; init: RequestInit }[] = [];
  const fetcher = async (url: string, init: RequestInit) => {
    requests.push({ url, init });
    return new Response(body, { status, headers });
  };
  return { fetcher, requests };
}

const unreachable = async () => {
  throw new TypeError("Failed to fetch");
};

test("login sends the credentials and returns the token", async () => {
  const { fetcher, requests } = replying(200, '{"token":"t","expires_in":60}');
  assert.deepEqual(await login("dana", "pw", fetcher), { ok: true, token: "t", expiresInSeconds: 60 });
  assert.equal(requests[0]?.url, "http://localhost:8080/login");
  assert.equal(requests[0]?.init.body, '{"username":"dana","password":"pw"}');
});

test("login failures", async () => {
  const error = async (status: number, body: string) => {
    const result = await login("dana", "pw", replying(status, body).fetcher);
    return result.ok ? "none" : result.error;
  };
  assert.equal(await error(401, '{"error":"INVALID_CREDENTIALS"}'), "INVALID_CREDENTIALS");
  for (const body of ["", "x", "[]", "null", "{}", '{"token":"t"}', '{"token":5,"expires_in":60}', '{"token":"t","expires_in":0}']) {
    assert.equal(await error(200, body), "SERVER_ERROR", body);
  }
  assert.equal(await error(500, '{"token":"t","expires_in":60}'), "SERVER_ERROR");
  assert.deepEqual(await login("dana", "pw", unreachable), { ok: false, error: "SERVER_UNREACHABLE" });
});

test("the first policy request has no If-None-Match", async () => {
  const { fetcher, requests } = replying(200, '{"version":1}', { ETag: '"a"' });
  assert.deepEqual(await fetchPolicy("t", undefined, fetcher), { kind: "policy", policy: { version: 1 }, etag: '"a"' });
  assert.deepEqual(requests[0]?.init.headers, { Authorization: "Bearer t" });
});

test("a refresh sends the ETag back", async () => {
  const { fetcher, requests } = replying(304, null);
  assert.deepEqual(await fetchPolicy("t", '"a"', fetcher), { kind: "unchanged" });
  assert.deepEqual(requests[0]?.init.headers, { Authorization: "Bearer t", "If-None-Match": '"a"' });
});

test("policy failures", async () => {
  const error = async (status: number, body: string | null, headers = {}) => {
    const result = await fetchPolicy("t", undefined, replying(status, body, headers).fetcher);
    return result.kind === "error" ? result.error : result.kind;
  };
  assert.equal(await error(401, "{}"), "INVALID_TOKEN");
  assert.equal(await error(304, null), "SERVER_ERROR"); // we have no policy yet
  assert.equal(await error(200, "{}"), "SERVER_ERROR"); // no ETag
  assert.equal(await error(200, "[]", { ETag: '"a"' }), "SERVER_ERROR");
  assert.equal(await error(500, "{}", { ETag: '"a"' }), "SERVER_ERROR");
  assert.deepEqual(await fetchPolicy("t", undefined, unreachable), { kind: "error", error: "SERVER_UNREACHABLE" });
});
