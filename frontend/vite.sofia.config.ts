// Only for the work on Sofia. Copy it to frontend/. The website on port 5290, with a backend of its own on 8890, so that it can run beside the
// Avatar Trainer (5173, 8787, 8788) without touching vite.config.ts, which belongs to both.
//   npx vite --config vite.sofia.config.ts          backend: BACKEND_PORT=8890
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { defineConfig, mergeConfig } from "vite";
import base from "./vite.config";

export default defineConfig(async (env) => {
  const iris = fileURLToPath(new URL("./scripts/sofia/iris.mjs", import.meta.url));
  execFileSync(process.execPath, [iris], { windowsHide: true, stdio: "inherit" });
  const project = typeof base === "function" ? await base(env) : base;
  return mergeConfig(project, {
    cacheDir: "node_modules/.vite-sofia",
    server: {
      port: 5290,
      strictPort: true,
      proxy: {
        "/api": { target: "http://127.0.0.1:8890" },
        "/ws": { target: "ws://127.0.0.1:8890", ws: true },
      },
    },
  });
});
