// The connection to the filtering application, which Chrome starts for us.
// The interface is in docs/design.md, section 4.

const ANSWER_TIMEOUT_MS = 5_000;
const RECONNECT_DELAYS_MS = [1_000, 2_000, 5_000, 10_000]; // the last one repeats

export type ApplicationState = "STARTING" | "RUNNING" | "NOT_RUNNING";

export type CheckResult =
  | { kind: "verdict"; verdict: "ALLOWED" | "BLOCKED" }
  | { kind: "error"; code: string; message: string }
  | { kind: "unavailable" };

/** The part of chrome.runtime.Port that we use. */
export interface Port {
  postMessage(message: object): void;
  disconnect(): void;
  onMessage: { addListener(listener: (message: unknown) => void): void };
  onDisconnect: { addListener(listener: () => void): void };
}

export interface ApplicationEvents {
  stateChanged(): void;
  /** Connected again after the connection was lost. */
  reconnected(): void;
}

export class Application {
  readonly #open: () => Port;
  readonly #events: ApplicationEvents;
  #wanted = false;
  #state: ApplicationState = "NOT_RUNNING";
  #port: Port | undefined;
  #nextId = 1;
  readonly #waiting = new Map<number, (result: CheckResult) => void>();
  #watchdog: ReturnType<typeof setTimeout> | undefined;
  #reconnectTimer: ReturnType<typeof setTimeout> | undefined;
  #failures = 0;

  constructor(open: () => Port, events: ApplicationEvents) {
    this.#open = open;
    this.#events = events;
  }

  get state(): ApplicationState {
    return this.#state;
  }

  /** Opens the connection and keeps it open until disconnect(). */
  connect(): void {
    this.#wanted = true;
    if (!this.#port) this.#connectNow();
  }

  disconnect(): void {
    this.#wanted = false;
    this.#port?.disconnect();
    this.#closed();
  }

  async check(policy: object, domain: string): Promise<CheckResult> {
    if (!this.#wanted) return { kind: "unavailable" };
    const port = this.#port ?? this.#connectNow();
    const id = this.#nextId++;
    return new Promise((resolve) => {
      this.#waiting.set(id, resolve);
      if (this.#waiting.size === 1) this.#restartWatchdog();
      try {
        port.postMessage({ id, policy, domain });
      } catch {
        this.#closed(); // it has just disconnected, and we have not been told yet
      }
    });
  }

  #connectNow(): Port {
    clearTimeout(this.#reconnectTimer);
    // Chrome always returns a port. If the application cannot be started, it
    // disconnects a moment later; the first answer shows that it is running.
    const port = this.#open();
    this.#port = port;
    port.onMessage.addListener((message) => {
      if (port === this.#port) this.#received(message);
    });
    port.onDisconnect.addListener(() => {
      if (port === this.#port) this.#closed();
    });
    // After a failure, "not running" stays until there is proof of the opposite
    if (this.#failures === 0) this.#setState("STARTING");
    return port;
  }

  #received(message: unknown): void {
    const { id, verdict, error } = message as {
      id?: unknown;
      verdict?: unknown;
      error?: { code?: unknown; message?: unknown };
    };
    const resolve = typeof id === "number" ? this.#waiting.get(id) : undefined;
    if (!resolve) return; // not an answer to anything we wait for

    this.#waiting.delete(id as number);
    this.#failures = 0;
    this.#restartWatchdog();
    this.#setState("RUNNING");
    if (verdict === "ALLOWED" || verdict === "BLOCKED") resolve({ kind: "verdict", verdict });
    else resolve({ kind: "error", code: String(error?.code), message: String(error?.message) });
  }

  /** Requests are answered one at a time, so the limit is the time without any answer. */
  #restartWatchdog(): void {
    clearTimeout(this.#watchdog);
    if (this.#waiting.size === 0) return;
    this.#watchdog = setTimeout(() => {
      this.#port?.disconnect();
      this.#closed();
    }, ANSWER_TIMEOUT_MS);
  }

  #closed(): void {
    this.#port = undefined;
    clearTimeout(this.#watchdog);
    clearTimeout(this.#reconnectTimer);
    const waiting = [...this.#waiting.values()];
    this.#waiting.clear();
    this.#setState("NOT_RUNNING");
    if (this.#wanted) {
      const delay = RECONNECT_DELAYS_MS[Math.min(this.#failures++, RECONNECT_DELAYS_MS.length - 1)];
      this.#reconnectTimer = setTimeout(() => {
        this.#connectNow();
        this.#events.reconnected();
      }, delay);
    } else {
      this.#failures = 0;
    }
    for (const resolve of waiting) resolve({ kind: "unavailable" });
  }

  #setState(state: ApplicationState): void {
    if (state === this.#state) return;
    this.#state = state;
    this.#events.stateChanged();
  }
}
