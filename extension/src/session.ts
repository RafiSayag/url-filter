// The login: who is logged in, with which policy, and until when.
// Does not use Chrome directly, so that it can be tested on its own.

import type { LogoutReason, RefreshResult, Reply, Status } from "./messages.ts";
import type { LoginResult, PolicyResult } from "./server.ts";

export type Session =
  | { state: "LOGGED_OUT"; reason?: LogoutReason }
  | {
      state: "ACTIVE";
      username: string;
      token: string;
      expiresAt: number; // milliseconds, like Date.now()
      policy: object; // passed on to the application, never looked into
      etag: string;
    };

/** Everything the session needs from outside. */
export interface Environment {
  load(): Promise<Session | undefined>;
  save(session: Session): Promise<void>;
  /** Asks for a call to status() at this time. Null cancels it. */
  scheduleExpiry(time: number | null): Promise<void>;
  login(username: string, password: string): Promise<LoginResult>;
  fetchPolicy(token: string, etag?: string): Promise<PolicyResult>;
  now(): number;
}

export class SessionManager {
  readonly #env: Environment;
  #loggingIn = false;
  // Changes with every login and logout. A reply that arrives after that belongs to
  // an earlier login, and is discarded.
  #epoch = 0;

  constructor(env: Environment) {
    this.#env = env;
  }

  async status(): Promise<Status> {
    const session = await this.#current();
    if (this.#loggingIn) return { state: "LOGGING_IN" };
    return session.state === "ACTIVE" ? { state: "ACTIVE", username: session.username } : session;
  }

  async login(username: string, password: string): Promise<Status> {
    const epoch = ++this.#epoch;
    this.#loggingIn = true;
    try {
      await this.#store({ state: "LOGGED_OUT" });

      const startedAt = this.#env.now();
      const login = await this.#env.login(username, password);
      if (epoch !== this.#epoch) return await this.status();
      if (!login.ok) return await this.#end(login.error);

      const result = await this.#env.fetchPolicy(login.token);
      if (epoch !== this.#epoch) return await this.status();
      if (result.kind !== "policy") {
        const unreachable = result.kind === "error" && result.error === "SERVER_UNREACHABLE";
        return await this.#end(unreachable ? "SERVER_UNREACHABLE" : "SERVER_ERROR");
      }

      this.#loggingIn = false;
      await this.#store({
        state: "ACTIVE",
        username,
        token: login.token,
        expiresAt: startedAt + login.expiresInSeconds * 1000,
        policy: result.policy,
        etag: result.etag,
      });
      return await this.status();
    } finally {
      if (epoch === this.#epoch) this.#loggingIn = false;
    }
  }

  async logout(): Promise<Status> {
    return this.#end();
  }

  async refresh(): Promise<Reply> {
    const session = await this.#current();
    if (session.state !== "ACTIVE") return { status: await this.status() };

    const epoch = this.#epoch;
    const result = await this.#env.fetchPolicy(session.token, session.etag);
    if (epoch !== this.#epoch) return { status: await this.status() };

    let refresh: RefreshResult;
    if (result.kind === "policy") {
      await this.#store({ ...session, policy: result.policy, etag: result.etag });
      refresh = "UPDATED";
    } else if (result.kind === "unchanged") {
      refresh = "UNCHANGED";
    } else if (result.error === "INVALID_TOKEN") {
      return { status: await this.#end("REJECTED") };
    } else {
      refresh = "FAILED"; // keep the current policy
    }
    return { status: await this.status(), refresh };
  }

  /** The stored session, after ending it if it has expired. */
  async #current(): Promise<Session> {
    const epoch = this.#epoch;
    const session = (await this.#env.load()) ?? { state: "LOGGED_OUT" };
    if (session.state === "ACTIVE" && this.#env.now() >= session.expiresAt && epoch === this.#epoch) {
      await this.#end("EXPIRED");
      return { state: "LOGGED_OUT", reason: "EXPIRED" };
    }
    return session;
  }

  async #end(reason?: LogoutReason): Promise<Status> {
    this.#epoch++;
    this.#loggingIn = false;
    const session: Session = reason ? { state: "LOGGED_OUT", reason } : { state: "LOGGED_OUT" };
    await this.#store(session);
    return session;
  }

  async #store(session: Session): Promise<void> {
    await this.#env.save(session);
    await this.#env.scheduleExpiry(session.state === "ACTIVE" ? session.expiresAt : null);
  }
}
