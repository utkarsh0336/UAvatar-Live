// The whole project with one command, in the folder frontend:
//
//     npm run show            the database, the service, the teacher and the pages; the browser opens by itself. Ctrl+C ends everything
//     npm run show fresh      the same with new practice data
//
// It starts the finished show of this PC, the same one as the icon on the desktop: see school/show.py.
import { spawn } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

const home = process.env.UAVATAR_SCHOOL_HOME ?? (process.platform === "win32" ? join(process.env.LOCALAPPDATA ?? homedir(), "UAvatar-school") : join(homedir(), ".local/share/uavatar-school"));
const place = join(home, "show"), python = join(place, "python.txt");
if (!existsSync(python)) {
  console.error("The show is not made on this PC yet. In the folder of the repository:  python -m school.show make");
  process.exit(1);
}
process.on("SIGINT", () => {}); // Ctrl+C reaches the show itself: it closes its database first, and then this ends too
const show = spawn(readFileSync(python, "utf8").trim(), ["-m", "school.show", ...process.argv.slice(2)], { cwd: join(place, "app"), stdio: "inherit" });
show.on("error", (e) => {
  console.error(`The show could not start: ${e.message}`);
  process.exit(1);
});
show.on("exit", (code) => process.exit(code ?? 1));
