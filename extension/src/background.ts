// The extension's background: connects the session to Chrome.
// Chrome stops it when idle and starts it again on the next event, so everything that
// must survive is in chrome.storage.session, which is kept in memory until Chrome closes.

import type { Reply, Request } from "./messages.ts";
import { fetchPolicy, login } from "./server.ts";
import { type Session, SessionManager } from "./session.ts";

const EXPIRY_ALARM = "expiry";

const session = new SessionManager({
  load: async () => (await chrome.storage.session.get<{ session?: Session }>("session")).session,
  save: (value) => chrome.storage.session.set({ session: value }),
  scheduleExpiry: async (time) => {
    if (time === null) await chrome.alarms.clear(EXPIRY_ALARM);
    else await chrome.alarms.create(EXPIRY_ALARM, { when: time });
  },
  login: (username, password) => login(username, password),
  fetchPolicy: (token, etag) => fetchPolicy(token, etag),
  now: () => Date.now(),
});

async function handle(request: Request): Promise<Reply> {
  switch (request.type) {
    case "status":
      return { status: await session.status() };
    case "login":
      return { status: await session.login(request.username, request.password) };
    case "logout":
      return { status: await session.logout() };
    case "refresh":
      return session.refresh();
  }
}

chrome.runtime.onMessage.addListener((request: Request, _sender, reply: (value: Reply) => void) => {
  void handle(request).then(reply);
  return true; // the reply comes later
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === EXPIRY_ALARM) void session.status(); // ends the session if it has expired
});
