# 0062. In Studio the screens are named in the bar, with panic, and the projects of the board are beside them

- Status: Accepted
- Date: 2026-12-22

## Context
Primum Studio shows the web UI of a phone in a window of a computer: a column of 560 px,
the screens' names at the bottom, the panic button on the Control screen, and the list of
boards beside it (decisions 0060, 0061). Decision 0058 asks for what a database client
gives: the boards on one side, a project a step away, and the work in the room that is
left. Open: what of the page changes in Studio, and what stays the phone's.

## Decision
- **The page is laid out for a desk only in Studio**, where it finds the shell. In a
  browser, wide or narrow, it is the page of a phone, as before.
- **The bar holds the screens by name**, in a line, in place of the tabs at the bottom:
  the same four, the same component.
- **The panic button is in the bar, on every screen**, in the size of a desk and never
  disabled. The Control screen shows no second one in Studio: one button, always in the
  same place.
- **The side holds the boards and, under them, the projects of the board the screens are
  of**, each a link to it, the one open marked. Giving a project file, and what is said of
  each project, stay in the Projects screen.
- **The bar stays at the top of the window at every width**, as no part of what scrolls:
  the only panic button is never scrolled away, and what takes the focus is never under it.
- **On a window as wide as a desk the side stays in place too, and the screen scrolls
  under the bar and beside it.** A screen is at most twice as wide as on a phone, so that a form is
  still read as one. On a narrower window the side goes above the screens, as it did.
- **Nothing else of a screen changes yet**: its sections, rows and forms are the phone's,
  in the touch sizes of the brandbook.

## Alternatives considered
- **The desk layout by the width of the window, also in a browser.** A board's page opened
  on a laptop would gain it, without boards or a shell to keep them: half of it, and a
  second layout to keep for a page that is used from phones.
- **A second panic button kept on Control.** Two buttons for one thing, in two sizes; the
  rule is that it is always within reach, and the bar is.
- **The projects as a tree with their files.** What a database client does; it needs the
  project read for each board shown and the explorer rewritten for a side. A later step.
- **The sizes of a desk (28 to 36 px controls, rows of 40) at once.** Every screen sets its
  sizes from the touch tokens; changing them is a pass over all of them, apart.

## Consequences
- A project open in tabs, a panel below with the problems and the trace, and the sizes of
  a desk are the next steps; several boards open at once still needs the screens to be
  given their service (decision 0061).
- Studio hides the panic button of the Control screen by its style: a Studio without the
  bar's button would have none, which a test of the app guards.
- A window narrower than 60 rem is Studio with the phone's width of screen.
