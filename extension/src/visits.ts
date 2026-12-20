// What happened to the page in each tab: which domains were blocked, and whether to reload
// because some domains were approved after the page had already asked for them.
// A visit begins when the user navigates. Automatic reloads and redirects continue it.

const QUIET_MS = 400; // reload after this long without new answers
const MAX_LOAD_WAIT_MS = 10_000; // do not wait longer than this for a page to finish loading
const LATE_MS = 3_000; // do not reload by ourselves this long after the page has finished
const MAX_RELOADS = 3;

export interface BlockedDomain {
  domain: string;
  reason?: string; // only if it is not blocked by the policy
}

export interface Visit {
  reloads: number;
  blocked: BlockedDomain[]; // on the current page
  needsReload: boolean; // the user should reload, because we do not
}

/** One loading of a page. */
export interface Page {
  readonly tab: Tab;
  committedAt: number;
  completedAt: number | undefined;
  formResult: boolean; // a reload would ask to send the form again
  pending: number;
  approved: boolean; // a domain was approved too late for this page
  timer: ReturnType<typeof setTimeout> | undefined;
}

interface Tab {
  readonly id: number;
  visit: Visit;
  page: Page | undefined;
  continues: boolean; // the next page belongs to the same visit
}

export type Outcome = { kind: "approved" } | { kind: "nothing" } | ({ kind: "blocked" } & BlockedDomain);

export interface VisitEvents {
  reload(tabId: number): void;
  /** The visit is null when the tab was closed. */
  changed(tabId: number, visit: Visit | null): void;
}

export class Visits {
  readonly #events: VisitEvents;
  readonly #tabs = new Map<number, Tab>();

  constructor(events: VisitEvents) {
    this.#events = events;
  }

  /** Puts back what was stored before a restart of the background. */
  restore(tabId: number, visit: Visit): void {
    this.#tabs.set(tabId, { id: tabId, visit, page: undefined, continues: false });
  }

  get(tabId: number): Visit | undefined {
    return this.#tabs.get(tabId)?.visit;
  }

  /** The next page in this tab will be our own doing. */
  continueVisit(tabId: number): void {
    const tab = this.#tabs.get(tabId);
    if (tab) tab.continues = true;
  }

  /** A new page has replaced the previous one. */
  committed(tabId: number, options: { redirect: boolean; formResult: boolean }): void {
    let tab = this.#tabs.get(tabId);
    clearTimeout(tab?.page?.timer);
    if (tab && (tab.continues || options.redirect)) {
      tab.visit.needsReload = false;
      tab.visit.blocked = []; // the new page asks for its own content
      tab.continues = false;
    } else {
      tab = { id: tabId, visit: { reloads: 0, blocked: [], needsReload: false }, page: undefined, continues: false };
      this.#tabs.set(tabId, tab);
    }
    tab.page = newPage(tab, undefined, options.formResult);
    this.#changed(tab);
  }

  completed(tabId: number): void {
    const page = this.#tabs.get(tabId)?.page;
    if (!page) return;
    page.completedAt = Date.now();
    if (page.approved) this.#settle(page);
  }

  closed(tabId: number): void {
    clearTimeout(this.#tabs.get(tabId)?.page?.timer);
    this.#tabs.delete(tabId);
    this.#events.changed(tabId, null);
  }

  /** A request was blocked and its domain is being checked. Pass the result to checked(). */
  checking(tabId: number): Page {
    let tab = this.#tabs.get(tabId);
    if (!tab) {
      tab = { id: tabId, visit: { reloads: 0, blocked: [], needsReload: false }, page: undefined, continues: false };
      this.#tabs.set(tabId, tab);
    }
    // Without a page, it was there before us, so it finished loading long ago
    tab.page ??= newPage(tab, 0, false);
    tab.page.pending++;
    return tab.page;
  }

  checked(page: Page, outcome: Outcome): void {
    page.pending--;
    if (page.tab.page !== page || this.#tabs.get(page.tab.id) !== page.tab) return; // no longer shown
    if (outcome.kind === "approved") {
      page.approved = true;
    } else if (outcome.kind === "blocked") {
      const { blocked } = page.tab.visit;
      const { domain, reason } = outcome;
      if (!blocked.some((entry) => entry.domain === domain)) {
        blocked.push(reason === undefined ? { domain } : { domain, reason });
        this.#changed(page.tab);
      }
    }
    if (page.approved) this.#settle(page);
  }

  #settle(page: Page): void {
    clearTimeout(page.timer);
    page.timer = setTimeout(() => this.#decide(page), QUIET_MS);
  }

  #decide(page: Page): void {
    if (page.pending > 0) return; // checked() comes back here
    const now = Date.now();
    if (page.completedAt === undefined) {
      const wait = page.committedAt + MAX_LOAD_WAIT_MS - now;
      if (wait > 0) {
        page.timer = setTimeout(() => this.#decide(page), wait);
        return;
      }
    }
    page.approved = false;
    const { tab } = page;
    const late = page.completedAt !== undefined && now - page.completedAt > LATE_MS;
    if (late || page.formResult || tab.visit.reloads >= MAX_RELOADS) {
      tab.visit.needsReload = true;
      this.#changed(tab);
    } else {
      tab.visit.reloads++;
      tab.continues = true;
      this.#changed(tab);
      this.#events.reload(tab.id);
    }
  }

  #changed(tab: Tab): void {
    this.#events.changed(tab.id, tab.visit);
  }
}

function newPage(tab: Tab, completedAt: number | undefined, formResult: boolean): Page {
  return { tab, committedAt: Date.now(), completedAt, formResult, pending: 0, approved: false, timer: undefined };
}
