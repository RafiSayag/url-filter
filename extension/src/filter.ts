// Answers whether an address is allowed, by asking the application with the user's policy,
// and lets Chrome through to the domains that are.

import type { Application } from "./application.ts";
import type { Answer } from "./messages.ts";
import type { Approvals, Family } from "./rules.ts";
import type { SessionManager } from "./session.ts";

/** Asked only to find out whether the application runs and accepts the policy. */
const PROBE_DOMAIN = "probe.invalid";

export class Filter {
  readonly #session: SessionManager;
  readonly #application: Application;
  readonly #approvals: Approvals;
  readonly #verdicts = new Map<string, Promise<Answer>>();

  constructor(session: SessionManager, application: Application, approvals: Approvals) {
    this.#session = session;
    this.#application = application;
    this.#approvals = approvals;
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
    await this.#ask(PROBE_DOMAIN);
  }

  /** Forgets all verdicts and approvals. From here on, everything is blocked again. */
  async clear(): Promise<void> {
    this.#verdicts.clear();
    await this.#approvals.clear();
  }

  /** When it returns ALLOWED, Chrome already lets the domain through. */
  async check(url: string): Promise<Answer> {
    const target = parse(url);
    if (!target) return { cause: "CHECK_FAILED", message: "not a web address" };
    const { family, host } = target;
    for (;;) {
      if (this.#approvals.approvedAt(family, host) !== undefined) return { verdict: "ALLOWED" };
      const { generation } = this.#approvals;
      const answer = await this.#verdict(host);
      if (!("verdict" in answer) || answer.verdict !== "ALLOWED") return answer;
      if (await this.#approvals.approve(family, host, generation)) return answer;
      // The login or the policy has just changed: ask again
    }
  }

  /** Whether this address was approved only after the given time. */
  approvedAfter(url: string, time: number): boolean {
    const target = parse(url);
    const approvedAt = target && this.#approvals.approvedAt(target.family, target.host);
    return approvedAt !== undefined && approvedAt >= time;
  }

  isApproved(url: string): boolean {
    return this.approvedAfter(url, 0);
  }

  /** Asks once per host. Only verdicts are remembered, not errors. */
  #verdict(host: string): Promise<Answer> {
    const known = this.#verdicts.get(host);
    if (known) return known;
    const asked = this.#ask(host).then((answer) => {
      if (!("verdict" in answer) && this.#verdicts.get(host) === asked) this.#verdicts.delete(host);
      return answer;
    });
    this.#verdicts.set(host, asked);
    return asked;
  }

  async #ask(host: string): Promise<Answer> {
    for (;;) {
      const session = await this.#session.active();
      if (!session) return { cause: "NOT_LOGGED_IN" };
      if (session.policyError !== undefined) return { cause: "POLICY_ERROR", message: session.policyError };

      const result = await this.#application.check(session.policy, host);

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

function parse(url: string): { family: Family; host: string } | undefined {
  if (!URL.canParse(url)) return undefined;
  const { protocol, hostname } = new URL(url);
  const family = /^(http|ws)s?:$/.exec(protocol)?.[1] as Family | undefined;
  return family && { family, host: hostname };
}
