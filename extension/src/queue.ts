/** Runs steps one at a time, in the order in which they were added. */
export class Queue {
  #last: Promise<unknown> = Promise.resolve();

  add<T>(step: () => Promise<T>): Promise<T> {
    const result = this.#last.then(step);
    this.#last = result.catch(() => {}); // the caller gets the error; the next step still runs
    return result;
  }
}
