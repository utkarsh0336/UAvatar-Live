import type { ComponentType } from "react";
import type { IconName } from "../../components/Icon";

export type Role = "student" | "teacher" | "school_admin" | "guardian" | "platform_admin";
export interface Me {
  uid: string;
  name: string;
  roles: Role[];
  positions: string[];
  language: string;
  /** The name of the school, "" for the people of UAvatar. */
  school?: string;
  /** true: a PC with invented schools; every page says so. */
  practice?: boolean;
}
export interface Page {
  /** "/quizzes/:id". It begins with the name of the module. */
  path: string;
  /** The key of a text, never the text itself. */
  title: string;
  /** Who sees it. The service checks it again: this only decides what is shown. */
  roles: Role[];
  /** In the menu, sorted by `order`: module number times 10. `rare`: not needed every day; the simple mode of module 8 folds it away under "More". `not`: roles that may open the page but are not sent to it. */
  menu?: { order: number; icon: IconName; rare?: boolean; not?: Role[] };
  /** true: the whole screen without header and menu, for the big screen of a class. */
  bare?: boolean;
  /** true: also for visitors who are not signed in, and for every signed-in person. Such a page shows no school data, and its calls are open ones. */
  open?: boolean;
  view: ComponentType<{ params: Record<string, string>; me: Me }>;
}

export { allowed, inMenu } from "./parts";
/** The person on an open page when nobody is signed in. */
export const VISITOR: Me = { uid: "", name: "", roles: [], positions: [], language: "" };

/** Every module brings its own pages: modules/<name>/pages.tsx exports `pages`. Nobody has to change a list for a new one. */
const files = import.meta.glob<{ pages: Page[] }>("../modules/*/pages.tsx", { eager: true });
export const PAGES: Page[] = Object.values(files).flatMap((f) => f.pages);
/** For scripts/verify-school.mjs: it opens every page of every module by itself. */
if (import.meta.env.DEV) Object.assign(window, { schoolPages: PAGES.map(({ path, title, roles, bare }) => ({ path, title, roles, bare: !!bare })) });
