// What the extension's pages and its background say to each other.

import type { ApplicationState } from "./application.ts";
import type { Visit } from "./visits.ts";

/** Why the user is logged out, if there is something to explain. */
export type LogoutReason =
  | "INVALID_CREDENTIALS"
  | "SERVER_UNREACHABLE"
  | "SERVER_ERROR" // the server's reply makes no sense
  | "EXPIRED"
  | "REJECTED"; // the server no longer accepts the token

export type Status =
  | { state: "LOGGED_OUT"; reason?: LogoutReason }
  | { state: "LOGGING_IN" }
  | { state: "ACTIVE"; username: string }
  | { state: "POLICY_ERROR"; username: string; message: string };

export type RefreshResult = "UPDATED" | "UNCHANGED" | "FAILED";

export type Request =
  | { type: "status"; tabId?: number }
  | { type: "login"; username: string; password: string }
  | { type: "logout" }
  | { type: "refresh" }
  | { type: "check"; url: string };

/** The reply to all requests except "check". */
export interface Reply {
  status: Status;
  application: ApplicationState;
  refresh?: RefreshResult;
  visit?: Visit; // of the tab that the request names
}

/** The reply to any request, if something unexpected went wrong. */
export interface Failure {
  failure: string;
}

/** The reply to "check": a verdict, or why there is none. Only ALLOWED lets traffic through. */
export type Answer =
  | { verdict: "ALLOWED" | "BLOCKED" }
  | { cause: "NOT_LOGGED_IN" | "APPLICATION_NOT_RUNNING" }
  | { cause: "POLICY_ERROR" | "CHECK_FAILED"; message: string };

/** Sent by the background to the extension's open pages when something may have changed. */
export interface Changed {
  type: "changed";
  what: "session" | "visit"; // login, policy or application; or what happened in a tab
}
