// The page that Chrome shows in place of an address that is not approved yet. The address is
// after the '?'. Goes on to it if it is allowed, otherwise shows why not.

import type { Answer, Changed, Failure, Request } from "./messages.ts";

type Cause = Extract<Answer, { cause: string }>["cause"];

/** The tab's title names the reason, so that several blocked tabs can be told apart. */
const CAUSES: Record<Cause, { title: string; reason: string }> = {
  NOT_LOGGED_IN: {
    title: "Blocked: log in first",
    reason: "Log in to URL Filter first. Use its button in the browser's toolbar, and this page then opens by itself.",
  },
  POLICY_ERROR: { title: "Blocked: policy error", reason: "Your policy has an error" },
  APPLICATION_NOT_RUNNING: { title: "Blocked: application not running", reason: "The filtering application is not running." },
  CHECK_FAILED: { title: "Blocked: check failed", reason: "Could not check this address" },
};

/** The look is a colour, defined in checking.css. */
type Look = "login" | "blocked" | "problem";

function element(id: string): HTMLElement {
  return document.getElementById(id)!;
}

/** The heading is "<lead><host><trail>", such as "www.example.com is blocked". */
function show(look: Look, title: string, lead: string, trail: string, reason = ""): void {
  document.body.dataset["look"] = look;
  document.title = title;
  element("lead").textContent = lead;
  element("trail").textContent = trail;
  element("detail").textContent = reason;
}

function showCause(cause: Cause, message?: string): void {
  const { title, reason } = CAUSES[cause];
  show(cause === "NOT_LOGGED_IN" ? "login" : "problem", title, "", " is blocked", message ? `${reason}: ${message}` : reason);
}

/** Only web addresses: any page can open this one with any text after the '?'. */
function targetOf(text: string): URL | undefined {
  if (!URL.canParse(text)) return undefined;
  const url = new URL(text);
  if (url.protocol !== "http:" && url.protocol !== "https:") return undefined;
  url.username = url.password = ""; // "http://approved.com@other.com/" is misleading
  return url;
}

const target = targetOf(location.search.slice(1) + location.hash);
let checking = false;
let again = false;

async function check(url: URL): Promise<void> {
  if (checking) {
    again = true;
    return;
  }
  checking = true;
  do {
    again = false;
    const answer: Answer | Failure = await chrome.runtime.sendMessage({ type: "check", url: url.href } satisfies Request);
    if ("failure" in answer) {
      showCause("CHECK_FAILED", answer.failure);
    } else if ("cause" in answer) {
      showCause(answer.cause, "message" in answer ? answer.message : undefined);
    } else if (answer.verdict === "BLOCKED") {
      show("blocked", "Blocked by policy", "", " is blocked by your policy");
    } else {
      location.replace(url);
      return; // and ignore changes from now on
    }
  } while (again);
  checking = false;
}

if (target) {
  element("host").textContent = target.hostname;
  // After a login or a new policy, the answer may be different
  chrome.runtime.onMessage.addListener((message: Changed) => {
    if (message.type === "changed" && message.what === "session") void check(target);
  });
  void check(target);
} else {
  show("problem", "Not a web address", "This is not a web address", "");
}
