import { defineConfig, type UserConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

const apiProxy =
  (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env?.VITE_API_PROXY ||
  "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()] as UserConfig["plugins"],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: apiProxy,
        changeOrigin: true,
      },
    },
  },
  preview: {
    port: 5174,
    proxy: {
      "/api": {
        target: apiProxy,
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: "./src/tests/setup.ts",
    exclude: ["e2e/**", "node_modules/**"],
  },
});
