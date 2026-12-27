/**
 * Signing out, also without a line (module 9). The wish is kept on the device first; then the service is asked to end the session. While it has not answered, every
 * page of this browser shows the sign-in page and calls nothing: nobody can act as the person who left, also after a reload, a new tab or a closed browser. When the
 * line is back, the sign-out is the first call of all.
 *
 * Without React, so that node --test can try it.
 */
export interface Drawer {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}
export const WISH = "uav-school-sign-out";
/** What a tab remembers of the person who is signed in (sessionStorage) begins with this, and goes when he signs out. */
export const MINE = "uav-mine-";

export class Leaving {
  private here = false; // for a browser that keeps nothing: then it holds in this page
  private drawer: () => Drawer;
  private ask: () => Promise<number>;
  constructor(drawer: () => Drawer, ask: () => Promise<number>) {
    this.drawer = drawer;
    this.ask = ask;
  }

  get wished(): boolean {
    try {
      return this.here || this.drawer().getItem(WISH) !== null;
    } catch {
      return this.here;
    }
  }
  wish() {
    this.here = true;
    try {
      this.drawer().setItem(WISH, new Date().toISOString());
    } catch {
      // see `here`
    }
  }
  private done() {
    this.here = false;
    try {
      this.drawer().removeItem(WISH);
    } catch {
      // nothing was kept
    }
  }
  /** Asks the service once. true: the session has ended there, or another page of this browser has already seen to it. */
  async tell(): Promise<boolean> {
    if (!this.wished) return true;
    const status = await this.ask().catch(() => 0);
    if ((status >= 200 && status < 300) || status === 404) this.done(); // 404: a school without the sign-in of module 3 has no session to end
    return !this.wished;
  }
}

/** When to ask again: after one second, then two, four, at most every ten. */
export const nextAsk = (tries: number) => Math.min(10_000, 1000 * 2 ** tries);
