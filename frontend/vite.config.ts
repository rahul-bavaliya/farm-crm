import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // changeOrigin stays off because the API compares the Origin and Host headers.
  // Vercel sends /api to FastAPI. Locally, this does the same.
  server: { proxy: { "/api": { target: "http://127.0.0.1:8000", changeOrigin: false } } },
  worker: { format: "es" },
  build: { chunkSizeWarningLimit: 1500 },
});
