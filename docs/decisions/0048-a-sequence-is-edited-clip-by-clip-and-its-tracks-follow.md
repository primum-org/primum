# 0048. A sequence is edited clip by clip, and its tracks follow

- Status: Accepted
- Date: 2026-12-02

## Context
Block 5.6 is the sequence editor of the web UI, in three parts: the operations (a), the
simulated preview (b) and the screen (c). This is the first: what `core` lets anyone
change in a `.sec` file. The operations there are (decisions 0037, 0043, 0044) change
things a file lists flat, each with its id. A sequence says things of itself (its name,
its priority) and lists clips inside tracks; a track has no id and says only its element.
What was open: whether a track is something to create and delete, what a problem "of its
own" is for a clip, and how much of a sequence the first editor changes.

## Decision
- **Four operations**: `set_sequence`, `create_clip`, `set_clip`, `delete_clip`, shaped as
  the others: named by id, the creator brings the id, only what is given changes.
- **`set_sequence` is named by the id of its file**, which is the id of the sequence. It
  changes `name`, `description`, `priority`, `exclusiveGroup`, `whenDone` and
  `whenStartedAgain`, and judges only those: the problems of what the sequence lists are
  not its own.
- **Tracks are implicit** (Joan's choice). A track is born with the first clip of its
  element and goes with the last. `create_clip` says the element; nothing else does.
- **The problems of a clip's own are its shape**, as an element's (decision 0044): what
  its schema says, and each argument being a value or the name of one, not both and not
  neither, and no two with one name: the schema cannot say it, and nothing outside the clip changes it. An action
  its element does not have, an argument the action does not
  take, an overlap with another clip, an element that is not there are the project's:
  the operation is applied and `load_workspace` lists them. `apply_operation` is still
  given no drivers.
- **`arguments` is replaced whole** when given and removed with `clear`, as `config` is.
- **Parameters and blocks have no operation yet.** The first editor shows them and keeps
  them; a sequence with them is still changed clip by clip.
- **A clip is not moved to another element.** It is deleted and made again.

## Alternatives
- *`create_track` and `delete_track`*: a track could be empty, a state with nothing to
  show and nothing it changes when the sequence runs; deleting one would delete its clips,
  several things in one operation; and a track has no id to name it by.
- *Judge a clip against its driver* (the action, its arguments): fewer mistakes get in,
  but `apply_operation` would need the drivers and the hardware of the project, and a clip
  could not be fixed in two steps (the action, then its arguments). The project already
  says these problems, at the clip.
- *Refuse a clip that overlaps another*: two clips could not swap places, and an editor
  that moves one past another would have to order its operations.
- *One operation that replaces a whole track*: simpler to write, and two people (or a
  person and the MCP server) changing two clips would undo each other.

## Consequences
- An editor can leave a sequence with problems while it is being built; it must show the
  project's problems at each clip.
- A track with no clips written by hand stays as it is until a clip is made for its
  element (it goes on that track) or the file is edited by hand.
- Moving a clip between elements, the order of tracks, parameters and blocks are for when
  an editor needs them.
