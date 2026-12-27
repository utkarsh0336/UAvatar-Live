import type { ComponentType } from "react";
import type { IconName } from "../../components/Icon";

export type Role = "student" | "teacher" | "school_admin" | "guardian" | "platform_admin";
export interface Me {
  uid: string;
  name: string;
  roles: Role[];
  positions: string[];
  language: string;
}
export interface Page {
  /** "/quizzes/:id". It begins with the name of the module. */
  path: string;
  /** The key of a text, never the text itself. */
  title: string;
  /** Who sees it. The service checks it again: this only decides what is shown. */
  roles: Role[];
  /** In the menu, sorted by `order`: module number times 10. `rare`: not needed every day; the simple mode of module 8 folds it away under "More". */
  menu?: { order: number; icon: IconName; rare?: boolean };
  /** true: the whole screen without header and menu, for the big screen of a class. */
  bare?: boolean;
  view: ComponentType<{ params: Record<string, string>; me: Me }>;
}

/** Every module brings its own pages: modules/<name>/pages.tsx exports `pages`. Nobody has to change a list for a new one. */
const files = import.meta.glob<{ pages: Page[] }>("../modules/*/pages.tsx", { eager: true });
export const PAGES: Page[] = Object.values(files).flatMap((f) => f.pages);
/** For scripts/verify-school.mjs: it opens every page of every module by itself. */
if (import.meta.env.DEV) Object.assign(window, { schoolPages: PAGES.map(({ path, title, roles, bare }) => ({ path, title, roles, bare: !!bare })) });
