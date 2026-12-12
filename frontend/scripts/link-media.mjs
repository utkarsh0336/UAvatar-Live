// Copies the authorized private portrait into the git-ignored public/local-media/
// folder so the dev server can show it. The original file is only read, never changed.
//
// Usage: npm run link-media -- [path/to/presenter.png]
// Default source: %USERPROFILE%/Documents/UAvatar-private/fh-pro-smoke-01/presenter.png
import { copyFileSync, existsSync, mkdirSync, readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const src = resolve(
  process.argv[2] ?? join(homedir(), "Documents", "UAvatar-private", "fh-pro-smoke-01", "presenter.png"),
);
const destDir = resolve(here, "..", "public", "local-media");
const dest = join(destDir, "nancy-portrait.png");

if (!existsSync(src)) {
  console.error(`Portrait not found: ${src}\nPass the path: npm run link-media -- <path-to-presenter.png>`);
  process.exit(1);
}
const sha = (p) => createHash("sha256").update(readFileSync(p)).digest("hex");
const before = sha(src);
mkdirSync(destDir, { recursive: true });
copyFileSync(src, dest);
if (sha(dest) !== before || sha(src) !== before) {
  console.error("Hash mismatch after copy; aborting.");
  process.exit(1);
}
console.log(`Linked portrait (sha256 ${before.slice(0, 16)}...) -> public/local-media/nancy-portrait.png (git-ignored)`);
