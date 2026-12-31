import type { Page } from "../../kit/pages";
import { Call } from "./Call";
import { Home, Left } from "./Home";
import { OneQuiz } from "./Play";
import { MyProgress } from "./Progress";
import { Quizzes } from "./Quizzes";
import { Settings } from "./Settings";
import { Things } from "./Things";

const roles: Page["roles"] = ["student"];
export const main: Page[] = [
  { path: "/st", title: "st.page.home", roles, view: Home },
  { path: "/st/left/:id", title: "st.left.title", roles, view: Left },
  { path: "/st/class/:id", title: "st.page.class", roles, bare: true, view: Call },
  { path: "/st/quizzes", title: "st.quizzes.title", roles, view: Quizzes },
  { path: "/st/quizzes/:id", title: "st.play.title", roles, view: OneQuiz },
  { path: "/st/progress", title: "st.progress.title", roles, view: MyProgress },
  { path: "/st/things", title: "st.things.title", roles, view: Things },
  { path: "/st/things/:id", title: "st.things.title", roles, view: Things },
  { path: "/st/settings", title: "st.set.title", roles, view: Settings },
];
