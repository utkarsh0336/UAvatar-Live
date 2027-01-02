// The four management panels (Admin, Dev, Quality, Live): a prototype of its own. Neither the website nor the school app holds any of it.
//   npm run panels          on this PC, port 5310
//   npm run build:panels    one file with everything inside: frontend/panels/dist/index.html
import { fileURLToPath } from "node:url";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url));

/** The brand colours and the brand font come from the website's own theme.css; only the address of the font changes, so that it can lie inside the page. */
const brandFont: Plugin = {
  name: "brand-font",
  enforce: "pre",
  transform: (code, id) => (id.endsWith("/src/theme.css") ? code.replace("/assets/fonts/cal-sans-ui-v1.woff2", here("../public/assets/fonts/cal-sans-ui-v1.woff2")) : undefined),
};

/** A published page is one document: script and styles go into it. */
const oneFile: Plugin = {
  name: "one-file",
  enforce: "post",
  generateBundle(_, bundle) {
    const page = bundle["index.html"];
    if (page?.type !== "asset") return;
    let html = String(page.source);
    for (const [name, part] of Object.entries(bundle)) {
      if (part.type === "chunk") html = html.replace(/<script type="module"[^>]*><\/script>/, "").replace("</body>", () => `<script type="module">${part.code.replaceAll("</script", "<\\/script")}</script>\n</body>`);
      else if (name.endsWith(".css")) html = html.replace(/<link rel="stylesheet"[^>]*>/, () => `<style>${part.source}</style>`);
      else continue;
      delete bundle[name];
    }
    page.source = html;
  },
};

export default defineConfig({
  root: here("."),
  cacheDir: here("../node_modules/.vite-panels"),
  plugins: [brandFont, react(), oneFile],
  build: { outDir: "dist", emptyOutDir: true, assetsInlineLimit: 1e6, modulePreload: false, chunkSizeWarningLimit: 2000 },
  server: { host: "127.0.0.1", port: 5310, strictPort: true, fs: { allow: [here("..")] } },
});
