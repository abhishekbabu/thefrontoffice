import { defineConfig } from "vitest/config"

// The TypeScript server's suite, on Node: v8 coverage does not work under
// Bun's JavaScriptCore, and running here proves the code is runtime-agnostic.
// The UI's suite is web/vite.config.ts.
export default defineConfig({
  test: {
    include: ["packages/*.test.ts", "packages/*/src/**/*.test.ts", "apps/*/src/**/*.test.ts"],
    coverage: {
      provider: "v8",
      include: ["packages/*/src/**/*.ts", "apps/*/src/**/*.ts"],
      // Main.ts only names Bun and launches; CI boots it and asks /api/health.
      // `support/` is what tests share.
      exclude: ["**/*.test.ts", "**/support/**", "apps/server/src/Main.ts"],
      thresholds: { lines: 95, functions: 95, branches: 95, statements: 95 },
    },
  },
})
