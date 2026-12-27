import type { Page } from "../../kit/pages";
import { BigScreen } from "./board";
import "./learning.css";
import { PaperPage } from "./paper";
import { MyQuizzes, Play, ResultPage } from "./student";
import { Bank, Papers, Quiz, Quizzes } from "./teacher";

/** Module 5: quizzes, the question bank, marks with the teacher's yes, question papers. Menu from 50. */
export const pages: Page[] = [
  { path: "/learning", title: "learning.title", roles: ["teacher", "school_admin"], menu: { order: 50, icon: "check" }, view: Quizzes },
  { path: "/learning/bank", title: "learning.bank.title", roles: ["teacher", "school_admin"], menu: { order: 51, icon: "chat" }, view: Bank },
  { path: "/learning/papers", title: "learning.papers.title", roles: ["teacher", "school_admin"], menu: { order: 52, icon: "layout" }, view: Papers },
  { path: "/learning/quiz/:id", title: "learning.quiz.one", roles: ["teacher", "school_admin"], view: Quiz },
  { path: "/learning/board/:id", title: "learning.board.title", roles: ["teacher", "school_admin"], bare: true, view: BigScreen },
  { path: "/learning/paper/:id", title: "learning.paper.title", roles: ["teacher", "school_admin"], bare: true, view: PaperPage },
  { path: "/learning/mine", title: "learning.mine.title", roles: ["student"], menu: { order: 50, icon: "check" }, view: MyQuizzes },
  { path: "/learning/play/:id", title: "learning.play.title", roles: ["student"], view: Play },
  { path: "/learning/result/:id", title: "learning.result.title", roles: ["student"], view: ResultPage },
];
