// The window behind the extension's button. Shows the status and sends requests.

import type { LogoutReason, RefreshResult, Reply, Request, Status } from "./messages.ts";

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

const form = element<HTMLFormElement>("login");
const username = element<HTMLInputElement>("username");
const password = element<HTMLInputElement>("password");
const account = element("account");
const refreshButton = element<HTMLButtonElement>("refresh");
const message = element("message");

function show(status: Status, text = ""): void {
  form.hidden = status.state !== "LOGGED_OUT";
  account.hidden = status.state !== "ACTIVE";
  if (status.state === "ACTIVE") element("user").textContent = status.username;
  if (status.state === "LOGGING_IN") text = "Logging in...";
  if (status.state === "LOGGED_OUT" && status.reason) text = REASONS[status.reason];
  message.textContent = text;
}

async function send(request: Request): Promise<void> {
  const reply: Reply = await chrome.runtime.sendMessage(request);
  show(reply.status, reply.refresh && REFRESH_RESULTS[reply.refresh]);
}

form.addEventListener("submit", (event) => {
  event.preventDefault(); // the form checks that both fields are filled in
  show({ state: "LOGGING_IN" });
  void send({ type: "login", username: username.value, password: password.value });
  password.value = "";
});

element("logout").addEventListener("click", () => void send({ type: "logout" }));

refreshButton.addEventListener("click", async () => {
  refreshButton.disabled = true;
  await send({ type: "refresh" });
  refreshButton.disabled = false;
});

void send({ type: "status" });
