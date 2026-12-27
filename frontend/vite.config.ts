import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode, command }) => {
  // VITE_TRAINER=1: "Create your own avatar" works with the service of trainer/ on this PC. Without it these pages are the preview.
  // A build is for the public website: there it is always the preview, also on a PC that has the switch in its .env.local.
  const env = loadEnv(mode, ".", ["VITE_TRAINER", "TRAINER_", "SCHOOL_"]);
  const trainer = command === "serve" && env.VITE_TRAINER === "1";
  return {
    plugins: [react()],
    cacheDir: (env.TRAINER_PAGE || env.SCHOOL_PAGE) && `node_modules/.vite-${env.TRAINER_PAGE || env.SCHOOL_PAGE}`, // of its own, so that it can run beside `npm run dev`
    define: { "import.meta.env.VITE_TRAINER": JSON.stringify(trainer ? "1" : "") },
    // The pages of the schools (school.html, src/school) are a product of their own: `npm run build:school`. The build of the website does not hold them.
    // The camera of module 10 counts in a worker of its own. Its engine brings a file of its own (wasm), so it is taken as it is and not packed together first.
    optimizeDeps: { exclude: ["onnxruntime-web"] },
    worker: { format: "es" },
    build: mode === "school" ? { outDir: "dist-school", rollupOptions: { input: "school.html" } } : undefined,
    server: {
      host: "127.0.0.1",
      port: 5173,
      strictPort: true,
      // Voice-preview backend (backend/uav_backend/server.py). The Groq key stays in the backend.
      proxy: {
        "/api": { target: "http://127.0.0.1:8787" },
        "/ws": { target: "ws://127.0.0.1:8787", ws: true },
        // The service of school/. `python -m school` says which port it has.
        "/school-api": { target: `http://127.0.0.1:${env.SCHOOL_PORT ?? 8900}`, ws: true, rewrite: (path: string) => path.slice("/school-api".length) },
        ...(trainer && {
          "/trainer": {
            target: `http://127.0.0.1:${env.TRAINER_PORT ?? 8788}`,
            ws: true,
            rewrite: (path: string) => path.slice("/trainer".length),
            // When the service ends in the middle of an answer, the page has to notice it. The events are such an answer: they never come to an end by themselves.
            // (any: the types of Node are not installed here.)
            configure: (proxy: any) => proxy.on("proxyRes", (answer: any, _: unknown, page: any) => answer.on("close", () => answer.complete || page.destroy())),
          },
        }),
      },
    },
  };
});
