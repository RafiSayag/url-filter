// The extension's background: connects the parts to Chrome.
// Chrome stops it when idle and starts it again on the next event, so everything that
// must survive is in chrome.storage.session, which is kept in memory until Chrome closes.

import { Application } from "./application.ts";
import { Filter } from "./filter.ts";
import type { Answer, Changed, Reply, Request } from "./messages.ts";
import { fetchPolicy, login } from "./server.ts";
import { type Session, SessionManager } from "./session.ts";

const EXPIRY_ALARM = "expiry";
const APPLICATION = "com.url_filter.app";

const session = new SessionManager({
  load: async () => (await chrome.storage.session.get<{ session?: Session }>("session")).session,
  save: async (value) => {
    await chrome.storage.session.set({ session: value });
    void filter.sessionChanged();
    notifyPages();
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
  { stateChanged: notifyPages, reconnected: () => void filter.probe() },
);

const filter = new Filter(session, application);

function notifyPages(): void {
  // Fails if no page is open, which is fine
  chrome.runtime.sendMessage({ type: "changed" } satisfies Changed).catch(() => {});
}

async function handle(request: Request): Promise<Reply | Answer> {
  const reply = (result: Omit<Reply, "application">): Reply => ({ ...result, application: application.state });
  switch (request.type) {
    case "status":
      return reply({ status: await session.status() });
    case "login":
      return reply({ status: await session.login(request.username, request.password) });
    case "logout":
      return reply({ status: await session.logout() });
    case "refresh":
      return reply(await session.refresh());
    case "check":
      return filter.checkUrl(request.url);
  }
}

chrome.runtime.onMessage.addListener((request: Request, _sender, reply: (value: Reply | Answer) => void) => {
  void handle(request).then(reply);
  return true; // the reply comes later
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === EXPIRY_ALARM) void session.status(); // ends the session if it has expired
});

void filter.sessionChanged(); // Chrome may have restarted us during a login
