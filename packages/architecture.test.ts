import { assert, describe, it } from "@effect/vitest"
import { readdirSync, readFileSync } from "node:fs"
import { join, relative } from "node:path"
import ts from "typescript"

/**
 * The TypeScript server's layering, as `tests/test_architecture.py` holds the
 * Python app's. A package reaches another only through its package.json, so
 * the dependency lists are the layering; these tests hold the lists to it and
 * every import to the lists.
 */

const ROOT = join(import.meta.dirname, "..")

/** Which workspace packages each one may depend on: inward only, as in the Python app. */
const ALLOWED: Readonly<Record<string, ReadonlyArray<string>>> = {
  "@fo/config": [],
  "@fo/domain": [],
  "@fo/application": ["@fo/domain"],
  "@fo/api": ["@fo/domain"],
  "@fo/platforms": ["@fo/domain"],
  "@fo/llm": ["@fo/domain"],
  "@fo/storage": ["@fo/domain", "@fo/platforms"],
  "@fo/competitions": ["@fo/domain", "@fo/platforms"],
  "@fo/server": ["@fo/api", "@fo/application", "@fo/competitions", "@fo/config", "@fo/domain", "@fo/llm", "@fo/platforms", "@fo/storage"],
}

/** Modules that tie code to one runtime: only the entry point may name them. */
const RUNTIME = /^(bun(:.*)?|@effect\/platform-(bun|node|node-shared)|@effect\/sql-sqlite-(bun|node))$/

interface Manifest {
  readonly name: string
  readonly dependencies?: Readonly<Record<string, string>>
  readonly devDependencies?: Readonly<Record<string, string>>
}

interface Workspace {
  readonly dir: string
  readonly manifest: Manifest
}

interface Source {
  readonly path: string
  readonly workspace: Workspace
  readonly imports: ReadonlyArray<string>
}

const readManifest = (dir: string): Manifest => JSON.parse(readFileSync(join(dir, "package.json"), "utf8")) as Manifest

const workspaces = (): ReadonlyArray<Workspace> =>
  ["packages", "apps"].flatMap((group) =>
    readdirSync(join(ROOT, group), { withFileTypes: true })
      .filter((entry) => entry.isDirectory())
      .map((entry) => join(ROOT, group, entry.name))
      .map((dir) => ({ dir, manifest: readManifest(dir) })),
  )

const sources = (): ReadonlyArray<Source> =>
  workspaces().flatMap((workspace) =>
    readdirSync(join(workspace.dir, "src"), { recursive: true, encoding: "utf8" })
      .filter((file) => file.endsWith(".ts"))
      .map((file) => {
        const path = join(workspace.dir, "src", file)
        const imports = ts.preProcessFile(readFileSync(path, "utf8"), true, true).importedFiles.map((i) => i.fileName)
        return { path: relative(ROOT, path), workspace, imports }
      }),
  )

/** A test, or what tests share (`src/support/`): it runs on Node under vitest, never in the server. */
const isTest = (source: Source) => source.path.endsWith(".test.ts") || source.path.split(/[\\/]/).includes("support")

/** The package a bare specifier names: `effect/http` is `effect`, `@fo/api/x` is `@fo/api`. */
const packageOf = (specifier: string) => {
  const parts = specifier.split("/")
  return specifier.startsWith("@") ? parts.slice(0, 2).join("/") : (parts[0] ?? specifier)
}

const isBare = (specifier: string) => !specifier.startsWith(".") && !specifier.startsWith("node:")

const declared = (manifest: Manifest) => Object.keys(manifest.dependencies ?? {})

describe("the server's architecture", () => {
  it("sees every workspace package and the imports in its sources", () => {
    assert.deepStrictEqual(
      workspaces().map(({ manifest }) => manifest.name).sort(),
      Object.keys(ALLOWED).sort(),
    )
    const app = sources().find(({ path }) => path.endsWith(join("server", "src", "App.ts")))
    assert.include(app?.imports ?? [], "@fo/api")
  })

  it("lets each package depend only inward", () => {
    for (const { manifest } of workspaces()) {
      const reached = declared(manifest).filter((name) => name.startsWith("@fo/"))
      const stray = reached.filter((name) => !(ALLOWED[manifest.name] ?? []).includes(name))
      assert.deepStrictEqual(stray, [], `${manifest.name} may not depend on ${stray.join(", ")}`)
    }
  })

  it("imports only what a package declares, so the dependency list is the whole story", () => {
    const tooling = Object.keys(readManifest(ROOT).devDependencies ?? {})
    for (const source of sources()) {
      const own = source.workspace.manifest
      const allowed = [...declared(own), ...(isTest(source) ? [...tooling, ...Object.keys(own.devDependencies ?? {})] : [])]
      const undeclared = source.imports.filter(isBare).map(packageOf).filter((name) => !allowed.includes(name))
      assert.deepStrictEqual(undeclared, [], `${source.path} imports undeclared ${undeclared.join(", ")}`)
    }
  })

  it("names a runtime only in the server's entry point, and in tests, which run on Node", () => {
    const entry = join("server", "src", "Main.ts")
    for (const source of sources().filter((source) => !source.path.endsWith(entry) && !isTest(source))) {
      const named = source.imports.filter((specifier) => RUNTIME.test(packageOf(specifier)))
      assert.deepStrictEqual(named, [], `${source.path} names a runtime: ${named.join(", ")}`)
    }
  })

  it("names FPL's types only in the Premier League's provider, and the runtime's and registry's wiring", () => {
    const named = (source: Source) => {
      const text = readFileSync(join(ROOT, source.path), "utf8")
      return [...text.matchAll(/import\s+(?:type\s+)?\{([^}]*)\}\s+from\s+"@fo\/platforms"/g)]
        .flatMap((found) => (found[1] ?? "").split(","))
        .map((name) => name.replace(/^\s*type\s+/, "").trim())
        .filter((name) => /^Fpl/.test(name))
    }
    const allowed = [join("premier-league", ""), join("server", "src", "Registry.ts"), join("server", "src", "Main.ts")]
    for (const source of sources().filter((source) => !isTest(source))) {
      if (allowed.some((place) => source.path.includes(place))) continue
      assert.deepStrictEqual(named(source), [], `${source.path} names FPL's types outside the Premier League's provider`)
    }
  })

  it("keeps each competition to itself: one reads the shared seams, never another competition", () => {
    const root = join("packages", "competitions", "src")
    for (const source of sources().filter((source) => source.path.startsWith(root))) {
      const [own] = relative(root, source.path).split(/[\\/]/)
      const reached = source.imports
        .filter((specifier) => specifier.startsWith("."))
        .map((specifier) => relative(root, join(ROOT, source.path, "..", specifier)).split(/[\\/]/)[0])
        .filter((place) => place !== own && place !== "shared" && place !== "support" && place !== "index.ts")
      assert.deepStrictEqual(reached, [], `${source.path} reaches into another competition`)
    }
  })

  it("keeps the domain and the application free of any platform API", () => {
    const core = sources().filter(
      (source) => ["@fo/domain", "@fo/application"].includes(source.workspace.manifest.name) && !isTest(source),
    )
    for (const source of core) {
      const io = source.imports.filter((specifier) => specifier.startsWith("node:") || /^effect\/(http|sql)/.test(specifier))
      assert.deepStrictEqual(io, [], `${source.path} reaches I/O: ${io.join(", ")}`)
    }
  })
})
