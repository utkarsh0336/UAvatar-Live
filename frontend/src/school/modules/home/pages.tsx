import type { Page, Role } from "../../kit/pages";
import "./home.css";
import { HelpPage } from "../um/Help";
import { LookPage } from "./Look";
import { Modules } from "./Modules";
import { Show } from "./Show";
import { Start } from "./Start";
import { TeacherPage } from "./Teacher";

const EVERYONE: Role[] = ["student", "teacher", "school_admin", "guardian", "platform_admin"];

/**
 * Module 17, the front door. "/" is the start page of each person as well: the logo and the sign-in lead there.
 * The show stands in the menu only while the pages run for practice (`python -m school`); on a server the service has no show at all.
 */
export const pages: Page[] = [
  { path: "/", title: "home.start.title", roles: EVERYONE, view: Start },
  { path: "/home/start", title: "home.start.title", roles: EVERYONE, menu: { order: 1, icon: "compass" }, view: Start },
  { path: "/home/modules", title: "home.modules.title", roles: EVERYONE, menu: { order: 2, icon: "layout", rare: true }, view: Modules },
  { path: "/home/show", title: "home.show.title", roles: EVERYONE, ...(import.meta.env.DEV && { menu: { order: 3, icon: "play", rare: true } }), view: Show },
  { path: "/home/teacher", title: "home.teacher.title", roles: EVERYONE, view: TeacherPage },
  { path: "/home/help", title: "um.help.title", roles: EVERYONE.filter((r) => r !== "platform_admin"), view: HelpPage },
  { path: "/home/look", title: "home.look.title", roles: ["platform_admin"], bare: true, view: LookPage },
];
