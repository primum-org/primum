// A project for tests, as the board answers it: its files as text, and no problems.

import type { IssueBody, ProjectBody } from "@/api/types";

export const PROJECT_ID = "4eee7d1a-4a13-48f8-9093-48dfa1347770";
export const BRIGHTNESS = "334b5eab-ff76-40b9-aafe-c7155710ff8e";
export const GREETING = "9d2f6c1e-0b7a-4c58-9a51-3f0e8a7b6c5d";

export const manifest = (over: object = {}): object => ({
  id: PROJECT_ID,
  kind: "project",
  schemaVersion: 1,
  name: "Shop window",
  description: "Lights for the shop",
  ...over,
});

export const brightness = (over: object = {}): object => ({
  id: BRIGHTNESS,
  name: "brightness",
  type: "integer",
  initial: 80,
  min: 0,
  max: 100,
  setting: true,
  ...over,
});

export const greeting = (over: object = {}): object => ({
  id: GREETING,
  name: "greeting",
  type: "text",
  initial: "Hello",
  ...over,
});

export const file = (path: string, content: unknown) => {
  const text = typeof content === "string" ? content : JSON.stringify(content);
  return { path, bytes: text.length, text };
};

/** A project with a manifest and one `.vars` file with `variables`. A string is put in a
 * file as it is: a file that is not JSON. */
export const project = (
  over: Partial<ProjectBody> = {},
  variables: unknown = [brightness(), greeting()],
  about: unknown = manifest(),
): ProjectBody => ({
  id: PROJECT_ID,
  name: "Shop window",
  revision: "sha256:one",
  changedAt: "2026-12-01T14:45:00+00:00",
  valid: true,
  problems: [],
  names: [],
  seen: [],
  files: [
    file("project.json", about),
    file("shop.vars", { id: "f1", kind: "variables", schemaVersion: 1, constants: [], variables }),
  ],
  ...over,
});

export const issue = (over: Partial<IssueBody> = {}): IssueBody => ({
  code: "variable.limits_invalid",
  params: { name: "brightness", min: 90, max: 10 },
  severity: "error",
  path: "shop.vars",
  pointer: "/variables/0",
  fileId: "f1",
  ...over,
});
