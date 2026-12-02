import { expect, test } from "vitest";

import type { ConstantRead } from "@/project";
import { file, manifest, project } from "@/testing/project";
import {
  constantOperation,
  createConstant,
  createVariable,
  draftOfConstant,
  emptyDraft,
  isComplete,
  writersOf,
} from "@/variables";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const closing: ConstantRead = { path: "shop.vars", pointer: "/constants/0", id: "c1", name: "CLOSING", type: "text", value: "20:00" };

test("a new variable names its file, brings an id made here and starts with its value", () => {
  const operation = createVariable("f1", { name: " speed ", type: "integer", value: 3 });

  expect(operation).toEqual({ op: "create_variable", file: "f1", id: expect.stringMatching(UUID), name: "speed", type: "integer", initial: 3 });
  expect(createVariable("f1", { name: "speed", type: "integer", value: 3 })?.id).not.toBe(operation?.id);
});

test("a new constant has a value, not one to start with", () => {
  expect(createConstant("f1", { name: "OPEN", type: "boolean", value: true })).toEqual({
    op: "create_constant",
    file: "f1",
    id: expect.stringMatching(UUID),
    name: "OPEN",
    type: "boolean",
    value: true,
  });
});

test("nothing is made without a name, or without a number where one is needed; a text may be empty", () => {
  expect(createVariable("f1", { name: " ", type: "text", value: "x" })).toBeNull();
  expect(createConstant("f1", { name: "MAX", type: "number", value: "" })).toBeNull();
  expect(isComplete({ name: "MAX", type: "number", value: "" })).toBe(false);
  expect(isComplete({ name: "greeting", type: "text", value: "" })).toBe(true);
  expect(emptyDraft("boolean")).toEqual({ name: "", type: "boolean", value: false });
});

test("a constant changed sends only what differs, and its value with a type that is another", () => {
  const draft = draftOfConstant(closing);

  expect(constantOperation(closing, draft)).toBeNull();
  expect(constantOperation(closing, { ...draft, value: "21:00" })).toEqual({ op: "set_constant", constant: "c1", value: "21:00" });
  expect(constantOperation(closing, { ...draft, name: "CLOSES" })).toEqual({ op: "set_constant", constant: "c1", name: "CLOSES" });
  expect(constantOperation(closing, { ...draft, type: "integer", value: 20 })).toEqual({ op: "set_constant", constant: "c1", type: "integer", value: 20 });
  expect(constantOperation(closing, { ...draft, name: "" })).toBeNull();
});

test("who seems to write a name: the files that hold it as a word, not the one that defines it", () => {
  const files = [
    file("project.json", manifest({ description: "sets speed" })),
    file("shop.vars", { id: "f1", variables: [{ id: "v1", name: "speed" }] }),
    file("scenes/run.sec", { id: "s1", condition: "speed > 3" }),
    file("scenes/other.sec", { id: "s2", condition: "top_speed > 3 and speedy" }),
    file("auto/slow.auto", { id: "a1", set: "speed" }),
    file(".git/notes", "speed"),
    { path: "sound.wav", bytes: 9, text: null },
  ];

  expect(writersOf(project({ files }), "shop.vars", "speed")).toEqual(["auto/slow.auto", "scenes/run.sec"]);
  expect(writersOf(project({ files }), "shop.vars", "")).toEqual([]);
  // A name is looked for as it is written, whatever it has that a pattern would read.
  expect(writersOf(project({ files: [file("a.sec", { id: "s", say: "a.b" }), file("b.sec", { id: "t", say: "axb" })] }), "x.vars", "a.b")).toEqual(["a.sec"]);
});
