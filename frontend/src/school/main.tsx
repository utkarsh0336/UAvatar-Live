import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../theme.css";
import "../styles.css";
import "./kit/kit.css";
import { SchoolApp } from "./kit/App";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <SchoolApp />
  </StrictMode>,
);
