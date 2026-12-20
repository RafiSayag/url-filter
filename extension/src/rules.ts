// Chrome's filtering rules. The table in docs/design.md, section 6, explains the priorities.
// The rules that block everything are in static/block_rules.json, so that they apply even
// before this code runs.

import { Queue } from "./queue.ts";

type Rule = chrome.declarativeNetRequest.Rule;

/** Web pages and web sockets are approved separately. */
export type Family = "http" | "ws";

const ALL_TYPES = [
  "main_frame", "sub_frame", "stylesheet", "script", "image", "font", "object", "xmlhttprequest",
  "ping", "csp_report", "media", "websocket", "webtransport", "webbundle", "other",
] as `${chrome.declarativeNetRequest.ResourceType}`[];

/** The rules that depend on the extension's ID. */
export function fixedRules(extensionId: string, checkingPage: string, server: string): Rule[] {
  const redirect = (id: number, priority: number, regexFilter: string): Rule => ({
    id,
    priority,
    // \0 is the whole address. Chrome adds the part after '#' by itself.
    action: { type: "redirect", redirect: { regexSubstitution: `${checkingPage}?\\0` } },
    condition: { regexFilter, resourceTypes: ["main_frame"] },
  });
  return [
    redirect(1, 2, "^https?://.*"),
    // "http://approved.com@other.com/" would match the rule of approved.com. The checking
    // page removes the part before '@'.
    redirect(2, 4, "^https?://[^/?#]*@.*"),
    {
      id: 3,
      priority: 3,
      action: { type: "allow" },
      condition: { urlFilter: `|${server}/`, initiatorDomains: [extensionId], resourceTypes: ["xmlhttprequest"] },
    },
  ];
}

/** Allows one exact host. "requestDomains" would also allow its subdomains. */
function approvalRules(family: Family, host: string, firstId: number): Rule[] {
  return [family, `${family}s`].map((scheme, i) => ({
    id: firstId + i,
    priority: 3,
    action: { type: "allow" },
    condition: { urlFilter: `|${scheme}://${host}^`, resourceTypes: ALL_TYPES },
  }));
}

/** Chrome accepts 5000 session rules, and every approval needs two. */
const MAX_APPROVALS = 2500;

/** The part of Chrome's interface that approvals need. */
export interface SessionRules {
  get(): Promise<Rule[]>;
  update(change: { addRules?: Rule[]; removeRuleIds?: number[] }): Promise<void>;
}

interface Approval {
  time: number;
  ruleIds: number[];
}

/** The approved domains. The rules themselves are the stored data; the map is a copy. */
export class Approvals {
  readonly #rules: SessionRules;
  readonly #max: number;
  readonly #approved = new Map<string, Approval>(); // the oldest first
  #nextId = 1;
  #generation = 0;
  readonly #queue = new Queue(); // one change at a time

  constructor(rules: SessionRules, max = MAX_APPROVALS) {
    this.#rules = rules;
    this.#max = max;
  }

  /** Reads the approvals that survived a restart of the background. */
  async load(): Promise<void> {
    for (const rule of (await this.#rules.get()).sort((a, b) => a.id - b.id)) {
      this.#nextId = Math.max(this.#nextId, rule.id + 1);
      const match = /^\|(http|ws)s?:\/\/(.*)\^$/.exec(rule.condition.urlFilter ?? "");
      if (!match) continue;
      const key = `${match[1]}|${match[2]}`;
      const approval = this.#approved.get(key) ?? { time: 0, ruleIds: [] };
      approval.ruleIds.push(rule.id);
      this.#approved.set(key, approval);
    }
  }

  /** Changes with every clear(). */
  get generation(): number {
    return this.#generation;
  }

  /** When the host was approved. Undefined if it is not. */
  approvedAt(family: Family, host: string): number | undefined {
    return this.#approved.get(`${family}|${host}`)?.time;
  }

  /**
   * False, without approving, if there was a clear() since the given generation. When there are
   * too many, the oldest one ends. That is harmless: its domain is checked again when needed.
   */
  approve(family: Family, host: string, generation: number): Promise<boolean> {
    return this.#queue.add(async () => {
      if (generation !== this.#generation) return false;
      const key = `${family}|${host}`;
      if (!this.#approved.has(key)) {
        const [oldest] = this.#approved.size >= this.#max ? this.#approved : [];
        const rules = approvalRules(family, host, this.#nextId);
        this.#nextId += rules.length;
        await this.#rules.update({ addRules: rules, removeRuleIds: oldest?.[1].ruleIds ?? [] });
        // After a clear() in the meantime, the rules are removed by the next step in the queue
        if (generation !== this.#generation) return false;
        if (oldest) this.#approved.delete(oldest[0]);
        this.#approved.set(key, { time: Date.now(), ruleIds: rules.map((rule) => rule.id) });
      }
      return true;
    });
  }

  clear(): Promise<void> {
    this.#generation++;
    this.#approved.clear();
    return this.#queue.add(async () => {
      const removeRuleIds = (await this.#rules.get()).map((rule) => rule.id);
      if (removeRuleIds.length > 0) await this.#rules.update({ removeRuleIds });
    });
  }
}
