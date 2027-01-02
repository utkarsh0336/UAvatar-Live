import type { Page, Role } from "../../kit/pages";
import { Demo } from "./Demo";
import "./professions.css";
import { Own, Talk } from "./Own";
import { Area, Overview } from "./Visit";

const EVERYONE: Role[] = ["student", "teacher", "school_admin", "guardian", "platform_admin"];

/**
 * Module 13, task 13.6: Education, Sales, Professional and a demo class, inside this app and not on the live website.
 * All are open pages: a visitor sees them without signing in, a signed-in person finds them in the menu. They show no school data.
 * A student is not sent to the demo class: whether he may use an AI teacher is for his class to say (school/rights.py), and this page knows no class.
 */
export const pages: Page[] = [
  { path: "/professions", title: "professions.title", roles: EVERYONE, open: true, menu: { order: 130, icon: "sparkle" }, view: Overview },
  { path: "/professions/education", title: "professions.education.title", roles: EVERYONE, open: true, view: ({ me }) => <Area name="education" me={me} /> },
  { path: "/professions/sales", title: "professions.sales.title", roles: EVERYONE, open: true, view: ({ me }) => <Area name="sales" me={me} /> },
  { path: "/professions/professional", title: "professions.professional.title", roles: EVERYONE, open: true, view: ({ me }) => <Area name="professional" me={me} /> },
  { path: "/professions/demo", title: "professions.demo.title", roles: EVERYONE, open: true, menu: { order: 131, icon: "play", not: ["student"] }, view: Demo },
  // 13.7: UMaster makes a profession out of settings; a visitor meets only those that are open
  { path: "/professions/own", title: "professions.own.title", roles: ["platform_admin"], view: Own },
  { path: "/professions/talk/:id", title: "professions.professional.title", roles: EVERYONE, open: true, view: Talk },
];
