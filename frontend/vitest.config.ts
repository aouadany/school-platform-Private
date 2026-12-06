import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    globals: true,
    include: ["src/**/*.test.{ts,tsx}"],
    setupFiles: ["src/test-setup.ts"],
    // Stylesheets read as text by tests that check their rules (theme.css: owner 2026-12-02, R10; primitives.css,
    // review.css, design-system.css: design V3 radii, step markers, option parts). A ?raw import of a stylesheet NOT
    // listed here comes back as "" and any assertion on it passes vacuously. Every other stylesheet stays empty.
    css: { include: [/theme\.css/, /primitives\.css/, /review\.css/, /design-system\.css/] },
  },
});
