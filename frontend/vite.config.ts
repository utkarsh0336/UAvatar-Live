import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    // Voice-preview backend (backend/uav_backend/server.py). The Groq key stays in the backend.
    proxy: {
      "/api": { target: "http://127.0.0.1:8787" },
      "/ws": { target: "ws://127.0.0.1:8787", ws: true },
    },
  },
});
