// The page that Chrome shows in place of an address that is not approved yet. The address is
// after the '?'. Goes on to it if it is allowed, otherwise shows why not.

import type { Answer, Changed, Failure, Request } from "./messages.ts";

const TITLES: Record<Extract<Answer, { cause: string }>["cause"], string> = {
  NOT_LOGGED_IN: "Please log in",
  POLICY_ERROR: "Policy error",
  APPLICATION_NOT_RUNNING: "Filtering application not running",
  CHECK_FAILED: "Could not check this address",
};

const HINTS: Partial<Record<keyof typeof TITLES, string>> = {
  NOT_LOGGED_IN: "Use the URL Filter button in the browser's toolbar.",
};

/** The look is a colour, defined in checking.css. */
function show(look: "login" | "blocked" | "problem", title: string, detail = ""): void {
  document.body.dataset["look"] = look;
  document.title = title;
  document.getElementById("title")!.textContent = title;
  document.getElementById("detail")!.textContent = detail;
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
      show("problem", TITLES.CHECK_FAILED, answer.failure);
    } else if ("cause" in answer) {
      const look = answer.cause === "NOT_LOGGED_IN" ? "login" : "problem";
      show(look, TITLES[answer.cause], "message" in answer ? answer.message : HINTS[answer.cause]);
    } else if (answer.verdict === "BLOCKED") {
      show("blocked", "Blocked by policy");
    } else {
      location.replace(url);
      return; // and ignore changes from now on
    }
  } while (again);
  checking = false;
}

if (target) {
  document.getElementById("host")!.textContent = target.hostname;
  // After a login or a new policy, the answer may be different
  chrome.runtime.onMessage.addListener((message: Changed) => {
    if (message.type === "changed" && message.what === "session") void check(target);
  });
  void check(target);
} else {
  show("problem", "Not a web address");
}
