# 0054. Sections are ruled boxes with a band, and what they hold are rows of one line

- Status: Accepted
- Date: 2026-12-11

## Context
With the six parts of a project done (phase 5), a page of the web UI read as one grey
column: a section's name was a small label like any other, a button that opened a form
looked like a line of text, a form that was open ran into the rows around it, and each
thing took several lines. Three styles were drawn on the same six screens: this one, which
keeps the Plano brand (decision 0036); one of rounded cards on grey; and a denser one of
table rows under the touch size.

## Decision
- **A section is a box**: a 1 px rule of ink around it, and its name on a band of ink across
  the top. What a section is split in (the variables and the constants of a file) has a
  band of its own, in the paper's grey.
- **What a section holds are rows of one line**, 44 px, with a rule between them: the name
  in the UI face, and what is said of it after it in small mono, under the name when it
  does not fit beside it.
- **A row that opens says so**: a chevron at its end, and open, the pale blue tint between
  two rules of signal blue, form included.
- **Nothing pressed looks like text**: what saves a form is the solid blue block; what
  deletes has its rule and its word in the danger color, with an icon; the row that makes a
  new thing is in signal blue with a plus.
- **Forms are compact**: fields and buttons are 44 px (the touch size, not 48), labels are
  the smallest size, and fields that hold a number go two to a line.
- **It is the style of every screen**, not of the project's page alone: Control, Activity
  and the board's settings have the same sections and rows.
- **It is written in CSS on the markup there was**, with the tokens there are: no new color
  or size. The brandbook page is brought in line apart.

## Alternatives considered
- **Rounded cards on a grey ground, soft filled buttons**: friendlier, and another brand:
  radius 0 and rules instead of fills are what Plano is.
- **Rows of 40 px in mono with alternate grounds**: the densest, under the 44 px a finger
  needs, and it made the new-thing action an underlined link again.
- **Mark by hand which fields share a line**: exact, and every form would have to say it;
  a number is what is short, and CSS can tell.

## Consequences
- About three times as many things fit a phone's screen, closed.
- The blue block is no longer one a screen: each open form has one. An open form is one
  at a time in practice, and it is the action its form is for.
- `design/brandbook.es.html` still draws sections as labels over rules: to be synced.
- Two number fields share a line only when they follow each other; an odd one leaves the
  half beside it empty.
