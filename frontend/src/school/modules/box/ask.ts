import { useCallback, useEffect, useState } from "react";
import { call, Refused } from "../../kit/api";

/**
 * Asks again every few seconds while the page is open, so that it notices by itself what others do. One question at a time, none without a time limit, and none while
 * `on` is false (without a line, or in a practised cut: then the last answer stays, and `old` says that it is not fresh).
 */
export function useAsked<T>(path: string, every: number, on: boolean) {
  const [state, setState] = useState<{ data?: T; error?: Refused; at: number }>({ at: 0 });
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    if (!on) return;
    let here = true, timer = 0;
    const ask = async () => {
      try {
        const data = await call<T>("GET", path, undefined, { seconds: 8 });
        if (here) setState({ data, at: Date.now() });
      } catch (error) {
        if (here) setState((s) => ({ ...s, error: error as Refused }));
      }
      if (here) timer = window.setTimeout(() => void ask(), every);
    };
    void ask();
    return () => ((here = false), clearTimeout(timer));
  }, [path, every, on, turn]);
  return { ...state, old: !on || !!state.error, again: useCallback(() => setTurn((n) => n + 1), []) };
}
