# 0063. In Studio a project stays open in a tab, and a panel under the screens says its problems and the trace

- Status: Accepted
- Date: 2026-12-24

## Context
Decision 0062 laid the page out for a desk in Primum Studio and left two steps: a project
open in tabs, and a panel below with the problems and the trace. Until now a project is a
screen like any other: looking at Control, or at another project, lets go of it and of
what was typed in it; its problems are in its Summary only, and what the board did is a
screen apart.

## Decision
- **In Studio a project that is looked at stays open, in a tab above the screens, until
  its tab is closed.** The tabs are there on every screen, in the order the projects were
  opened. A tab goes back to the address the project was last seen at.
- **An open project is kept as it was left**, with what was typed in it: its screen is
  kept out of sight, not made again. It still hears the board, so it is the project of
  now when it is looked at again. What only a project in sight does (asking how it stands
  on the board) stops while it is out of sight.
- **Closing a tab lets go of the project's screen**: opened again, it starts anew. Closing
  the one in sight shows the next open project, or the list of projects for the last one.
- **The open projects are of the page**: kept in memory, not on disk. They are of the
  board the screens are of, and changing board starts the page over (decision 0061).
- **Under the screens there is a panel with two things, one at a time**: the problems of
  the project in sight, with their count always shown, and what the board did. Its bar is
  always there; what it shows is put away by pressing its name again, and takes at most
  `--size-panel` of the window.
- **The trace is followed once for all that show it** (the Activity screen and the panel),
  and let go when the last one goes.
- **In a browser nothing of this is there**: a project is a screen, as before.

## Alternatives considered
- **Tabs that only remember an address**, the screen made again on each visit. Simple, and
  a tab that loses what was typed in it: the reason to have it open is gone.
- **Every open project drawn and hidden by its style.** Keeps what is typed too, with
  every project's elements in the page at once: ids twice, and the cost of all of them.
- **The open projects kept between runs.** They are of a board; which were open on which
  board is the shell's to keep, with the connections. A later step.
- **The panel also on a phone.** A phone has no room under its screen; Summary and
  Activity say the same there.
- **A problem in the panel as a link to its place.** Wanted; the place of a problem is a
  file and a pointer, and not every part can show one yet.

## Consequences
- The same project is not open twice, and two boards are not open at once: that still
  needs the screens to be given their service (decision 0061).
- A project open in a tab asks the board for itself again when the board says its
  projects changed, in sight or not: one request for each open project.
- The panel under a window narrower than 60 rem comes after the screen, at the end of
  what scrolls, not fixed under it.
