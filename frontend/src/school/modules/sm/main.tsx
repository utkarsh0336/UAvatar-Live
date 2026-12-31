import type { Page } from "../../kit/pages";
import { Dash } from "./Dash";
import { Here } from "./Here";
import { Plan } from "./Plan";
import { Rooms, Seats } from "./Rooms";
import { ClassPage, Students } from "./Students";
import { Teachers } from "./Teachers";

const OFFICE: Page["roles"] = ["school_admin"];

export const main: Page[] = [
  { path: "/sm", title: "sm.dash", roles: OFFICE, view: Dash },
  { path: "/sm/teachers", title: "sm.teachers", roles: OFFICE, view: Teachers },
  { path: "/sm/students", title: "sm.students", roles: OFFICE, view: Students },
  { path: "/sm/students/:id", title: "sm.students", roles: OFFICE, view: ClassPage },
  { path: "/sm/rooms", title: "sm.rooms", roles: OFFICE, view: Rooms },
  { path: "/sm/rooms/:id/seats", title: "sm.room.seats", roles: OFFICE, view: Seats },
  { path: "/sm/plan", title: "sm.plan", roles: OFFICE, view: Plan },
  { path: "/sm/here", title: "sm.here.title", roles: OFFICE, open: true, bare: true, view: Here },
];
