/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    // Keep the browser's Host header (localhost); Django's ALLOWED_HOSTS
    // rejects "backend". The string shorthand would set changeOrigin.
    proxy: { "/api": { target: "http://backend:8000", changeOrigin: false } },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["src/test/setup.ts"],
  },
});
