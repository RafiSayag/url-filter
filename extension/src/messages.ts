// What the extension's pages and its background say to each other.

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
  | { state: "ACTIVE"; username: string };

export type RefreshResult = "UPDATED" | "UNCHANGED" | "FAILED";

export type Request =
  | { type: "status" }
  | { type: "login"; username: string; password: string }
  | { type: "logout" }
  | { type: "refresh" };

export interface Reply {
  status: Status;
  refresh?: RefreshResult;
}
