// Rule priorities: 1 = block everything (static), 2 = send page visits to the
// checking page (dynamic), 3 = approved domains (session) and the extension's
// own requests to the web server (dynamic).
const WEB_SERVER = "http://localhost:8123/";
const SETTLE_MS = 400;        // wait for this much quiet before reloading
const LOAD_GRACE_MS = 3000;   // still "initial load" for this long after completion
const MAX_LOAD_WAIT_MS = 10000; // with waitForLoad: do not wait longer than this
const APP_DELAY_MS = 20;      // pretend round trip to the application

// waitForLoad: reload only after the page has finished loading.
const config = { maxReloads: 3, waitForLoad: false };
let state = { loggedIn: false, mode: "allow", domains: [] };
let nextRuleId = 1;
const verdicts = new Map();   // "http|host" or "ws|host" -> Promise<verdict>
const tabs = new Map();
const log = [];
Object.assign(globalThis, { proto: { config, log, tabs, setState, verdicts } });

const ready = (async () => {
  state = (await chrome.storage.session.get("state")).state ?? state;
  for (const rule of await chrome.declarativeNetRequest.getSessionRules()) {
    nextRuleId = Math.max(nextRuleId, rule.id + 1);
    const m = /^\|(http|ws)s?:\/\/(.*)\^$/.exec(rule.condition.urlFilter);
    if (m) verdicts.set(`${m[1]}|${m[2]}`, Promise.resolve("ALLOWED"));
  }
  await chrome.declarativeNetRequest.updateDynamicRules({
    removeRuleIds: [1, 2],
    addRules: [{
      id: 1, priority: 2,
      action: { type: "redirect", redirect: { regexSubstitution: chrome.runtime.getURL("checking.html") + "#\\0" } },
      condition: { regexFilter: "^https?://.*", resourceTypes: ["main_frame"] },
    }, {
      // The block-all rule also applies to the extension itself. Only requests
      // that it makes are exempt, so pages still cannot reach the server.
      id: 2, priority: 3,
      action: { type: "allow" },
      condition: { urlFilter: "|" + WEB_SERVER, initiatorDomains: [chrome.runtime.id], resourceTypes: ["xmlhttprequest"] },
    }],
  });
})();

// Stands in for the C++ application.
async function fakeApplication(host) {
  await new Promise((r) => setTimeout(r, APP_DELAY_MS));
  const listed = state.domains.some((d) => host === d || host.endsWith("." + d));
  return listed === (state.mode === "allow") ? "ALLOWED" : "BLOCKED";
}

function check(url) {
  const { protocol, hostname } = new URL(url);
  const family = protocol.startsWith("ws") ? "ws" : "http";
  const key = `${family}|${hostname}`;
  if (!verdicts.has(key)) {
    verdicts.set(key, (async () => {
      const verdict = await fakeApplication(hostname);
      log.push({ t: Date.now(), host: hostname, verdict });
      if (verdict === "ALLOWED") {
        // Anchored on scheme and host. "requestDomains" would also allow subdomains.
        await chrome.declarativeNetRequest.updateSessionRules({
          addRules: [family, family + "s"].map((scheme) => ({
            id: nextRuleId++, priority: 3,
            action: { type: "allow" },
            condition: {
              urlFilter: `|${scheme}://${hostname}^`,
              resourceTypes: ["main_frame", "sub_frame", "stylesheet", "script", "image", "font", "object",
                "xmlhttprequest", "ping", "csp_report", "media", "websocket", "webtransport", "webbundle", "other"],
            },
          })),
        });
      }
      return verdict;
    })());
  }
  return verdicts.get(key);
}

async function setState(next) {
  await ready;
  state = next;
  verdicts.clear();
  tabs.clear();
  await chrome.storage.session.set({ state });
  const old = await chrome.declarativeNetRequest.getSessionRules();
  await chrome.declarativeNetRequest.updateSessionRules({ removeRuleIds: old.map((r) => r.id) });
}

function settle(tabId, tab) {
  clearTimeout(tab.timer);
  tab.timer = setTimeout(() => {
    if (tabs.get(tabId) !== tab || tab.pending > 0 || tab.fresh.size === 0) return;
    if (config.waitForLoad && tab.deadline === Infinity && Date.now() < tab.committed + MAX_LOAD_WAIT_MS) {
      return settle(tabId, tab); // look again later
    }
    if (Date.now() < tab.deadline && tab.reloads < config.maxReloads) {
      tab.reloads++;
      tab.ownReload = true;
      tab.fresh.clear();
      chrome.tabs.reload(tabId);
    } else {
      tab.needsReload = true;
      chrome.action.setBadgeText({ tabId, text: "\u21bb" });
    }
  }, SETTLE_MS);
}

chrome.webNavigation.onCommitted.addListener((d) => {
  if (d.frameId !== 0 || !/^https?:/.test(d.url)) return;
  const old = tabs.get(d.tabId);
  if (old?.ownReload) {
    old.ownReload = false;
    old.deadline = Infinity;
    old.committed = Date.now();
  } else {
    tabs.set(d.tabId, { url: d.url, committed: Date.now(), reloads: 0, pending: 0, fresh: new Set(), allowed: new Set(),
      denied: new Set(), deadline: Infinity, needsReload: false });
  }
});

chrome.webNavigation.onCompleted.addListener((d) => {
  const tab = d.frameId === 0 && tabs.get(d.tabId);
  if (tab) tab.deadline = Date.now() + LOAD_GRACE_MS;
});

chrome.tabs.onRemoved.addListener((tabId) => tabs.delete(tabId));

chrome.webRequest.onErrorOccurred.addListener(async (d) => {
  if (d.type === "main_frame" || d.error !== "net::ERR_BLOCKED_BY_CLIENT") return;
  await ready;
  if (!state.loggedIn) return;
  const tab = tabs.get(d.tabId);
  if (tab) tab.pending++;
  const verdict = await check(d.url);
  if (!tab) return;
  tab.pending--;
  const host = new URL(d.url).hostname;
  if (verdict === "ALLOWED") {
    tab.allowed.add(host);
    tab.fresh.add(host);
  } else {
    tab.denied.add(host);
  }
  settle(d.tabId, tab);
}, { urls: ["<all_urls>"] });

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  (async () => {
    await ready;
    if (msg.type === "check") return state.loggedIn ? check(msg.url) : "NOT_LOGGED_IN";
    if (msg.type === "set") return setState(msg.state);
    if (msg.type === "status") {
      const tab = tabs.get(msg.tabId);
      return { state, tab: tab && { ...tab, timer: 0, allowed: [...tab.allowed], denied: [...tab.denied], fresh: [] } };
    }
  })().then(reply);
  return true;
});
