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
  `aria-controls`, and no tooltip. Its name is one word ("Information"), since it is read
  with the name of the field or the section it is in; what it is about is its description.
- **The bubble is as wide as the form or the section it is in**, not anchored to the icon:
  on a narrow screen a bubble beside its icon is cut by the edge or is a column of three
  words. It is drawn in the Plano style: a block of ink, no radius, no shadow.
- **The icon is a button with a name** ("About Priority"), described by the bubble while it
  is shown, and its target is the touch size though it is drawn small.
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
- A new help text is written as an `InfoHint`, not as a grey line.
