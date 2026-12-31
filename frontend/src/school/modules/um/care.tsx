import type { Page } from "../../kit/pages";
import { Audit } from "./Audit";
import { Health } from "./Health";
import { Links } from "./Links";

/** The pages about other programs, the health of the computers, and security. */
export const care: Page[] = [
  { path: "/um/links", title: "kit.tab.um.links", roles: ["platform_admin"], view: Links },
  { path: "/um/health", title: "kit.tab.um.health", roles: ["platform_admin"], view: Health },
  { path: "/um/audit", title: "kit.tab.um.audit", roles: ["platform_admin"], view: Audit },
  { path: "/um/audit/:view", title: "kit.tab.um.audit", roles: ["platform_admin"], view: Audit }, // straight to the incidents or the deletions
];
