# 0047. The hardware forms offer what the board knows, and refuse nothing

- Status: Accepted
- Date: 2026-12-02

## Context
Block 5.5c-3 puts the operations on boards and elements (decision 0044) on the Hardware
part of a project's page, with the profiles and manifests the board gives (decision 0045).
An operation judges the shape of an element, not its wiring: a pin two elements share, one
the board keeps for something, or an option out of its limits is a problem the project
says afterwards. What was open: what a form offers and what it keeps a person from doing,
how the options of a driver are shown, what is done with element types that have no
driver yet, and what is left when the board has not said what it knows.

## Decision
- **A section for each `.hw` file**, as in Variables (decision 0046): its boards, then its
  elements, each list ending with the form that makes a new one in that file. A project
  with no `.hw` file says so and leads to Files.
- **One form makes and changes**: an element's form with no element is the one that makes
  a new one, and so is a board's. Saved with one button, as one operation.
- **A board's model is chosen among the profiles the board has.** A model it has none of
  stays in the list as the file writes it.
- **An element's board is any board of the project**, of its file or another.
- **The types offered are the ones wired to one pin that the board has a driver for**:
  today `digital_output`, `digital_input` and `pwm_output`.
- **The pins come from the profile of the element's board**: every GPIO, or for a PWM
  output the ones with a PWM channel, each said with its GPIO and its pin of the header.
  A pin another element of that board uses, one the board keeps for something, one
  that is a signal of a bus and, for a PWM output, one whose PWM channel another PWM
  output has through its other pin say so in the list and, once chosen, under it. **None is kept
  from being chosen**: two elements may swap pins, a bus may be off, and `core` is who
  says the problem. A pin the form holds that the board does not offer for that type
  stays in the list, said as such.
- **A board of a model with no profile takes the pin as a number.**
- **The options are the ones the manifest of the type lists**, one field each, called by
  the name the manifest gives them: a list for one with `choices` or a yes or no, a
  field otherwise, with its limits (the manifest's, narrowed by the profile's) and the
  value it takes when left empty. Only an option given is sent. One that must be given
  (no default, not optional: an input's `pull`) says so under its field, and keeps a new
  element from being made, and a change that takes it away or brings another type from
  being sent. **What the file already lacks keeps nothing else from being changed**: an
  input with no `pull` is renamed and rewired, and the project goes on saying what it
  lacks.
- **A value written by hand is shown and kept as it is**, as a pin is: a choice no list
  offers stays in its list, said as such, and a number written as text stays in its
  field with a note, and goes again as it was until another is written.
- **The options are sent whole**, as `config` is replaced whole, and taken away (`clear`)
  when none is left. Options the element has that its driver does not list are kept as
  they were while the type stays, and all keep the order the file gave them, new ones
  after: options that did not change are not sent again.
- **A type that is another starts the options again**, and a PWM output loses the
  `activeLow` it had, in the same operation; the form says the options start again.
- **The web UI checks no limit and no pin.** It only sends nothing when there is no name,
  no board or no pin for a new element, or an option that must be given would be missing
  that was not before.
- **An I2C device, and any type with no driver here, is shown and can be renamed, wired
  to another board and deleted.** Its type, its bus and address and its options are not
  changed from here, and none is made: there is no I2C driver until phase 6, and one made
  now would leave the project with a problem nobody can fix on this screen.
- **While the board has not said what it knows**, what there is can be renamed, wired to
  another board and deleted; nothing is made and nothing is rewired, and the screen says
  why.
- **Deleting is asked for twice.** A board lists the elements wired to it, which would be
  left with none; an element lists the files that hold its id.

## Alternatives
- *Keep a taken or reserved pin from being chosen*: fewer mistakes, and no way to swap two
  pins or to use on purpose one the profile is cautious about; and a second judge of
  wiring, in TypeScript, next to `core`'s.
- *Names in the catalogs for each option* ("Pull resistor" for `pull`): kinder to read,
  and every new driver would need the web UI changed. An option is called as its manifest
  calls it until manifests carry their own labels.
- *The limits as `min` and `max` of the field*: the browser would stop the form with its
  own message, in its own language; the board's refusal says it with ours.
- *One form to make and another to change*: two components with the same fields.

## Consequences
- A person can save an element on a pin in use, and is told before and after.
- An option's name and the words of its choices (`pull`, `up`) are English identifiers on
  the screen, whatever the language.
- What the form offers and what the board accepts cannot differ: both come from the same
  profiles and manifests.
- A new element type with a driver and one pin appears in the forms by adding its manifest
  and its name in the catalogs; one wired another way needs its own fields.
