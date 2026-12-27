import { useSyncExternalStore } from "react";

/** The address behind the #: school.html#/quizzes/42 */
const now = () => window.location.hash.replace(/^#/, "") || "/";
export const go = (path: string) => void (window.location.hash = path);
export const link = (path: string) => `#${path}`;
export const useAddress = () => useSyncExternalStore((l) => (window.addEventListener("hashchange", l), () => window.removeEventListener("hashchange", l)), now);

/** "/quizzes/:id" and "/quizzes/42" give { id: "42" }. null: another page. */
export function match(pattern: string, address: string): Record<string, string> | null {
  const a = pattern.split("/"), b = address.split("?")[0].split("/");
  if (a.length !== b.length) return null;
  const params: Record<string, string> = {};
  for (let i = 0; i < a.length; i++) {
    if (a[i].startsWith(":")) params[a[i].slice(1)] = decodeURIComponent(b[i]);
    else if (a[i] !== b[i]) return null;
  }
  return params;
}

/** A page of the app in a new tab. With its opener the tab gets a copy of this tab's sessionStorage, where the stand-in of the practice is kept: without it the big screen asked to sign in. */
export const newTab = { target: "_blank", rel: "opener" } as const;
