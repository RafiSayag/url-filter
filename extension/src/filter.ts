// Answers whether a domain is allowed, by asking the application with the user's policy.

import type { Application } from "./application.ts";
import type { Answer } from "./messages.ts";
import type { SessionManager } from "./session.ts";

/** Asked only to find out whether the application runs and accepts the policy. */
const PROBE_DOMAIN = "probe.invalid";

export class Filter {
  readonly #session: SessionManager;
  readonly #application: Application;

  constructor(session: SessionManager, application: Application) {
    this.#session = session;
    this.#application = application;
  }

  /** Call when the session may have changed, and when the background starts. */
  async sessionChanged(): Promise<void> {
    const session = await this.#session.active();
    if (!session) return this.#application.disconnect();
    this.#application.connect();
    await this.probe();
  }

  /** Detects a policy error without waiting for the user to open a page. */
  async probe(): Promise<void> {
    await this.check(PROBE_DOMAIN);
  }

  async checkUrl(url: string): Promise<Answer> {
    if (!URL.canParse(url)) return { cause: "CHECK_FAILED", message: "not a valid address" };
    return this.check(new URL(url).hostname);
  }

  async check(domain: string): Promise<Answer> {
    for (;;) {
      const session = await this.#session.active();
      if (!session) return { cause: "NOT_LOGGED_IN" };
      if (session.policyError !== undefined) return { cause: "POLICY_ERROR", message: session.policyError };

      const result = await this.#application.check(session.policy, domain);

      // An answer for an earlier login or policy does not count
      const now = await this.#session.active();
      if (now?.token !== session.token || now.etag !== session.etag) continue;

      if (result.kind === "verdict") return { verdict: result.verdict };
      if (result.kind === "unavailable") return { cause: "APPLICATION_NOT_RUNNING" };
      if (result.code !== "INVALID_POLICY") return { cause: "CHECK_FAILED", message: result.message };
      await this.#session.reportPolicyError(session.etag, result.message);
    }
  }
}
