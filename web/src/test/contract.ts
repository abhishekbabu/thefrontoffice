/**
 * A test's answer, completed to what the contract says the server sends.
 *
 * Tests answer for the server a field at a time (`{ actions: [] }` for a
 * week), naming only what the case is about. The client decodes every answer
 * with its endpoint's schema (`@fo/api`), which a partial one fails, so a
 * missing field is filled here with the plainest value its schema allows: an
 * empty string, zero, false, null where it may be null, an empty list, the
 * first of a set of literals. What a test names is kept as it gave it, so a
 * wrong value still fails decoding as it would from the server.
 */
import { Api, endpointsOf, successStatus } from "@fo/api";
import { type Schema, SchemaAST } from "effect";
import type { HttpApiEndpoint } from "effect/http-api";

type Json = Schema.Json;

type JsonObject = Schema.JsonObject;

const endpoints = endpointsOf(Api);

/** How many of a path's segments are fixed rather than parameters: the router prefers the most. */
function fixed(endpoint: HttpApiEndpoint.Top): number {
  return endpoint.path.split("/").filter((part) => !part.startsWith(":")).length;
}

/** The endpoint a request reaches: the matching path with the most fixed segments, as the router prefers. */
function endpointOf(method: string, pathname: string): HttpApiEndpoint.Top | undefined {
  const segments = pathname.split("/");

  const matches = (endpoint: HttpApiEndpoint.Top) => {
    const template = endpoint.path.split("/");

    return (
      endpoint.method === method &&
      template.length === segments.length &&
      template.every((part, at) => part.startsWith(":") || part === segments[at])
    );
  };

  return endpoints.filter(matches).sort((a, b) => fixed(b) - fixed(a))[0];
}

/** What a test's answer becomes: its body completed, and the status the endpoint answers with. */
interface Answered {
  readonly body: Json;
  readonly status: number;
}

function isJsonLiteral(literal: SchemaAST.LiteralValue): literal is string | number | boolean {
  return typeof literal !== "bigint";
}

function isObject(value: Json): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isList(value: Json): value is ReadonlyArray<Json> {
  return Array.isArray(value);
}

/** The plainest value `ast` allows. */
function zero(ast: SchemaAST.AST): Json {
  if (ast._tag === "String") return "";

  if (ast._tag === "Number") return 0;

  if (ast._tag === "Boolean") return false;

  if (ast._tag === "Literal") return isJsonLiteral(ast.literal) ? ast.literal : null;

  if (ast._tag === "Arrays") return [];

  if (ast._tag === "Objects") return complete(ast, {});

  if (ast._tag === "Suspend") return zero(ast.thunk());

  if (ast._tag === "Union") {
    const [first] = ast.types;

    return ast.types.some((member) => member._tag === "Null") || first === undefined ? null : zero(first);
  }

  return null;
}

/** `value` with every field `ast` requires and it lacks filled in, all the way down. */
function complete(ast: SchemaAST.AST, value: Json): Json {
  if (ast._tag === "Objects" && isObject(value)) return completeObject(ast, value);

  if (ast._tag === "Arrays" && isList(value)) {
    const [item] = ast.rest;

    return item === undefined ? value : value.map((each) => complete(item, each));
  }

  if (ast._tag === "Union") {
    const kind = isList(value) ? "Arrays" : isObject(value) ? "Objects" : undefined;
    const member = ast.types.find((each) => each._tag === kind);

    return member === undefined ? value : complete(member, value);
  }

  if (ast._tag === "Suspend") return complete(ast.thunk(), value);

  return value;
}

function completeObject(ast: SchemaAST.Objects, value: JsonObject): JsonObject {
  const named = ast.propertySignatures.map(({ name, type }) => {
    const key = String(name);
    const given = value[key];

    if (given !== undefined) return [key, complete(type, given)] as const;

    return SchemaAST.isOptional(type) ? undefined : ([key, zero(type)] as const);
  });

  const [index] = ast.indexSignatures;

  const entries =
    index !== undefined && ast.propertySignatures.length === 0
      ? Object.entries(value).map(([key, item]) => [key, complete(index.type, item)] as const)
      : named.filter((entry) => entry !== undefined);

  return Object.fromEntries([...Object.entries(value), ...entries]);
}

/**
 * A success a test answered `method` `url` with, completed to its endpoint's
 * schema, at the status the endpoint answers with (201 for a create).
 */
export function completed(method: string, url: string, body: Json): Answered {
  const endpoint = endpointOf(method, new URL(url).pathname);
  const [success] = endpoint?.success ?? [];

  if (endpoint === undefined || success === undefined) return { body, status: 200 };

  return { body: complete(SchemaAST.toEncoded(success.ast), body), status: successStatus(endpoint) };
}
