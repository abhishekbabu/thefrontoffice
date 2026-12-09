import * as Domain from "@fo/domain"
import { assert, describe, it } from "@effect/vitest"
import { Schema, SchemaAST } from "effect"
import { readFileSync } from "node:fs"
import * as Api from "./index"

/**
 * The contract's models held to the Python app's, field for field: the shapes
 * `just contract-shapes` writes from its OpenAPI (`python-shapes.json`), which
 * pytest holds to the models. A field added, dropped or renamed on one side,
 * or a literal one allows and the other does not, fails here until both agree.
 */
const python: Readonly<Record<string, Readonly<Record<string, ReadonlyArray<unknown>>>>> = JSON.parse(
  readFileSync(new URL("../python-shapes.json", import.meta.url), "utf8"),
)

/** Every struct the two packages export, by the identifier it carries. */
const structs = new Map(
  [...Object.values(Domain), ...Object.values(Api)].flatMap((value) =>
    Schema.isSchema(value) &&
    SchemaAST.isObjects(value.ast) &&
    typeof value.ast.annotations?.["identifier"] === "string"
      ? [[value.ast.annotations["identifier"], value.ast] as const]
      : [],
  ),
)

/** The literals a field allows, through unions; none where it takes any value of its type. */
const literals = (ast: SchemaAST.AST): ReadonlyArray<unknown> =>
  SchemaAST.isLiteral(ast) ? [ast.literal] : SchemaAST.isUnion(ast) ? ast.types.flatMap(literals) : []

const shapeOf = (ast: SchemaAST.Objects) =>
  Object.fromEntries(
    ast.propertySignatures
      .map(
        ({ name, type }) =>
          [String(name), [...literals(type)].sort((a, b) => String(a).localeCompare(String(b)))] as const,
      )
      .sort(([a], [b]) => a.localeCompare(b)),
  )

const sortedPython = (shape: Readonly<Record<string, ReadonlyArray<unknown>>>) =>
  Object.fromEntries(
    Object.entries(shape)
      .map(([field, values]) => [field, [...values].sort((a, b) => String(a).localeCompare(String(b)))] as const)
      .sort(([a], [b]) => a.localeCompare(b)),
  )

describe("the contract's models", () => {
  it("are every model the Python app sends or takes", () => {
    const missing = Object.keys(python).filter((name) => !structs.has(name))
    assert.deepStrictEqual(missing, [])
  })

  for (const [name, shape] of Object.entries(python)) {
    it(`say ${name} as the Python app does`, () => {
      const ast = structs.get(name)
      assert.isDefined(ast)
      if (ast !== undefined) assert.deepStrictEqual(shapeOf(ast), sortedPython(shape))
    })
  }
})
