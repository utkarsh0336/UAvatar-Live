import type { Page } from "../../kit/pages";
import { Audit } from "./Audit";
import { Privacy } from "./Privacy";
import { Reports } from "./Reports";
import { Roles } from "./Roles";
import { Settings } from "./Settings";

/** The pages about the AI teacher, reports, privacy, roles and the log. */
export const care: Page[] = [
  { path: "/sm/teacher", title: "kit.tab.sm.ai", roles: ["school_admin"], view: Settings },
  { path: "/sm/reports", title: "kit.tab.sm.reports", roles: ["school_admin"], view: Reports },
  { path: "/sm/privacy", title: "kit.tab.sm.privacy", roles: ["school_admin"], view: Privacy },
  { path: "/sm/roles", title: "kit.tab.sm.roles", roles: ["school_admin"], view: Roles },
  { path: "/sm/audit", title: "kit.tab.sm.audit", roles: ["school_admin"], view: Audit },
];
