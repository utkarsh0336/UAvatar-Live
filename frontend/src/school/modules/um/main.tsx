import type { Page } from "../../kit/pages";
import { Ai } from "./Ai";
import { Dash } from "./Dash";
import { Helps } from "./Help";
import { Languages } from "./Languages";
import { Plans } from "./Plans";
import { Schools } from "./Schools";
import { Users } from "./Users";

const roles: Page["roles"] = ["platform_admin"];
/** UMaster's own pages. The others of its menu: care.tsx and shared.tsx. */
export const main: Page[] = [
  { path: "/um", title: "um.dash", roles, view: Dash },
  { path: "/um/schools", title: "um.schools", roles, view: Schools },
  { path: "/um/schools/:id", title: "um.schools", roles, view: Schools },
  { path: "/um/help", title: "um.helps.title", roles, view: Helps },
  { path: "/um/plans", title: "um.plans", roles, view: Plans },
  { path: "/um/plans/:id", title: "um.plans", roles, view: Plans },
  { path: "/um/languages", title: "um.langs", roles, view: Languages },
  { path: "/um/ai", title: "um.ai", roles, view: Ai },
  { path: "/um/users", title: "um.users", roles, view: Users },
];
