import type { SessionRules } from "../src/rules.ts";

type Rule = chrome.declarativeNetRequest.Rule;

/** Stands in for Chrome's session rules. Like Chrome, answers a little later. */
export class FakeRules implements SessionRules {
  rules: Rule[] = [];
  fail = false;

  async get(): Promise<Rule[]> {
    await Promise.resolve();
    return [...this.rules];
  }

  async update({ addRules = [], removeRuleIds = [] }: { addRules?: Rule[]; removeRuleIds?: number[] }): Promise<void> {
    await Promise.resolve();
    if (this.fail) throw new Error("too many rules");
    this.rules = this.rules.filter((rule) => !removeRuleIds.includes(rule.id));
    for (const rule of addRules) {
      if (this.rules.some(({ id }) => id === rule.id)) throw new Error(`rule ${rule.id} exists`);
      this.rules.push(rule);
    }
  }

  get filters(): (string | undefined)[] {
    return this.rules.map((rule) => rule.condition.urlFilter);
  }
}
