import { expect, test } from "vitest";

import {
  draftOfVariable,
  errorsOf,
  hasInitial,
  issuesAt,
  manifestOf,
  manifestOperation,
  variableOperation,
  variablesOf,
} from "@/project";
import { BRIGHTNESS, brightness, greeting, issue, manifest, project } from "@/testing/project";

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

  expect(hasInitial(number, { ...draftOfVariable(number), initial: "" })).toBe(false);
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
