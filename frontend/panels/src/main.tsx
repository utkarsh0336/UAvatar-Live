import { createRoot } from "react-dom/client";
import "../../src/theme.css";
import "./kit/kit.css";
import { App } from "./App";
import { Provider } from "./kit/state";

createRoot(document.getElementById("root")!).render(<Provider>{(place) => <App place={place} />}</Provider>);
