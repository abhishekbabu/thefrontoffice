import { defineConfig } from "vitest/config"

// The TypeScript server's suite, on Node: running here rather than on Bun proves
// the code is runtime-agnostic. The UI's suite is web/vite.config.ts.
export default defineConfig({
  test: {
    include: ["packages/*.test.ts", "packages/*/src/**/*.test.ts", "apps/*/src/**/*.test.ts"],
    // Two workers on a machine shared with other work; CI's runner is the job's alone.
    maxWorkers: process.env.CI ? "100%" : 2,
  },
})
