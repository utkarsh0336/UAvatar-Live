import { createContext, useContext, useEffect, useMemo, useReducer, useState, useSyncExternalStore, type ReactNode } from "react";
import { me, no, reduce, start, why, type Act, type Mod, type PanelId, type State } from "../model";

/** Everybody of a team looks at the same link; what one person clicks stays in their own browser. */
const KEY = "uav-panels-1";
const load = (): State => { try { const s = JSON.parse(sessionStorage.getItem(KEY) ?? "null"); return s?.releases && s?.rows?.audit ? s : start(); } catch { return start(); } };
export type Preview = "normal" | "loading" | "empty" | "error" | "denied";
interface Kit { s: State; act: (a: Act) => void; panel: PanelId; page: string; args: string[]; mod: "all" | Mod; setMod: (m: "all" | Mod) => void; preview: Preview; setPreview: (p: Preview) => void; can: (right: string) => string | undefined; why: (a: Act) => string | undefined; who: ReturnType<typeof me>; path: string }
const Ctx = createContext<Kit>(null!);
export const useKit = () => useContext(Ctx);

/** The address: #panel-page--one--two. Only letters, digits and hyphens, so that a link into any page can be sent. */
export const read = () => { const [first = "", ...args] = decodeURIComponent(location.hash.slice(1)).split("--"), i = first.indexOf("-"); return { panel: (i < 0 ? first : first.slice(0, i)) as PanelId | "", page: i < 0 ? "" : first.slice(i + 1), args, path: [first, ...args].join("--") }; };
export const go = (to: string, replace = false) => { if (replace) { history.replaceState(null, "", `#${to}`); dispatchEvent(new HashChangeEvent("hashchange")); } else location.hash = to; };

export function Provider({ children }: { children: (place: ReturnType<typeof read>) => ReactNode }) {
  const [s, act] = useReducer(reduce, null, load), [place, setPlace] = useState(read), [mod, setMod] = useState<"all" | Mod>("all"), [preview, setPreview] = useState<Preview>("normal");
  useEffect(() => { const on = () => setPlace(read()); addEventListener("hashchange", on); return () => removeEventListener("hashchange", on); }, []);
  useEffect(() => { try { sessionStorage.setItem(KEY, JSON.stringify({ ...s, say: undefined })); } catch { /* private window: the demo simply begins again after a reload */ } }, [s]);
  const panel = (place.panel || "admin") as PanelId;
  const kit = useMemo<Kit>(() => ({ s, act, panel, page: place.page, args: place.args, path: place.path, mod, setMod, preview, setPreview, can: (right) => no(s, panel, right), why: (a) => why(s, a), who: me(s, panel) }), [s, place, mod, preview, panel]);
  return <Ctx.Provider value={kit}>{children(place)}</Ctx.Provider>;
}
/** Rows of the module that is chosen at the top. */
export const useRows = (col: string) => { const { s, mod } = useKit(); return useMemo(() => s.rows[col]!.filter((r) => mod === "all" || (r.mods ? r.mods.includes(mod) : !r.mod || r.mod === mod || r.mod === "all")), [s.rows, col, mod]); };
export const useReleases = () => { const { s, mod } = useKit(); return useMemo(() => s.releases.filter((r) => mod === "all" || r.mod === mod), [s.releases, mod]); };

/** Light or dark. The choice stays on this device; index.html sets it before the first picture. */
export const LOOK = "uav-panels-look";
const isDark = () => document.documentElement.dataset.look === "dark";
export function useLook(): [boolean, () => void] {
  const dark = useSyncExternalStore((on) => { addEventListener("look", on); return () => removeEventListener("look", on); }, isDark);
  return [dark, () => { const next = isDark() ? "light" : "dark"; document.documentElement.dataset.look = next; try { localStorage.setItem(LOOK, next); } catch { /* private window: it holds until the page is closed */ } dispatchEvent(new Event("look")); }];
}
