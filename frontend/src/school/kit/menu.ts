import type { IcName } from "./icons";
import type { Me, Role } from "./pages";

/** The four modules of the simple design, and `fa` for parents, whose pages the design does not draw. Each has a menu and a colour of its own (simple.css). */
export type Mod = "um" | "sm" | "te" | "st" | "fa";
export interface Tab {
  /** Its name is the text `kit.tab.<mod>.<key>`, and `….short` under the icon of a phone. */
  key: string;
  icon: IcName;
  /** Where it leads. */
  path: string;
  /** More addresses that belong to it: a page that opens from it keeps it lit. The longest one that fits wins. */
  also?: string[];
  /** A little room above it. */
  gap?: boolean;
}

export const MENU: Record<Mod, Tab[]> = {
  um: [
    { key: "dash", icon: "home", path: "/um", also: ["/home"] },
    { key: "schools", icon: "school", path: "/um/schools", gap: true, also: ["/people/schools", "/um/help"] },
    { key: "plans", icon: "card", path: "/um/plans", also: ["/licences"] },
    { key: "avatar", icon: "face", path: "/um/avatar", gap: true, also: ["/studio", "/professions/own"] },
    { key: "langs", icon: "globe", path: "/um/languages", also: ["/languages"] },
    { key: "know", icon: "folder", path: "/um/books", gap: true, also: ["/knowledge", "/lessons"] },
    { key: "ai", icon: "chip", path: "/um/ai" },
    { key: "links", icon: "plug", path: "/um/links", also: ["/links"] },
    { key: "health", icon: "pulse", path: "/um/health", gap: true, also: ["/machines", "/acceptance"] },
    { key: "audit", icon: "shield", path: "/um/audit", also: ["/safety"] },
    { key: "users", icon: "idcard", path: "/um/users" },
  ],
  sm: [
    { key: "dash", icon: "home", path: "/sm", also: ["/home"] },
    { key: "teachers", icon: "teacher", path: "/sm/teachers", gap: true },
    { key: "students", icon: "users", path: "/sm/students", also: ["/masters", "/people/accounts", "/links/lists"] },
    { key: "rooms", icon: "room", path: "/sm/rooms", also: ["/camera", "/box"] },
    { key: "know", icon: "folder", path: "/sm/books", gap: true, also: ["/knowledge", "/lessons"] },
    { key: "plan", icon: "calendar", path: "/sm/plan", also: ["/masters/timetable"] },
    { key: "ai", icon: "sliders", path: "/sm/teacher" },
    { key: "reports", icon: "chart", path: "/sm/reports", gap: true, also: ["/reports", "/learning"] },
    { key: "privacy", icon: "lock", path: "/sm/privacy", also: ["/safety"] },
    { key: "roles", icon: "key", path: "/sm/roles", also: ["/licences"] },
    { key: "audit", icon: "sync", path: "/sm/audit", also: ["/links"] },
  ],
  te: [
    { key: "classes", icon: "home", path: "/te", also: ["/home"] },
    { key: "setup", icon: "steps", path: "/te/setup", also: ["/lessons"] },
    { key: "live", icon: "live", path: "/te/live", also: ["/classroom", "/camera", "/box"] },
    { key: "know", icon: "folder", path: "/te/books", gap: true, also: ["/knowledge"] },
    { key: "quiz", icon: "quiz", path: "/te/quizzes", also: ["/learning", "/links"] },
    { key: "students", icon: "users", path: "/te/students", gap: true },
    { key: "reports", icon: "chart", path: "/te/reports", also: ["/reports"] },
    { key: "tips", icon: "bulb", path: "/te/tips" },
    { key: "avatar", icon: "face", path: "/te/avatar", also: ["/studio"] },
  ],
  st: [
    { key: "class", icon: "live", path: "/st", also: ["/classroom", "/home"] },
    { key: "quiz", icon: "quiz", path: "/st/quizzes", also: ["/learning"] },
    { key: "progress", icon: "chart", path: "/st/progress", also: ["/reports"] },
    { key: "things", icon: "book", path: "/st/things" },
    { key: "settings", icon: "gear", path: "/st/settings", also: ["/access", "/languages", "/people/mine", "/box"] },
  ],
  fa: [
    { key: "home", icon: "home", path: "/home/start", also: ["/home"] },
    { key: "reports", icon: "chart", path: "/reports" },
    { key: "stored", icon: "lock", path: "/safety/map" },
    { key: "help", icon: "eye", path: "/access" },
  ],
};

const OF: [Role, Mod][] = [["platform_admin", "um"], ["school_admin", "sm"], ["teacher", "te"], ["guardian", "fa"], ["student", "st"]];
/** The modules of a person, the first one is where they begin. Somebody with two roles (the office who also teaches) changes between them in their account. */
export const modsOf = (me: Pick<Me, "roles">): Mod[] => OF.filter(([role]) => me.roles.includes(role)).map(([, mod]) => mod);

const fits = (address: string, path: string) => address === path || address.startsWith(`${path}/`);
/** Which tab is lit for an address: the longest path that it begins with. The first tab ("/um") only for itself, never for "/um/schools". */
export function tabOf(mod: Mod, address: string): Tab | undefined {
  const at = address.split("?")[0], first = MENU[mod][0];
  if (at === "/" || at === first.path) return first;
  let best: Tab | undefined, length = 0;
  for (const tab of MENU[mod])
    for (const path of [tab.path, ...(tab.also ?? [])]) {
      if (path === first.path && tab === first) continue;
      if (fits(at, path) && path.length > length) (best = tab), (length = path.length);
    }
  return best;
}
/** On a phone four of them stand at the bottom, the others under "More"; five or fewer all stand there. */
export const dock = (tabs: Tab[]): [Tab[], Tab[]] => (tabs.length <= 5 ? [tabs, []] : [tabs.slice(0, 4), tabs.slice(4)]);
