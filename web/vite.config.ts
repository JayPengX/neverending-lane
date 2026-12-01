import { defineConfig } from "vite";

// Built into engine/static/player, which the Python server serves at "/".
export default defineConfig({
  base: "/",
  build: { outDir: "../engine/static/player", emptyOutDir: true, chunkSizeWarningLimit: 1500, target: "es2022" },
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8700",
      "/audio": "http://127.0.0.1:8700",
      "/ws": { target: "ws://127.0.0.1:8700", ws: true },
    },
  },
});
