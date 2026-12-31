import { care } from "./care";
import { main } from "./main";
import { shared } from "./shared";
import "./sm.css";

/** School Master: the pages of the school's office in the simple design (canvas "UAvatar simple UI", the screens Sm…). The service behind them is that of the modules. */
export const pages = [...main, ...care, ...shared];
