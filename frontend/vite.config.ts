import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// In development, API calls go to the Python server on port 8000.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  test: { environment: "jsdom", setupFiles: ["src/test/setup.ts"] },
});