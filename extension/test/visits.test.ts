import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";

import { type Page, type Visit, Visits } from "../src/visits.ts";

const TAB = 7;
const USER = { redirect: false, formResult: false };
const REDIRECT = { redirect: true, formResult: false };

let visits: Visits;
let reloads: number;
let last: Visit | null;

beforeEach(() => {
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout", "Date"], now: 1_000_000 });
  reloads = 0;
  last = null;
  visits = new Visits({
    reload: () => reloads++,
    changed: (_tabId, visit) => (last = visit && structuredClone(visit)),
  });
});

const approve = (page: Page = visits.checking(TAB)) => visits.checked(page, { kind: "approved" });
const block = (domain: string, page: Page = visits.checking(TAB)) => visits.checked(page, { kind: "blocked", domain });

/** The page loads, and one domain is approved meanwhile. */
function loadWithApproval(options = USER): void {
  visits.committed(TAB, options);
  approve();
  visits.completed(TAB);
}

test("reloads once for a batch of approvals, after 400 ms of quiet", () => {
  visits.committed(TAB, USER);
  const pages = [1, 2, 3].map(() => visits.checking(TAB));
  visits.completed(TAB);
  for (const page of pages) {
    approve(page);
    mock.timers.tick(399);
  }
  assert.equal(reloads, 0);
  mock.timers.tick(1);
  assert.equal(reloads, 1);
  mock.timers.tick(60_000);
  assert.equal(reloads, 1);
});

test("waits for checks that are still running", () => {
  visits.committed(TAB, USER);
  const slow = visits.checking(TAB);
  approve();
  visits.completed(TAB);
  mock.timers.tick(2_000);
  assert.equal(reloads, 0);
  visits.checked(slow, { kind: "nothing" });
  mock.timers.tick(400);
  assert.equal(reloads, 1);
});

test("waits until the page has finished loading", () => {
  visits.committed(TAB, USER);
  approve();
  mock.timers.tick(5_000);
  assert.equal(reloads, 0);
  visits.completed(TAB);
  mock.timers.tick(400);
  assert.equal(reloads, 1);
});

test("but not longer than 10 seconds", () => {
  visits.committed(TAB, USER);
  approve();
  mock.timers.tick(9_999);
  assert.equal(reloads, 0);
  mock.timers.tick(1);
  assert.equal(reloads, 1);
});

test("no reload when nothing was approved", () => {
  visits.committed(TAB, USER);
  block("ads.example");
  visits.checked(visits.checking(TAB), { kind: "nothing" });
  visits.completed(TAB);
  mock.timers.tick(60_000);
  assert.equal(reloads, 0);
  assert.deepEqual(last, { reloads: 0, blocked: [{ domain: "ads.example" }], needsReload: false });
});

test("after three reloads, the user is asked", () => {
  loadWithApproval();
  for (const count of [1, 2, 3]) {
    mock.timers.tick(400);
    assert.equal(reloads, count);
    loadWithApproval();
  }
  mock.timers.tick(60_000);
  assert.equal(reloads, 3);
  assert.equal(last?.needsReload, true);
});

test("redirects and the checking page continue the visit", () => {
  loadWithApproval();
  mock.timers.tick(400);
  visits.committed(TAB, USER); // our reload
  assert.equal(visits.get(TAB)?.reloads, 1);
  visits.committed(TAB, REDIRECT);
  assert.equal(visits.get(TAB)?.reloads, 1);
  visits.continueVisit(TAB);
  visits.committed(TAB, USER);
  assert.equal(visits.get(TAB)?.reloads, 1);
});

test("the blocked list belongs to the page, not to the visit", () => {
  loadWithApproval();
  block("ads.example");
  mock.timers.tick(400);
  visits.committed(TAB, USER); // our reload
  assert.deepEqual(visits.get(TAB), { reloads: 1, blocked: [], needsReload: false });
});

test("the user's navigation begins a new visit", () => {
  loadWithApproval();
  block("ads.example");
  mock.timers.tick(400);
  visits.committed(TAB, USER); // our reload
  visits.committed(TAB, USER); // the user
  assert.deepEqual(visits.get(TAB), { reloads: 0, blocked: [], needsReload: false });
});

test("a domain that is approved long after loading does not reload the page", () => {
  visits.committed(TAB, USER);
  visits.completed(TAB);
  mock.timers.tick(6_000);
  approve();
  mock.timers.tick(400);
  assert.equal(reloads, 0);
  assert.equal(last?.needsReload, true);
});

test("the result of a form is not reloaded", () => {
  loadWithApproval({ redirect: false, formResult: true });
  mock.timers.tick(400);
  assert.equal(reloads, 0);
  assert.equal(last?.needsReload, true);
});

test("answers for a previous page do not reload the next one", () => {
  visits.committed(TAB, USER);
  const old = visits.checking(TAB);
  visits.committed(TAB, USER);
  visits.completed(TAB);
  approve(old);
  block("ads.example", old);
  mock.timers.tick(60_000);
  assert.equal(reloads, 0);
  assert.deepEqual(visits.get(TAB)?.blocked, []);
});

test("a navigation cancels a planned reload", () => {
  loadWithApproval();
  mock.timers.tick(399);
  visits.committed(TAB, USER);
  mock.timers.tick(60_000);
  assert.equal(reloads, 0);
});

test("a closed tab is forgotten", () => {
  loadWithApproval();
  const page = visits.checking(TAB);
  visits.closed(TAB);
  approve(page);
  mock.timers.tick(60_000);
  assert.equal(reloads, 0);
  assert.equal(last, null);
  assert.equal(visits.get(TAB), undefined);
});

test("a blocked domain is listed once, with a reason if it is not the policy", () => {
  visits.committed(TAB, USER);
  block("a");
  block("a");
  visits.checked(visits.checking(TAB), { kind: "blocked", domain: "b", reason: "r" });
  assert.deepEqual(last?.blocked, [{ domain: "a" }, { domain: "b", reason: "r" }]);
});

test("pages that were open before the extension are not reloaded", () => {
  approve();
  mock.timers.tick(400);
  assert.equal(reloads, 0);
  assert.equal(last?.needsReload, true);
});

test("the reload count survives a restart of the background", () => {
  visits.restore(TAB, { reloads: 3, blocked: [], needsReload: false });
  visits.committed(TAB, REDIRECT);
  approve();
  visits.completed(TAB);
  mock.timers.tick(400);
  assert.equal(reloads, 0);
  assert.equal(last?.needsReload, true);
});
