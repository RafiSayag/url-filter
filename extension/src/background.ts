// The extension's background: connects the parts to Chrome.
// Chrome stops it when idle and starts it again on the next event, so everything that
// must survive is in chrome.storage.session, which is kept in memory until Chrome closes.

import { Application } from "./application.ts";
import { Filter } from "./filter.ts";
import type { Answer, Changed, Failure, Reply, Request } from "./messages.ts";
import { Approvals, fixedRules } from "./rules.ts";
import { fetchPolicy, login, SERVER } from "./server.ts";
import { type Session, SessionManager } from "./session.ts";
import { type Outcome, type Visit, Visits } from "./visits.ts";

const EXPIRY_ALARM = "expiry";
const APPLICATION = "com.url_filter.app";
const CHECKING_PAGE = chrome.runtime.getURL("checking.html");
const VISIT_KEY = "visit:";
const STARTED_KEY = "started";

const session = new SessionManager({
  load: async () => (await chrome.storage.session.get<{ session?: Session }>("session")).session,
  save: async (value) => {
    // Every change of the session ends the approvals. Before it, so that none are left if
    // Chrome stops us in between; after it, for checks that finished in between.
    await filter.clear();
    await chrome.storage.session.set({ session: value });
    await filter.clear();
    void filter.sessionChanged();
    notifyPages("session");
  },
  scheduleExpiry: async (time) => {
    if (time === null) await chrome.alarms.clear(EXPIRY_ALARM);
    else await chrome.alarms.create(EXPIRY_ALARM, { when: time });
  },
  login: (username, password) => login(username, password),
  fetchPolicy: (token, etag) => fetchPolicy(token, etag),
  now: () => Date.now(),
});

const application = new Application(
  () => {
    const port = chrome.runtime.connectNative(APPLICATION);
    port.onDisconnect.addListener(() => {
      console.warn("Application disconnected:", chrome.runtime.lastError?.message);
    });
    return port;
  },
  { stateChanged: () => notifyPages("session"), reconnected: () => void filter.probe() },
);

const approvals = new Approvals({
  get: () => chrome.declarativeNetRequest.getSessionRules(),
  update: (change) => chrome.declarativeNetRequest.updateSessionRules(change),
});

const filter = new Filter(session, application, approvals);

const visits = new Visits({
  reload: (tabId) => void chrome.tabs.reload(tabId).catch(() => {}), // the tab may be gone
  changed: (tabId, visit) => {
    const key = VISIT_KEY + tabId;
    if (visit) {
      void chrome.storage.session.set({ [key]: visit });
      chrome.action.setBadgeText({ tabId, text: visit.needsReload ? "\u21bb" : "" }).catch(() => {});
    } else {
      void chrome.storage.session.remove(key);
    }
    notifyPages("visit");
  },
});

/** Every event waits for this, so that it finds the state from before a restart. */
const ready = (async () => {
  const rules = fixedRules(chrome.runtime.id, CHECKING_PAGE, SERVER);
  const old = await chrome.declarativeNetRequest.getDynamicRules();
  await chrome.declarativeNetRequest.updateDynamicRules({ removeRuleIds: old.map((rule) => rule.id), addRules: rules });

  await approvals.load();
  if (!(await session.active())) await filter.clear();
  for (const [key, visit] of Object.entries(await chrome.storage.session.get<Record<string, unknown>>())) {
    if (key.startsWith(VISIT_KEY)) visits.restore(Number(key.slice(VISIT_KEY.length)), visit as Visit);
  }
  void filter.sessionChanged();

  // Chrome can open pages before it has loaded the extension. This storage is empty when Chrome
  // has just started, or the extension was just installed, but not when only we were restarted.
  if (!(await chrome.storage.session.get(STARTED_KEY))[STARTED_KEY]) {
    await chrome.storage.session.set({ [STARTED_KEY]: true });
    for (const tab of await chrome.tabs.query({})) {
      if (tab.id !== undefined && tab.url !== undefined) await ensureApproved(tab.id, tab.url);
    }
  }
})();

// Chrome starts us only for events that we listen to. The work is done above.
chrome.runtime.onStartup.addListener(() => {});
chrome.runtime.onInstalled.addListener(() => {});

/** Sends a tab that shows a page of a domain that is not approved to the checking page. */
async function ensureApproved(tabId: number, url: string): Promise<void> {
  if (!/^https?:/.test(url) || filter.isApproved(url)) return;
  visits.continueVisit(tabId);
  await chrome.tabs.update(tabId, { url: `${CHECKING_PAGE}?${url}` }).catch(() => {}); // the tab may be gone
}

function notifyPages(what: Changed["what"]): void {
  // Fails if no page is open, which is fine
  chrome.runtime.sendMessage({ type: "changed", what } satisfies Changed).catch(() => {});
}

async function handle(request: Request, sender: chrome.runtime.MessageSender): Promise<Reply | Answer> {
  await ready;
  const reply = (result: Omit<Reply, "application">): Reply => ({ ...result, application: application.state });
  switch (request.type) {
    case "status": {
      const visit = request.tabId === undefined ? undefined : visits.get(request.tabId);
      return reply({ status: await session.status(), ...(visit && { visit }) });
    }
    case "login":
      return reply({ status: await session.login(request.username, request.password) });
    case "logout":
      return reply({ status: await session.logout() });
    case "refresh":
      return reply(await session.refresh());
    case "check": {
      const answer = await check(request.url);
      // The checking page now goes on to the address, which is still the same visit
      const inTab = sender.frameId === 0 && sender.url?.startsWith(CHECKING_PAGE); // not in a page's frame
      const tabId = inTab ? sender.tab?.id : undefined;
      if (tabId !== undefined && "verdict" in answer && answer.verdict === "ALLOWED") visits.continueVisit(tabId);
      return answer;
    }
  }
}

async function check(url: string): Promise<Answer> {
  try {
    return await filter.check(url);
  } catch (error) {
    // For example, if Chrome refuses a rule
    return { cause: "CHECK_FAILED", message: String(error) };
  }
}

chrome.runtime.onMessage.addListener((request: Request, sender, reply: (value: Reply | Answer | Failure) => void) => {
  handle(request, sender).then(reply, (error: unknown) => reply({ failure: String(error) }));
  return true; // the reply comes later
});

chrome.alarms.onAlarm.addListener(async (alarm) => {
  await ready;
  if (alarm.name === EXPIRY_ALARM) await session.status(); // ends the session if it has expired
});

// Content of pages: blocked first, then checked

chrome.webRequest.onErrorOccurred.addListener(
  (details) => {
    if (details.error === "net::ERR_BLOCKED_BY_CLIENT" && details.type !== "main_frame") void contentBlocked(details);
  },
  { urls: ["<all_urls>"] },
);

async function contentBlocked({ url, tabId, timeStamp }: { url: string; tabId: number; timeStamp: number }) {
  await ready;
  const page = tabId < 0 ? undefined : visits.checking(tabId); // no tab: a service worker, for example
  const answer = await check(url);
  if (page) visits.checked(page, outcomeOf(answer, url, timeStamp));
}

function outcomeOf(answer: Answer, url: string, blockedAt: number): Outcome {
  if ("verdict" in answer) {
    if (answer.verdict === "BLOCKED") return { kind: "blocked", domain: new URL(url).hostname };
    // If it was already approved, somebody else blocked it, such as an ad blocker
    return { kind: filter.approvedAfter(url, blockedAt) ? "approved" : "nothing" };
  }
  const domain = URL.canParse(url) ? new URL(url).hostname : url;
  if (answer.cause === "CHECK_FAILED") return { kind: "blocked", domain, reason: answer.message };
  if (answer.cause === "APPLICATION_NOT_RUNNING") {
    return { kind: "blocked", domain, reason: "the filtering application was not running" };
  }
  return { kind: "nothing" }; // the popup shows the state of the login
}

// Pages

/** Tabs whose page is being requested by sending a form. */
const formTabs = new Set<number>();

chrome.webRequest.onBeforeRequest.addListener(
  ({ tabId, method }) => {
    if (method === "POST") formTabs.add(tabId);
    else formTabs.delete(tabId);
    return undefined;
  },
  { urls: ["<all_urls>"], types: ["main_frame"] },
);

chrome.webNavigation.onCommitted.addListener(async (details) => {
  if (details.frameId !== 0 || details.documentLifecycle === "prerender") return;
  const { tabId, url } = details;
  const formResult = formTabs.delete(tabId);
  await ready;
  visits.committed(tabId, { redirect: details.transitionQualifiers.includes("client_redirect"), formResult });

  // Chrome can show a page without a request that the rules could stop: from memory with the
  // Back button, or from the site's service worker.
  await ensureApproved(tabId, url);
});

chrome.webNavigation.onCompleted.addListener(async ({ frameId, tabId }) => {
  await ready;
  if (frameId === 0) visits.completed(tabId);
});

chrome.tabs.onRemoved.addListener(async (tabId) => {
  await ready;
  visits.closed(tabId);
});
