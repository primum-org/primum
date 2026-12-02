import { expect, test } from "vitest";

import {
  draftOfVariable,
  errorsOf,
  hasInitial,
  issuesAt,
  lostWith,
  manifestOf,
  manifestOperation,
  retyped,
  variableOperation,
  varsFilesOf,
} from "@/project";
import type { ProjectBody } from "@/api/types";
import { BRIGHTNESS, brightness, file, greeting, issue, manifest, project } from "@/testing/project";

const variablesOf = (read: ProjectBody) => varsFilesOf(read).flatMap((file) => file.variables);

const first = (variables: unknown[]) => {
  const read = variablesOf(project({}, variables))[0];
  if (read === undefined) throw new Error("the project has no variable that reads");
  return read;
};

test("the manifest as a form shows it: what it lacks is empty", () => {
  expect(manifestOf(project())).toEqual({ name: "Shop window", description: "Lights for the shop", timeZone: "" });
});

test("a manifest that is not JSON, or no object, or of no text, cannot be read", () => {
  expect(manifestOf(project({}, [], "{ not json"))).toBeNull();
  expect(manifestOf(project({}, [], "[1, 2]"))).toBeNull();
  expect(manifestOf(project({ files: [{ path: "project.json", bytes: 3, text: null }] }))).toBeNull();
  expect(manifestOf(project({ files: [] }))).toBeNull();
});

test("a field of the manifest that is not what its format says is left out, not shown", () => {
  expect(manifestOf(project({}, [], manifest({ name: 7, timeZone: ["x"] })))).toMatchObject({
    name: "",
    timeZone: "",
  });
});

test("the variables of every .vars file, with their place in it", () => {
  const read = variablesOf(project());

  expect(read.map((each) => [each.name, each.path, each.pointer])).toEqual([
    ["brightness", "shop.vars", "/variables/0"],
    ["greeting", "shop.vars", "/variables/1"],
  ]);
  expect(read[0]).toMatchObject({ id: BRIGHTNESS, type: "integer", initial: 80, min: 0, max: 100, step: null, label: null, setting: true, persistent: false });
});

test("a variable without an id or a type is left out, and the others keep their place", () => {
  const read = variablesOf(project({}, [{ name: "broken" }, "nothing", brightness({ type: "colour" }), greeting()]));

  expect(read.map((each) => [each.name, each.pointer])).toEqual([["greeting", "/variables/3"]]);
});

test("a .vars file that cannot be read has no variables to show", () => {
  expect(variablesOf(project({ files: [{ path: "a.vars", bytes: 1, text: "{" }] }))).toEqual([]);
  expect(variablesOf(project({ files: [{ path: "a.vars", bytes: 20, text: '{"variables": 3}' }] }))).toEqual([]);
});

test("a value that is not of the variable's type is no initial value", () => {
  expect(first([brightness({ initial: "eighty", min: "0" })])).toMatchObject({ initial: null, min: null });
});

test("the issues of a place are its own and those inside it, never its neighbour's", () => {
  const issues = [
    issue({ pointer: "/variables/1" }),
    issue({ pointer: "/variables/1/min" }),
    issue({ pointer: "/variables/10" }),
    issue({ pointer: "/variables/1", path: "other.vars" }),
    issue({ pointer: null, path: null }),
  ];

  expect(issuesAt(issues, "shop.vars", "/variables/1")).toEqual(issues.slice(0, 2));
});

test("only errors keep a project from running", () => {
  expect(errorsOf(project({ problems: [issue(), issue({ severity: "warning" })] }))).toBe(1);
});

test("a form that holds what the variable has asks for no change", () => {
  const variable = first([brightness({ label: "Brightness", step: 5 })]);

  expect(variableOperation(variable, draftOfVariable(variable))).toBeNull();
});

test("the operation carries only what differs, and takes away what was emptied", () => {
  const variable = first([brightness({ label: "Brightness", step: 5 })]);
  const draft = { ...draftOfVariable(variable), label: "", max: 255, step: "" as const, persistent: true };

  expect(variableOperation(variable, draft)).toEqual({
    op: "set_variable",
    variable: BRIGHTNESS,
    max: 255,
    persistent: true,
    clear: ["label", "step"],
  });
});

test("an optional field that was empty and still is, is not taken away", () => {
  const variable = first([brightness()]);

  expect(variableOperation(variable, { ...draftOfVariable(variable), initial: 50 })).toEqual({
    op: "set_variable",
    variable: BRIGHTNESS,
    initial: 50,
  });
});

test("a number with its field empty has no initial value; a text may be empty", () => {
  const number = first([brightness()]);
  const text = first([greeting()]);

  expect(hasInitial({ ...draftOfVariable(number), initial: "" })).toBe(false);
  expect(variableOperation(text, { ...draftOfVariable(text), initial: "" })).toMatchObject({ initial: "" });
});

test("a text has no limits or step to send", () => {
  const text = first([greeting()]);

  expect(variableOperation(text, { ...draftOfVariable(text), min: 3, label: "Hi" })).toEqual({
    op: "set_variable",
    variable: text.id,
    label: "Hi",
  });
});

test("the manifest's operation: a name changed, a description emptied, a time zone given", () => {
  const read = { name: "Shop", description: "Old", timeZone: "" };

  expect(manifestOperation(read, read)).toBeNull();
  expect(manifestOperation(read, { name: "Shop 2", description: "", timeZone: "Europe/Madrid" })).toEqual({
    op: "set_project",
    name: "Shop 2",
    timeZone: "Europe/Madrid",
    clear: ["description"],
  });
});

test("a name that is another is sent alone; one left empty is no change", () => {
  const variable = first([brightness()]);

  expect(variableOperation(variable, { ...draftOfVariable(variable), name: " light " })).toEqual({
    op: "set_variable",
    variable: variable.id,
    name: "light",
  });
  expect(variableOperation(variable, { ...draftOfVariable(variable), name: "  " })).toBeNull();
});

test("a number made a whole number keeps its limits, and goes with its value to start with", () => {
  const variable = first([brightness({ type: "number", step: 5 })]);

  expect(variableOperation(variable, { ...draftOfVariable(variable), type: "integer" })).toEqual({
    op: "set_variable",
    variable: variable.id,
    type: "integer",
    initial: 80,
  });
  expect(lostWith(variable, { ...draftOfVariable(variable), type: "integer" })).toBe(false);
});

test("a number made a text loses the limits and the step it had, in the same operation", () => {
  const variable = first([brightness({ step: 5 })]);
  const draft = { ...draftOfVariable(variable), type: "text" as const, initial: retyped(80, "integer", "text") };

  expect(draft.initial).toBe("");
  expect(variableOperation(variable, draft)).toEqual({
    op: "set_variable",
    variable: variable.id,
    type: "text",
    initial: "",
    clear: ["min", "max", "step"],
  });
  expect(lostWith(variable, draft)).toBe(true);
  expect(lostWith(first([greeting()]), { ...draftOfVariable(first([greeting()])), type: "boolean" })).toBe(false);
});

test("a text made a number has no value to start with until one is given", () => {
  const variable = first([greeting()]);
  const draft = { ...draftOfVariable(variable), type: "number" as const, initial: retyped("Hello", "text", "number") };

  expect(hasInitial(draft)).toBe(false);
  expect(variableOperation(variable, { ...draft, initial: 3, max: 10 })).toEqual({
    op: "set_variable",
    variable: variable.id,
    type: "number",
    initial: 3,
    max: 10,
  });
});

test("a .vars file is read with its id, its variables and its constants, each with its place", () => {
  const constants = [{ id: "c1", name: "CLOSING", type: "text", value: "20:00" }, { name: "no id" }, { id: "c3", name: "MAX", type: "integer", value: "many" }];
  const files = [file("a/b.vars", { id: "f9", constants, variables: [brightness()] }), file("c.vars", "{ not json")];

  expect(varsFilesOf(project({ files }))).toEqual([
    {
      path: "a/b.vars",
      id: "f9",
      variables: [expect.objectContaining({ name: "brightness", pointer: "/variables/0" })],
      constants: [
        { path: "a/b.vars", pointer: "/constants/0", id: "c1", name: "CLOSING", type: "text", value: "20:00" },
        // A value that is none of its type is no value: the form starts empty.
        { path: "a/b.vars", pointer: "/constants/2", id: "c3", name: "MAX", type: "integer", value: null },
      ],
    },
    { path: "c.vars", id: null, variables: [], constants: [] },
  ]);
});
