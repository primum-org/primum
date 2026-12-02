// The parts a project is shown in. The first is the one its address names without saying
// any (#/projects/<id>); each of the others is a word after it (#/projects/<id>/files).

export const PARTS = ["summary", "files", "variables", "hardware"] as const;
export type Part = (typeof PARTS)[number];

/** The part an address names; the first for none, or for a word that is no part. */
export const partOf = (word: unknown): Part => PARTS.find((part) => part === word) ?? "summary";
