// The window behind the extension's button. Shows the status and sends requests.

import type { Changed, Failure, LogoutReason, RefreshResult, Reply, Request } from "./messages.ts";
import type { Visit } from "./visits.ts";

const REASONS: Record<LogoutReason, string> = {
  INVALID_CREDENTIALS: "Login failed: wrong username or password.",
  SERVER_UNREACHABLE: "Can't reach the login server. Is it running?",
  SERVER_ERROR: "The login server gave an unexpected answer.",
  EXPIRED: "Your login has expired. Please log in again.",
  REJECTED: "The server ended your login. Please log in again.",
};

const REFRESH_RESULTS: Record<RefreshResult, string> = {
  UPDATED: "Policy updated.",
  UNCHANGED: "Policy is up to date.",
  FAILED: "Couldn't refresh. The current policy stays in use.",
};

function element<T extends HTMLElement>(id: string): T {
  const found = document.getElementById(id);
  if (!found) throw new Error(`no element '${id}'`);
  return found as T;
}

element("version").textContent = `Version ${chrome.runtime.getManifest().version}`;

const form = element<HTMLFormElement>("login");
const username = element<HTMLInputElement>("username");
const password = element<HTMLInputElement>("password");
const refreshButton = element<HTMLButtonElement>("refresh");

/** A problem that blocks all traffic although the user is logged in. */
function problemOf({ status, application }: Reply): string {
  if (status.state === "POLICY_ERROR") return `Policy error, everything is blocked: ${status.message}`;
  if (status.state === "ACTIVE" && application === "NOT_RUNNING") {
    return "Filtering application not running. New sites are blocked.";
  }
  return "";
}

function showVisit(visit: Visit | undefined): void {
  element("reload-section").hidden = !visit?.needsReload;
  element("blocked-section").hidden = !visit?.blocked.length;
  const items = (visit?.blocked ?? []).map(({ domain, reason }) => {
    const item = document.createElement("li");
    item.textContent = reason === undefined ? domain : `${domain} (${reason})`;
    return item;
  });
  element("blocked").replaceChildren(...items);
}

function show(reply: Reply): void {
  const { status } = reply;
  form.hidden = status.state !== "LOGGED_OUT";
  element("progress").hidden = status.state !== "LOGGING_IN";
  element("account").hidden = !("username" in status);
  if ("username" in status) element("user").textContent = status.username;
  element("problem").textContent = problemOf(reply);
}

/** An error is shown in red. */
function say(text: string, isError = false): void {
  element("message").textContent = text;
  element("message").classList.toggle("error", isError);
}

/** Undefined if something unexpected went wrong. The user is then told. */
async function send(request: Request): Promise<Reply | undefined> {
  const reply: Reply | Failure = await chrome.runtime.sendMessage(request);
  if ("failure" in reply) {
    if (request.type !== "status") await send({ type: "status" }); // show what is true now
    say(`Something went wrong: ${reply.failure}`, true);
    return undefined;
  }
  show(reply);
  return reply;
}

/** Shows the result of something that the user did. */
function showResult(reply: Reply | undefined): void {
  if (!reply) return;
  const { status, refresh } = reply;
  if (status.state === "LOGGED_OUT" && status.reason) say(REASONS[status.reason], status.reason !== "EXPIRED");
  else if (refresh) say(REFRESH_RESULTS[refresh], refresh === "FAILED");
  else say("");
}

form.addEventListener("submit", async (event) => {
  event.preventDefault(); // the form checks that both fields are filled in
  const request: Request = { type: "login", username: username.value, password: password.value };
  password.value = "";
  say("");
  showResult(await send(request));
});

element("logout").addEventListener("click", async () => showResult(await send({ type: "logout" })));

refreshButton.addEventListener("click", async () => {
  refreshButton.disabled = true;
  showResult(await send({ type: "refresh" }));
  refreshButton.disabled = false;
});

chrome.runtime.onMessage.addListener((message: Changed) => {
  if (message.type === "changed") void update();
});

const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });

element("reload").addEventListener("click", async () => {
  if (tab?.id !== undefined) await chrome.tabs.reload(tab.id);
});

/** Shows the current status. A login can also end without the user, such as when it expires. */
async function update(): Promise<void> {
  const reply = await send({ type: "status", ...(tab?.id !== undefined && { tabId: tab.id }) });
  if (!reply) return;
  showVisit(reply.visit);
  if (reply.status.state === "LOGGED_OUT") showResult(reply);
}

void update();
