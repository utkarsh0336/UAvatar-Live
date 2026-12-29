// Prepare the licensed Iris avatar once, outside Git. Browsers only contact our own origin.
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { gzipSync, gunzipSync } from "node:zlib";
import { join } from "node:path";

const dir = fileURLToPath(new URL("../../public/local-media/sofia/", import.meta.url));
const dst = join(dir, "iris-26.bin");
const expected = "3fa95467a25c8ea6ded8238df8cb27545f33378db706db8a8e0da0d9afee9274";
const valid = bytes => createHash("sha256").update(bytes).digest("hex") === expected;
const url = "https://pub-2abd0b10bdf34cad9d2e17dc5178a6b1.r2.dev/avatars/iris/full.bin";
const stop = why => { console.error(`Sofia's face ${why}. Nothing was saved; without it she would be a still picture.`); process.exit(1); };
// No curl: the image that builds the website (node:22-bookworm-slim) has none.
const download = async () => {
  const r = await fetch(url, { redirect: "error", signal: AbortSignal.timeout(180_000) });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return Buffer.from(await r.arrayBuffer());
};
let ready = false;
try { ready = existsSync(dst) && valid(gunzipSync(readFileSync(dst))); } catch { /* repair a damaged copy */ }
if (!ready) {
  mkdirSync(dir, { recursive: true });
  const raw = process.argv[2] ? readFileSync(process.argv[2]) :
    await download().catch(download).catch(e => stop(`could not be downloaded from ${url} (${e.cause?.code ?? e.message})`));
  if (!valid(raw)) stop("is not the expected file (wrong checksum): check the OpenIris catalogue before updating");
  const tmp = dst + "." + process.pid + ".tmp";
  writeFileSync(tmp, gzipSync(raw, { level: 6 }));
  renameSync(tmp, dst);
  console.log("Prepared Iris v26 for Sofia.");
}
