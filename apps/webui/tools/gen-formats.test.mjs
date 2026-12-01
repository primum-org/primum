// The generator of the formats' types, run by `pnpm test` with Node's own test runner: it
// is a build tool, outside what the app's tests see.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { load, render } from "./gen-formats.mjs";

const one = (schema, others = {}) => render(new Map(Object.entries({ "thing.schema.json": schema, ...others })));
const thing = (properties, more = {}) => ({ title: "Thing", type: "object", properties, ...more });

test("an object is an interface named after its title, its fields read-only, the optional ones marked", () => {
  const module = one(thing({ name: { type: "string" }, size: { type: "integer" } }, { required: ["name"], description: "A thing." }));

  assert.match(module, /^\/\/ GENERATED from schemas\//);
  assert.ok(module.includes("/** A thing. */\nexport interface Thing {\n  readonly name: string;\n  readonly size?: number;\n}\n"));
});

test("a const is its value, an enum its values, a list of types their union, an array read-only", () => {
  const module = one(
    thing({
      kind: { const: "thing" },
      version: { const: 1 },
      mode: { enum: ["end", "hold"] },
      value: { type: ["number", "boolean", "string", "integer"] },
      tags: { type: "array", items: { type: "string" } },
    }),
  );

  assert.ok(module.includes('  readonly kind?: "thing";'));
  assert.ok(module.includes("  readonly version?: 1;"));
  assert.ok(module.includes('  readonly mode?: "end" | "hold";'));
  assert.ok(module.includes("  readonly value?: number | boolean | string;"));
  assert.ok(module.includes("  readonly tags?: readonly (string)[];"));
});

test("a $ref to an object is its interface; to anything else, the type it has", () => {
  const common = { title: "Common definitions", $defs: { id: { type: "string", format: "uuid" } } };
  const module = one(
    thing(
      {
        id: { $ref: "common.schema.json#/$defs/id" },
        parts: { type: "array", items: { $ref: "#/$defs/smallPart" } },
        twin: { $ref: "thing.schema.json" },
      },
      { $defs: { smallPart: { type: "object", properties: { size: { type: "number" } } } } },
    ),
    { "common.schema.json": common },
  );

  assert.ok(module.includes("  readonly id?: string;"));
  assert.ok(module.includes("  readonly parts?: readonly (SmallPart)[];"));
  assert.ok(module.includes("  readonly twin?: Thing;"));
  assert.ok(module.includes("export interface SmallPart {\n  readonly size?: number;\n}"));
  assert.ok(!module.includes("interface Common"));
});

test("what is outside the subset fails, with its place", () => {
  assert.throws(() => one(thing({ odd: { oneOf: [] } })), /thing\.schema\.json\/properties\/odd: needs a scalar type/);
  assert.throws(() => one(thing({ list: { type: "array" } })), /properties\/list: an array needs an items schema/);
  assert.throws(() => one(thing({ far: { $ref: "missing.schema.json" } })), /properties\/far: \$ref to an unknown schema/);
  assert.throws(() => one(thing({ near: { $ref: "#/properties/x" } })), /properties\/near: \$ref must name/);
});

test("the real schemas give one interface for every class of primum-core, by the same names", () => {
  const module = render(load(new URL("../../../schemas/", import.meta.url)));
  const model = readFileSync(new URL("../../../packages/core/src/primum_core/generated/model.py", import.meta.url), "utf8");
  const names = (text, pattern) => [...text.matchAll(pattern)].map((match) => match[1]).sort();

  assert.deepEqual(names(module, /^export interface (\w+) /gm), names(model, /^class (\w+)[(:]/gm));
  assert.ok(module.includes('  readonly op: "set_project" | "set_variable" | '));
  assert.ok(module.includes('  readonly type: "number" | "integer" | "boolean" | "text";'));
});
