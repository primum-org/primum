// The bodies of the board's API, by name. They come from the runtime's models
// (apps/webui/openapi.json, written by `just gen`): never written by hand here.

import type { components } from "@/generated/api";
import type { BoardProfile, Driver } from "@/generated/formats";

type Schemas = components["schemas"];

export type ErrorBody = Schemas["ErrorBody"];
export type PairingBody = Schemas["PairingBody"];
export type PairedBody = Schemas["PairedBody"];
export type DeviceBody = Schemas["DeviceBody"];
export type StateBody = Schemas["StateBody"];
export type OutputState = Schemas["OutputStateBody"];
export type InputState = Schemas["InputStateBody"];
export type SequenceState = Schemas["SequenceStateBody"];
export type VariableState = Schemas["VariableStateBody"];
export type EventState = Schemas["EventStateBody"];
export type PackagesBody = Schemas["PackagesBody"];
export type PackageBody = Schemas["PackageBody"];
export type AutomationState = Schemas["AutomationStateBody"];
export type ScheduleState = Schemas["ScheduleStateBody"];
export type TraceBody = Schemas["TraceBody"];
export type TraceEntry = Schemas["TraceEntryBody"];
export type IssueBody = Schemas["IssueBody"];
export type RefusalBody = Schemas["RefusalBody"];
export type KeptProject = Schemas["KeptProjectBody"];
export type ProjectsBody = Schemas["ProjectsBody"];
export type ProjectBody = Schemas["ProjectBody"];
export type ProjectFile = Schemas["ProjectFileBody"];
export type TakeableName = Schemas["TakeableNameBody"];
export type PreviewBody = Schemas["PreviewBody"];
export type PreviewElement = Schemas["PreviewElementBody"];
export type PreviewSegment = Schemas["PreviewSegmentBody"];

/** The boards and the element types the board knows. The API gives each profile and each
 * manifest as its file is, so their shape is their schema's, not the API's. */
export interface KnownHardware {
  readonly boards: readonly BoardProfile[];
  readonly drivers: readonly Driver[];
}
