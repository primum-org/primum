// Write the TypeScript types of the project's formats from the hand-written JSON Schemas in
// schemas/ (decision 0008): one interface for every object, named as primum-core names its
// classes (tools/gen_schemas.py). The schemas use a small subset of JSON Schema
// (schemas/README.md); anything outside it fails here, with its place.
//
//     pnpm gen    # with the API's types, at every build and check

import { mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath, pathToFileURL } from "node:url";

const SOURCE = new URL("../../../schemas/", import.meta.url);
const TARGET = new URL("../src/generated/formats.ts", import.meta.url);
const SUFFIX = ".schema.json";
const HEADER = "// GENERATED from schemas/ by tools/gen-formats.mjs: do not edit.\n";
const SCALARS = { string: "string", integer: "number", number: "number", boolean: "boolean" };

/** Every schema of a folder, by file name. */
export function load(directory) {
  return new Map(
    readdirSync(directory)
      .filter((name) => name.endsWith(SUFFIX))
      .sort()
      .map((name) => [name, JSON.parse(readFileSync(new URL(name, directory), "utf8"))]),
  );
}

const isObject = (schema) => schema.type === "object";
const className = (name) =>
  name
    .split(/[^A-Za-z0-9]+/)
    .filter(Boolean)
    .map((word) => word[0].toUpperCase() + word.slice(1))
    .join("");

/** The module of types for `schemas` (file name → schema), as text. */
export function render(schemas) {
  function typeOf(schema, file, where) {
    if ("$ref" in schema) return referenced(schema.$ref, file, where);
    if ("const" in schema) return JSON.stringify(schema.const);
    if ("enum" in schema) return schema.enum.map((value) => JSON.stringify(value)).join(" | ");
    if (schema.type === "array") {
      if (schema.items === undefined) throw new Error(`${where}: an array needs an items schema`);
      return `readonly (${typeOf(schema.items, file, `${where}/items`)})[]`;
    }
    const kinds = Array.isArray(schema.type) ? schema.type : [schema.type];
    if (kinds.every((kind) => kind in SCALARS)) return [...new Set(kinds.map((kind) => SCALARS[kind]))].join(" | ");
    throw new Error(`${where}: needs a scalar type, a const, an enum, an array or a $ref`);
  }

  function referenced(ref, file, where) {
    const [named, pointer = ""] = ref.split("#");
    const targetFile = named || file;
    const schema = schemas.get(targetFile);
    if (schema === undefined) throw new Error(`${where}: $ref to an unknown schema ${targetFile}`);
    if (pointer === "") return className(schema.title);
    const key = /^\/\$defs\/(\w+)$/.exec(pointer)?.[1];
    const definition = key === undefined ? undefined : schema.$defs?.[key];
    if (definition === undefined) throw new Error(`${where}: $ref must name a schema or one of its $defs: ${ref}`);
    return isObject(definition) ? className(key) : typeOf(definition, targetFile, `${targetFile}#${pointer}`);
  }

  function declaration(name, schema, file, where) {
    const required = new Set(schema.required ?? []);
    const fields = Object.entries(schema.properties ?? {}).map(
      ([field, child]) =>
        `  readonly ${field}${required.has(field) ? "" : "?"}: ${typeOf(child, file, `${where}/properties/${field}`)};`,
    );
    const comment = schema.description ? `/** ${schema.description} */\n` : "";
    return `${comment}export interface ${name} {\n${fields.join("\n")}\n}\n`;
  }

  const declarations = [];
  for (const [file, schema] of schemas) {
    if (isObject(schema)) declarations.push(declaration(className(schema.title), schema, file, file));
    for (const [key, definition] of Object.entries(schema.$defs ?? {})) {
      if (isObject(definition)) declarations.push(declaration(className(key), definition, file, `${file}#/$defs/${key}`));
    }
  }
  return `${HEADER}\n${declarations.join("\n")}`;
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  mkdirSync(new URL(".", TARGET), { recursive: true });
  writeFileSync(fileURLToPath(TARGET), render(load(SOURCE)));
}
