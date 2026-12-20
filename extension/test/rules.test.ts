import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { Approvals } from "../src/rules.ts";
import { FakeRules } from "./fake_rules.ts";

let chromeRules: FakeRules;
let approvals: Approvals;

beforeEach(() => {
  chromeRules = new FakeRules();
  approvals = new Approvals(chromeRules);
});

test("approving a host adds rules for exactly that host", async () => {
  assert.equal(await approvals.approve("http", "example.com", approvals.generation), true);
  assert.deepEqual(chromeRules.filters, ["|http://example.com^", "|https://example.com^"]);
  assert.notEqual(approvals.approvedAt("http", "example.com"), undefined);
  assert.equal(approvals.approvedAt("ws", "example.com"), undefined);
  assert.equal(approvals.approvedAt("http", "www.example.com"), undefined);
});

test("web sockets have their own rules", async () => {
  await approvals.approve("ws", "example.com", approvals.generation);
  assert.deepEqual(chromeRules.filters, ["|ws://example.com^", "|wss://example.com^"]);
});

test("approving at the same time, and again", async () => {
  const { generation } = approvals;
  await Promise.all(["a", "b", "a"].map((host) => approvals.approve("http", host, generation)));
  await approvals.approve("http", "a", generation);
  assert.equal(chromeRules.rules.length, 4);
});

test("clear removes everything", async () => {
  await approvals.approve("http", "a", approvals.generation);
  const cleared = approvals.clear();
  assert.equal(approvals.approvedAt("http", "a"), undefined); // at once
  await cleared;
  assert.deepEqual(chromeRules.rules, []);
});

test("an approval from before a clear is not used", async () => {
  const { generation } = approvals;
  await approvals.clear();
  assert.equal(await approvals.approve("http", "a", generation), false);
  assert.deepEqual(chromeRules.rules, []);
});

test("a clear during an approval wins", async () => {
  const approving = approvals.approve("http", "a", approvals.generation);
  await Promise.resolve(); // the approval has started
  await approvals.clear();
  assert.equal(await approving, false);
  assert.deepEqual(chromeRules.rules, []);
  assert.equal(approvals.approvedAt("http", "a"), undefined);
});

test("approvals survive a restart of the background", async () => {
  await approvals.approve("http", "a", approvals.generation);
  await approvals.approve("ws", "b", approvals.generation);
  const restarted = new Approvals(chromeRules);
  await restarted.load();
  assert.equal(restarted.approvedAt("http", "a"), 0);
  assert.equal(restarted.approvedAt("ws", "b"), 0);
  assert.equal(await restarted.approve("http", "c", restarted.generation), true);
  assert.equal(chromeRules.rules.length, 6);
});

test("when Chrome refuses a rule, the host is not approved", async () => {
  chromeRules.fail = true;
  await assert.rejects(approvals.approve("http", "a", approvals.generation));
  assert.equal(approvals.approvedAt("http", "a"), undefined);
  chromeRules.fail = false;
  assert.equal(await approvals.approve("http", "a", approvals.generation), true);
});

test("when there are too many, the oldest approval ends", async () => {
  const few = new Approvals(chromeRules, 2);
  for (const host of ["a", "b", "c"]) assert.equal(await few.approve("http", host, few.generation), true);
  assert.equal(few.approvedAt("http", "a"), undefined);
  assert.deepEqual(chromeRules.filters, ["|http://b^", "|https://b^", "|http://c^", "|https://c^"]);

  const restarted = new Approvals(chromeRules, 2);
  await restarted.load();
  await restarted.approve("http", "a", restarted.generation); // again
  assert.deepEqual(chromeRules.filters, ["|http://c^", "|https://c^", "|http://a^", "|https://a^"]);
});
