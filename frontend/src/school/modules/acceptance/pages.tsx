import type { Page, Role } from "../../kit/pages";
import "./acceptance.css";
import { Done } from "./Done";
import { Guides } from "./Guides";

const STAFF: Role[] = ["platform_admin", "school_admin", "teacher"];

/**
 * Module 16, first version. "What is done" stands in the menu right after "All modules" of module 17 (order 2), and its card there opens it.
 * It is the owner's private list: only UAvatar's admin sees it, on a PC too, as the service decides (`may_read_lines`). The guides are for everybody: staff read all of them, students and parents their own.
 */
export const pages: Page[] = [
  { path: "/acceptance", title: "acceptance.title", roles: ["platform_admin"], menu: { order: 2.5, icon: "check" }, view: Done },
  { path: "/acceptance/guides", title: "acceptance.guides.title", roles: [...STAFF, "student", "guardian"], menu: { order: 160, icon: "info" }, view: Guides },
];
