import type { Port } from "../src/application.ts";

/** Stands in for the application. Tests decide when and what it answers. */
export class FakePort implements Port {
  readonly requests: { id: number; policy: object; domain: string }[] = [];
  disconnected = false;
  broken = false;
  #onMessage: ((message: unknown) => void)[] = [];
  #onDisconnect: (() => void)[] = [];

  onMessage = { addListener: (listener: (message: unknown) => void) => void this.#onMessage.push(listener) };
  onDisconnect = { addListener: (listener: () => void) => void this.#onDisconnect.push(listener) };

  postMessage(message: object): void {
    if (this.broken) throw new Error("Attempting to use a disconnected port object");
    this.requests.push(message as FakePort["requests"][number]);
  }

  disconnect(): void {
    this.disconnected = true; // like Chrome, does not tell the side that disconnects
  }

  send(message: object): void {
    for (const listener of this.#onMessage) listener(message);
  }

  /** The application ends by itself. */
  crash(): void {
    for (const listener of this.#onDisconnect) listener();
  }
}
