import { NodeFileSystem, NodePath } from "@effect/platform-node-shared"
import { assert, describe, it } from "@effect/vitest"
import { ConfigProvider, Effect, Fiber, Layer, Stream } from "effect"
import { chmodSync, mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { AppConfig } from "./AppConfig"
import { EnvFile, unquote } from "./EnvFile"

const Node = Layer.mergeAll(NodeFileSystem.layer, NodePath.layer)

/** A folder of its own for one test, removed with the scope. */
const folder = Effect.acquireRelease(
  Effect.sync(() => mkdtempSync(join(tmpdir(), "fo-config-"))),
  (directory) => Effect.sync(() => rmSync(directory, { recursive: true, force: true })),
)

describe("AppConfig over .env", () => {
  it.effect("reads the file beneath the environment, as pydantic-settings does", () =>
    Effect.gen(function* () {
      const path = join(yield* folder, ".env")
      writeFileSync(path, "# kept\nFPL_ENTRY_ID=1001\nPORT=8001\nSLEEPER_USERNAME=\n")
      const settings = yield* AppConfig.use((config) => config.current).pipe(
        Effect.provide(AppConfig.layer({ path, env: { PORT: "8123" } }).pipe(Layer.provide(Node))),
      )

      assert.strictEqual(settings.fplEntryId, 1001)
      assert.strictEqual(settings.port, 8123)
      assert.isUndefined(settings.sleeperUsername)
    }).pipe(Effect.scoped))

  it.effect("starts on the environment alone where there is no file", () =>
    Effect.gen(function* () {
      const path = join(yield* folder, ".env")
      const settings = yield* AppConfig.use((config) => config.current).pipe(
        Effect.provide(AppConfig.layer({ path, env: { FPL_ENTRY_ID: "7" } }).pipe(Layer.provide(Node))),
      )
      assert.strictEqual(settings.fplEntryId, 7)
    }).pipe(Effect.scoped))

  it.live("reloads when the Python app writes the file, and keeps what is in force when an edit does not read", () =>
    Effect.gen(function* () {
      const path = join(yield* folder, ".env")
      writeFileSync(path, "FPL_ENTRY_ID=1\n")
      const seen = yield* AppConfig.use((config) =>
        Effect.gen(function* () {
          const changes = yield* config.changes.pipe(Stream.take(2), Stream.runCollect, Effect.forkScoped)
          yield* Effect.sleep("50 millis")
          writeFileSync(path, "FPL_ENTRY_ID=0\n")
          yield* Effect.sleep("300 millis")
          writeFileSync(path, "FPL_ENTRY_ID=2\n")
          return yield* Fiber.join(changes)
        }),
      ).pipe(Effect.provide(AppConfig.layer({ path, env: {} }).pipe(Layer.provide(Node))))

      assert.deepStrictEqual(
        [...seen].map((settings) => settings.fplEntryId),
        [1, 2],
      )
    }).pipe(Effect.scoped, Effect.timeout("10 seconds")))

  it.effect("serves fixed settings to a process that never reloads", () =>
    Effect.gen(function* () {
      const settings = yield* AppConfig.read(ConfigProvider.fromEnv({ env: {} }))
      const fixed = AppConfig.layerFixed(settings)
      assert.strictEqual((yield* AppConfig.use((config) => config.current).pipe(Effect.provide(fixed))).port, 8000)
      assert.strictEqual((yield* AppConfig.use((config) => Stream.runCollect(config.changes)).pipe(Effect.provide(fixed))).length, 1)
    }))
})

describe("EnvFile, read-only", () => {
  it.effect("reads each assignment as a dotenv parser does, and names the keys no setting reads", () =>
    Effect.gen(function* () {
      const directory = yield* folder
      const path = join(directory, ".env")
      writeFileSync(path, '# a comment\n\nGOOGLE_API_KEY="a \\"quoted\\" key"\nSLEEPER_USERNAME=\'it\\s\'\nFPL_ENTRY_ID = 1001\nTYPO_KEY=1\nnot an assignment\n')
      const file = yield* EnvFile.pipe(Effect.provide(EnvFile.layer(path).pipe(Layer.provide(Node))))

      assert.deepStrictEqual(
        [...(yield* file.values)],
        [
          ["GOOGLE_API_KEY", 'a "quoted" key'],
          ["SLEEPER_USERNAME", "it\\s"],
          ["FPL_ENTRY_ID", "1001"],
          ["TYPO_KEY", "1"],
        ],
      )
      assert.deepStrictEqual(yield* file.unknown, ["TYPO_KEY"])
      assert.isTrue(yield* file.writable)
      assert.strictEqual(unquote('"'), '"')
    }).pipe(Effect.scoped))

  it.effect("reads a missing file as empty, writable where its folder is", () =>
    Effect.gen(function* () {
      const directory = yield* folder
      const file = yield* EnvFile.pipe(Effect.provide(EnvFile.layer(join(directory, ".env")).pipe(Layer.provide(Node))))
      assert.strictEqual((yield* file.values).size, 0)
      assert.isTrue(yield* file.writable)
    }).pipe(Effect.scoped))

  it.effect("says a read-only file is not writable, and reads an unreadable one as empty", () =>
    Effect.gen(function* () {
      const directory = yield* folder
      const path = join(directory, ".env")
      writeFileSync(path, "PORT=1\n")
      chmodSync(path, 0o000)
      const file = yield* EnvFile.pipe(Effect.provide(EnvFile.layer(path).pipe(Layer.provide(Node))))
      const unreadable = process.platform === "win32" || process.getuid?.() === 0

      if (!unreadable) {
        assert.isFalse(yield* file.writable)
        assert.strictEqual((yield* file.values).size, 0)
      }
      chmodSync(path, 0o600)
    }).pipe(Effect.scoped))
})
