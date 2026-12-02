// The hardware of a project as the screens show and change it: the boards and the elements
// its `.hw` files list, read as leniently as the rest of a project (project.ts); what this
// version of Primum says of each board and of each element type (profiles and driver
// manifests, which the board gives: known.ts); and the operations a form sends. Nothing
// here judges a pin or an option: what is offered comes from the profile and the manifest,
// and the board says what is wrong with what was chosen (decision 0044).

import type { KnownHardware, ProjectBody } from "@/api/types";
import { filesOf, newId } from "@/files";
import type { BoardProfile, Driver, DriverParameter, NamedValue, Operation } from "@/generated/formats";
import { finished, isObject, objectAt, type Clearable, type Draft, type Json, type Value } from "@/project";

const HARDWARE_SUFFIX = ".hw";

/** A board of a `.hw` file and where it is, which is where the project's problems point. */
export interface BoardRead {
  readonly path: string;
  readonly pointer: string;
  readonly id: string;
  readonly name: string;
  readonly model: string;
}

/** An element of a `.hw` file. What it does not say, or says with another kind of value,
 * is null: the problems say so. */
export interface ElementRead {
  readonly path: string;
  readonly pointer: string;
  readonly id: string;
  readonly name: string;
  readonly type: string;
  readonly board: string | null;
  readonly pin: number | null;
  readonly activeLow: boolean | null;
  // The options it gives its driver, those that read; null when it gives none.
  readonly config: readonly NamedValue[] | null;
}

/** A `.hw` file: the boards and the elements a form can show, in its order. Its id is
 * what a new one names its file by; null for a file that has none to read. */
export interface HardwareFileRead {
  readonly path: string;
  readonly id: string | null;
  readonly boards: readonly BoardRead[];
  readonly elements: readonly ElementRead[];
}

const text = (value: unknown): string | null => (typeof value === "string" ? value : null);
const isValue = (value: unknown): value is Value =>
  typeof value === "string" || typeof value === "boolean" || (typeof value === "number" && Number.isFinite(value));

function optionsIn(listed: unknown): NamedValue[] | null {
  if (!Array.isArray(listed)) return null;
  return listed.flatMap((entry: unknown) =>
    isObject(entry) && typeof entry.name === "string" && isValue(entry.value)
      ? [{ name: entry.name, value: entry.value }]
      : [],
  );
}

// Every entry of a list that has an id: one without cannot be named by an operation, and
// is left for the problems to say.
function entriesOf<T>(listed: unknown, list: string, read: (pointer: string, entry: Json & { id: string }) => T): T[] {
  if (!Array.isArray(listed)) return [];
  return listed.flatMap((entry: unknown, index) => {
    if (!isObject(entry) || typeof entry.id !== "string") return [];
    return [read(`/${list}/${index}`, { ...entry, id: entry.id })];
  });
}

/** The `.hw` files of a project, by path. */
export function hardwareFilesOf(project: ProjectBody): HardwareFileRead[] {
  return project.files
    .filter((file) => file.path.endsWith(HARDWARE_SUFFIX))
    .map(({ path }) => {
      const held = objectAt(project, path);
      return {
        path,
        id: text(held?.id),
        boards: entriesOf(held?.boards, "boards", (pointer, entry) => ({
          path,
          pointer,
          id: entry.id,
          name: text(entry.name) ?? "",
          model: text(entry.model) ?? "",
        })),
        elements: entriesOf(held?.elements, "elements", (pointer, entry) => ({
          path,
          pointer,
          id: entry.id,
          name: text(entry.name) ?? "",
          type: text(entry.type) ?? "",
          board: text(entry.board),
          pin: typeof entry.pin === "number" ? entry.pin : null,
          activeLow: typeof entry.activeLow === "boolean" ? entry.activeLow : null,
          config: optionsIn(entry.config),
        })),
      };
    });
}

// --- What the board knows ---------------------------------------------------------------

/** The profile of a model; null for one this version has none of, or while the board has
 * not said which it knows. */
export const profileOf = (known: KnownHardware | null, model: string): BoardProfile | null =>
  known?.boards.find((profile) => profile.model === model) ?? null;

/** The manifest of an element type, with the same rule. */
export const driverOf = (known: KnownHardware | null, type: string): Driver | null =>
  known?.drivers.find((driver) => driver.elementType === type) ?? null;

/** The pin of the header a GPIO is on, as it is numbered on the board; null when the
 * profile has no such GPIO. */
export const headerPinOf = (profile: BoardProfile, gpio: number): number | null =>
  profile.pins.find((pin) => pin.gpio === gpio)?.physical ?? null;

// The element types wired to one pin: the ones a form here can make and rewire. An I2C
// device is shown, and waits for its drivers and the scan of its bus (phase 6).
export const PIN_TYPES = ["digital_output", "digital_input", "pwm_output"] as const;
export type PinType = (typeof PIN_TYPES)[number];
export const isPinType = (type: string): type is PinType => PIN_TYPES.some((each) => each === type);
const PWM: PinType = "pwm_output";

/** The types a form offers: those wired to a pin that the board has a driver for. */
export const offeredTypes = (known: KnownHardware | null): PinType[] =>
  PIN_TYPES.filter((type) => driverOf(known, type) !== null);

/** A pin a form offers for an element, and what a person should know before choosing it:
 * who else is wired to it, who else has its PWM channel, that the board keeps it for
 * something, the bus it is a signal of. None of them keeps it from being chosen: the
 * project says the problem, if it is one. */
export interface PinChoice {
  readonly gpio: number;
  readonly physical: number;
  readonly takenBy: readonly string[];
  // For a PWM output: the PWM outputs on the other pins of this pin's channel, which only
  // one of them can have.
  readonly channelWith: readonly string[];
  readonly reserved: string | null;
  readonly bus: string | null;
}

/** The pins of `profile` an element of `type` can be wired to, by GPIO: all its GPIOs, or
 * for a PWM output the ones with a PWM channel. `others` are the other elements of the
 * same board. */
export function pinChoices(profile: BoardProfile, type: string, others: readonly ElementRead[]): PinChoice[] {
  const withPwm = new Set(profile.pwmChannels.flatMap((channel) => channel.gpios));
  const sharing = (gpio: number): string[] => {
    const channel = type === PWM ? profile.pwmChannels.find((each) => each.gpios.includes(gpio)) : undefined;
    if (channel === undefined) return [];
    return others
      .filter((element) => element.type === PWM && element.pin !== null && element.pin !== gpio && channel.gpios.includes(element.pin))
      .map((element) => element.name);
  };
  return profile.pins
    .flatMap((pin) => (pin.gpio === undefined ? [] : [{ gpio: pin.gpio, physical: pin.physical }]))
    .filter((pin) => type !== PWM || withPwm.has(pin.gpio))
    .sort((one, other) => one.gpio - other.gpio)
    .map((pin) => ({
      ...pin,
      takenBy: others.filter((element) => element.pin === pin.gpio).map((element) => element.name),
      channelWith: sharing(pin.gpio),
      reserved: profile.reserved.find((kept) => kept.gpio === pin.gpio)?.reason ?? null,
      bus: profile.buses.find((bus) => bus.signals.some((signal) => signal.gpio === pin.gpio))?.id ?? null,
    }));
}

/** The limits of an option of a type on a board: the manifest's, narrowed by the profile's
 * (`limits`), which is what the board checks. */
export function limitsOf(
  parameter: DriverParameter,
  type: string,
  profile: BoardProfile | null,
): { min: number | null; max: number | null } {
  const limit = profile?.limits.find((each) => each.elementType === type && each.option === parameter.name);
  const tighter = (pick: (...values: number[]) => number, ...values: (number | undefined)[]): number | null => {
    const given = values.filter((value): value is number => value !== undefined);
    return given.length === 0 ? null : pick(...given);
  };
  return { min: tighter(Math.max, parameter.min, limit?.min), max: tighter(Math.min, parameter.max, limit?.max) };
}

/** Whether an option must be given: it has no value to take when it is not. */
export const isRequired = (parameter: DriverParameter): boolean =>
  parameter.default === undefined && parameter.optional !== true;

// --- From what a form holds to the operation that makes it so ---------------------------

export interface BoardDraft {
  name: string;
  model: string;
}

export const draftOfBoard = (board: BoardRead | null): BoardDraft => ({ name: board?.name ?? "", model: board?.model ?? "" });

/** Whether a form says enough to make a board: a name and a model. */
export const isBoardComplete = (draft: BoardDraft): boolean => draft.name.trim() !== "" && draft.model !== "";

export function createBoard(file: string, draft: BoardDraft): Operation | null {
  if (!isBoardComplete(draft)) return null;
  return { op: "create_board", file, id: newId(), name: draft.name.trim(), model: draft.model };
}

/** The operation that leaves a board as its form says, with only what differs; null when
 * nothing does. A name left empty is not a change: there is none to give. */
export function boardOperation(board: BoardRead, draft: BoardDraft): Operation | null {
  const change: Draft<Operation> = { op: "set_board", board: board.id };
  const name = draft.name.trim();
  if (name !== "" && name !== board.name) change.name = name;
  if (draft.model !== "" && draft.model !== board.model) change.model = draft.model;
  return finished(change, []);
}

export const deleteBoard = (id: string): Operation => ({ op: "delete_board", board: id });
export const deleteElement = (id: string): Operation => ({ op: "delete_element", element: id });

/** What a form for an element holds. An option not given is "": its driver's default
 * stands, or it is one that must be given. */
export interface ElementDraft {
  name: string;
  board: string;
  type: string;
  pin: number | "";
  activeLow: boolean;
  options: Record<string, Value | "">;
}

export const draftOfElement = (element: ElementRead | null, type = ""): ElementDraft => ({
  name: element?.name ?? "",
  board: element?.board ?? "",
  type: element?.type ?? type,
  pin: element?.pin ?? "",
  activeLow: element?.activeLow ?? false,
  options: Object.fromEntries((element?.config ?? []).map((option) => [option.name, option.value])),
});

/** A form whose type is now `type`: its options start again, since they are another
 * driver's, and a PWM output is never wired the other way round. */
export const retypedElement = (draft: ElementDraft, type: string): ElementDraft => ({
  ...draft,
  type,
  activeLow: type === PWM ? false : draft.activeLow,
  options: {},
});

/** Whether what a form holds for an option is of another kind than its driver takes: only
 * what the file wrote by hand can be, since a field gives the kind of its option. */
export const isOfAnotherKind = (parameter: DriverParameter, value: Value | "" | undefined): boolean =>
  value !== undefined && value !== "" && parameter.type !== "text" && parameter.type !== "boolean" && typeof value !== "number";

/** Whether a value is none of the ones a list offers for an option: one the file wrote by
 * hand, which the list shows as it is. */
export function isStrayChoice(parameter: DriverParameter, value: Value | "" | undefined): value is Value {
  if (value === undefined || value === "") return false;
  if (parameter.choices !== undefined) return !parameter.choices.some((choice) => choice === value);
  return parameter.type === "boolean" && typeof value !== "boolean";
}

// What a form gives for an option: what its field holds, or nothing. A value of another
// kind is given only while it is the one the element had (`kept`): the form shows it, and
// leaves it for the project to say.
function givenFor(parameter: DriverParameter, draft: ElementDraft, kept: readonly NamedValue[]): Value | null {
  const value = draft.options[parameter.name];
  if (value === undefined || value === "") return null;
  if (!isOfAnotherKind(parameter, value)) return value;
  return kept.some((option) => option.name === parameter.name && option.value === value) ? value : null;
}

/** The options a form gives, as an element's `config`: the ones of its driver that have a
 * value. With `kept`, the options the element had of the same type: the ones the driver
 * does not know stay as they were, since a form that does not show them does not drop
 * them, and all keep the order the file gave them, so that what did not change reads the
 * same. New ones follow, in the manifest's order. */
export function configOf(draft: ElementDraft, driver: Driver, kept: readonly NamedValue[] = []): NamedValue[] {
  const known = new Set(driver.config.map((parameter) => parameter.name));
  const given = driver.config.flatMap((parameter) => {
    const value = givenFor(parameter, draft, kept);
    return value === null ? [] : [{ name: parameter.name, value }];
  });
  const before = new Set(kept.map((option) => option.name));
  const asBefore = kept.flatMap((option) =>
    known.has(option.name) ? given.filter((each) => each.name === option.name) : [option],
  );
  return [...asBefore, ...given.filter((option) => !before.has(option.name))];
}

/** The options of `driver` that must be given and that the form does not give yet. */
export const missingOptions = (draft: ElementDraft, driver: Driver, kept: readonly NamedValue[] = []): string[] =>
  driver.config
    .filter((parameter) => isRequired(parameter) && givenFor(parameter, draft, kept) === null)
    .map((parameter) => parameter.name);

/** The options that keep a change to `element` from being sent: the ones its driver needs
 * that the form takes away or, with another type, does not give. One the file already
 * lacked keeps nothing: the element can be renamed and rewired, and the project goes on
 * saying what it lacks. */
export function optionsToGive(element: ElementRead, draft: ElementDraft, driver: Driver): string[] {
  const typed = draft.type !== element.type;
  const had = element.config ?? [];
  return missingOptions(draft, driver, typed ? [] : had).filter(
    (name) => typed || had.some((option) => option.name === name),
  );
}

/** Whether a form says enough for an element wired to a pin: a name, a board, a pin and
 * every option its driver needs. */
export const isElementComplete = (draft: ElementDraft, driver: Driver): boolean =>
  draft.name.trim() !== "" && draft.board !== "" && typeof draft.pin === "number" && missingOptions(draft, driver).length === 0;

export function createElement(file: string, draft: ElementDraft, driver: Driver): Operation | null {
  if (!isElementComplete(draft, driver) || typeof draft.pin !== "number" || !isPinType(draft.type)) return null;
  const operation: Draft<Operation> = {
    op: "create_element",
    file,
    id: newId(),
    name: draft.name.trim(),
    board: draft.board,
    type: draft.type,
    pin: draft.pin,
  };
  const config = configOf(draft, driver);
  if (draft.activeLow && draft.type !== PWM) operation.activeLow = true;
  if (config.length > 0) operation.config = config;
  return operation;
}

const same = (one: readonly NamedValue[], other: readonly NamedValue[]): boolean =>
  JSON.stringify(one) === JSON.stringify(other);

/** The operation that leaves an element wired to a pin as its form says, with only what
 * differs; null when nothing does. Its options are given whole, as `config` is replaced
 * whole, and taken away when none is left; a type that is another goes with the options
 * of its driver, and a PWM output loses the `activeLow` it had (docs/specs/operations.md). */
export function elementOperation(element: ElementRead, draft: ElementDraft, driver: Driver): Operation | null {
  const change: Draft<Operation> = { op: "set_element", element: element.id };
  const clear: Clearable[] = [];
  const name = draft.name.trim();
  const typed = draft.type !== element.type;
  if (name !== "" && name !== element.name) change.name = name;
  if (draft.board !== "" && draft.board !== element.board) change.board = draft.board;
  if (typed && isPinType(draft.type)) change.type = draft.type;
  if (typeof draft.pin === "number" && draft.pin !== element.pin) change.pin = draft.pin;
  if (draft.type === PWM) {
    if (element.activeLow !== null) clear.push("activeLow");
  } else if (draft.activeLow !== (element.activeLow ?? false)) change.activeLow = draft.activeLow;
  const config = configOf(draft, driver, typed ? [] : (element.config ?? []));
  if (config.length === 0) {
    if (element.config !== null) clear.push("config");
  } else if (!same(config, element.config ?? [])) change.config = config;
  return finished(change, clear);
}

/** The operation for an element this screen does not rewire (an I2C device, a type with no
 * driver here, or anything while the board has not said what it knows): its name and its
 * board. */
export function plainElementOperation(element: ElementRead, draft: ElementDraft): Operation | null {
  const change: Draft<Operation> = { op: "set_element", element: element.id };
  const name = draft.name.trim();
  if (name !== "" && name !== element.name) change.name = name;
  if (draft.board !== "" && draft.board !== element.board) change.board = draft.board;
  return finished(change, []);
}

/** The files that seem to use an element, by path: sequences and events name it by its id,
 * so they would be left with a problem were it taken away. Found by the id in their text;
 * not the file that defines it, and only among the files the explorer shows. */
export function holdersOf(project: ProjectBody, path: string, id: string): string[] {
  const shown = new Set(filesOf(project).map((file) => file.path));
  return project.files
    .filter((file) => file.path !== path && shown.has(file.path) && file.text?.includes(id) === true)
    .map((file) => file.path)
    .sort((one, other) => one.localeCompare(other));
}
