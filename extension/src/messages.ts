// What the extension's pages and its background say to each other.

import type { ApplicationState } from "./application.ts";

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
  | { type: "status" }
  | { type: "login"; username: string; password: string }
  | { type: "logout" }
  | { type: "refresh" }
  | { type: "check"; url: string };

/** The reply to all requests except "check". */
export interface Reply {
  status: Status;
  application: ApplicationState;
  refresh?: RefreshResult;
}

/** The reply to "check": a verdict, or why there is none. Only ALLOWED lets traffic through. */
export type Answer =
  | { verdict: "ALLOWED" | "BLOCKED" }
  | { cause: "NOT_LOGGED_IN" | "APPLICATION_NOT_RUNNING" }
  | { cause: "POLICY_ERROR" | "CHECK_FAILED"; message: string };

/** Sent by the background to open pages when the status may have changed. */
export interface Changed {
  type: "changed";
}
