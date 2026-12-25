import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  // VITE_TRAINER=1: "Create your own avatar" works with the service of trainer/ on this PC. Without it these pages are the preview.
  const env = loadEnv(mode, ".", ["VITE_TRAINER", "TRAINER_"]);
  const trainer = env.VITE_TRAINER === "1";
  return {
    plugins: [react()],
    cacheDir: env.TRAINER_PAGE && `node_modules/.vite-${env.TRAINER_PAGE}`, // of its own, so that it can run beside `npm run dev`
    define: { "import.meta.env.VITE_TRAINER": JSON.stringify(trainer ? "1" : "") },
    server: {
      host: "127.0.0.1",
      port: 5173,
      strictPort: true,
      // Voice-preview backend (backend/uav_backend/server.py). The Groq key stays in the backend.
      proxy: {
        "/api": { target: "http://127.0.0.1:8787" },
        "/ws": { target: "ws://127.0.0.1:8787", ws: true },
        ...(trainer && { "/trainer": { target: `http://127.0.0.1:${env.TRAINER_PORT ?? 8788}`, ws: true, rewrite: (path: string) => path.slice("/trainer".length) } }),
      },
    },
  };
});
