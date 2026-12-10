// The parts a project is shown in. The first is the one its address names without saying
// any (#/projects/<id>); each of the others is a word after it (#/projects/<id>/files).
// A part that shows one thing at a time says which after its word: a sequence has an
// address of its own (#/projects/<id>/sequences/<its id>).

export const PARTS = ["summary", "files", "variables", "hardware", "sequences", "automations"] as const;
export type Part = (typeof PARTS)[number];

/** The part an address names; the first for none, or for a word that is no part. */
export const partOf = (word: unknown): Part => PARTS.find((part) => part === word) ?? "summary";

/** What an address names after its part; nothing when it names none. */
export const itemOf = (word: unknown): string | null => (typeof word === "string" && word !== "" ? word : null);
