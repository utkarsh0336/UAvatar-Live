import type { Page } from "../../kit/pages";
import { Classes } from "./Classes";
import { Live } from "./Live";
import { Quizzes } from "./Quizzes";
import { Reports } from "./Reports";
import { Setup } from "./Setup";
import { Students } from "./Students";
import { Tips } from "./Tips";

/** Teacher: the classes, the lesson before and while it runs, quizzes, students, reports and the ideas of the AI. */
export const main: Page[] = [
  { path: "/te", title: "te.classes", roles: ["teacher"], view: Classes },
  { path: "/te/setup", title: "te.setup", roles: ["teacher"], view: Setup },
  { path: "/te/live", title: "te.live", roles: ["teacher"], view: Live },
  { path: "/te/quizzes", title: "te.quizzes", roles: ["teacher"], view: Quizzes },
  { path: "/te/students", title: "te.students", roles: ["teacher"], view: Students },
  { path: "/te/reports", title: "te.reports", roles: ["teacher"], view: Reports },
  { path: "/te/tips", title: "te.tips", roles: ["teacher"], view: Tips },
];
