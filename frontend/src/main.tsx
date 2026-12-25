import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./theme.css";
import "./styles.css";

/** "#teacher": an avatar of the module teaches at the smart board. Only with the service of trainer/ on this PC (VITE_TRAINER=1); without it the site stays as it is. */
const TEACHER = import.meta.env.VITE_TRAINER === "1" && window.location.hash.startsWith("#teacher");
const TeacherPage = lazy(() => import("./teacher/Teacher").then((m) => ({ default: m.TeacherPage })));

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {TEACHER ? (
      <Suspense fallback={null}>
        <TeacherPage />
      </Suspense>
    ) : (
      <App />
    )}
  </StrictMode>,
);
