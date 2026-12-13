# 0056. What explains a thing is in a bubble behind an icon, and what warns is in sight

- Status: Accepted
- Date: 2026-12-11

## Context
Under many fields and section names there was a line or two that explains what the thing
is for ("While two sequences command the same element, the one with the higher number
wins"). Read once, it is room taken on every visit, on a phone where a form is already
long. The same small grey text was also used for what matters at the moment: that a name
is missing, that moving to another folder changes which variables are seen.

## Decision
- **What is always true of a thing is help**, and goes behind an information icon after
  the name of the field or the section (`InfoHint`). Pressed, or pointed at with a mouse, it
  shows the text in a bubble over what is below.
- **A press is what opens it**: a phone has no pointer to hover with, and with the
  keyboard it is Enter or Space on the icon, which Tab reaches; reaching it opens nothing.
  It closes with a second press, a press on the bubble or elsewhere, Escape, or when focus
  leaves. Pointing at it opens it only while the pointer is there, and only a mouse
  points: a finger that touches is a press, and the mouse a browser makes up after a touch
  is not listened to, or the press that closes it would leave it open.
- **It is a button that opens something**, to whoever does not see it: `aria-expanded` and
  `aria-controls`, no tooltip, and a name that says what it is about ("About Priority").
- **Its target is wider than it is drawn, for a finger only, and never over the field.**
  With a coarse pointer it is the touch size across, and reaches up into the gap above its
  line, but down only to the field under its name: about 32 px high, less than the touch
  size. A target of the whole size reached into the top of that field, where a press
  opened the bubble over it; a line as tall as the touch size for every name with help
  would give back the room the bubble saves. With a mouse the target is the icon, or
  passing over it on the way to the field would open the bubble.
- **It is beside the name, not part of it.** The icon and its bubble are outside the
  heading that names a section and outside the label of a field: the name is a
  `<label for>`, the icon comes after it, and the field has the `id`. In a heading the
  help would be read as part of the name of the section. In a label the label would be
  the icon's, since a button takes a label before the field after it does: a press on the
  name would open the bubble and not reach the field. A group is named by its text alone
  (`aria-labelledby`).
- **Its text is read out when it opens**: the bubble appears inside a polite live region,
  since the focus stays on the icon and "expanded" says nothing of what is shown.
- **The bubble is as wide as the form or the section it is in**, not anchored to the icon:
  on a narrow screen a bubble beside its icon is cut by the edge or is a column of three
  words. It is drawn in the Plano style: a block of ink, no radius, no shadow.
- **What warns stays in sight**: what is missing, what a change will do, a problem of the
  project, what happens when something is deleted, and what a screen says when it has
  nothing to list. None of it is moved into a bubble.

## Alternatives considered
- **Open the text in place, under the field.** Nothing is covered, but the form jumps and
  the room is taken again while it is read. Asked for as a bubble.
- **The `title` attribute.** Nothing on a phone, slow on a desktop, and not styled.
- **A bubble beside the icon, with an arrow.** Cut at the edge of a phone unless it is
  placed by script on every scroll and resize.

## Consequences
- A bubble covers the field under it while it is shown; a press on it puts it away.
- Text that only a bubble holds is not found by a search in the page, and is not read
  unless asked for: nothing a person must know to act may be put there.
- A new help text is written as an `InfoHint`, not as a grey line, and placed after the
  name it explains, never inside the heading or the text that names a field.
- How a screen reader says it was read from the accessibility tree of a browser, not
  heard in VoiceOver or TalkBack.
