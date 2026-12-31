import { care } from "./care";
import { main } from "./main";
import { shared } from "./shared";
import "./um.css";

/** UMaster: the pages of UAvatar's own people in the simple design (canvas "UAvatar simple UI", the screens Um…). The service behind them is that of the modules. */
export const pages = [...main, ...care, ...shared];
