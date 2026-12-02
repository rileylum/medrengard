# Judged spikes

The user decides by looking. Reached from step 1 of [`SKILL.md`](SKILL.md) when the
question is taste, shape, or feel — "what should this look like", "does this model feel
right", "which of these reads better".

No harness settles these, so the whole branch exists to put real built options in front
of the user cheaply and side by side. Return to step 4 of `SKILL.md` once they have
chosen.

Two artifact shapes:

- **Mounted** — the options render inside the real application, switched by a URL param.
  The default for anything visual: a layout judged in a vacuum always looks fine, and only
  reveals itself against real data, real density, and the rest of the app around it.
- **Standalone** — one self-contained HTML file, no install, opened by double-click. The
  shape when the thing being judged is a state model rather than a look, or when the
  person judging it does not run the project. Buttons drive the model, the full state
  renders after every click, and guided scenarios walk the awkward cases in order. Label
  everything in domain language, and keep the model itself a pure module the page calls
  into, so the validated model lifts out intact.

## 1. Make the options disagree

Three is the working default; past five they stop being alternatives and become noise.

Options must differ **structurally** — different layout, different information hierarchy,
different primary affordance. Three tunings of one idea is wallpaper, and asking the user
to choose between them wastes the round.

Give each option's agent the axis it owns, stated positively and concretely: *this one
leads with the log*, *this one puts the tray full-bleed and floats the controls*. The
brief is what beats **distributional convergence** — without one, independent agents
reach for the same default shape and you get your three dressings.

## 2. Separate the variants from the parameters

An axis the user wants to **choose** among is a variant. An axis they want to **tweak** is
a parameter, and multiplying the two produces a combinatorial mess nobody can hold —
three layouts against three palettes is nine things to look at and no clean comparison.

So split them. Structure is the variant axis. Colour, spacing, type scale and density are
parameters: hoist them into named semantic tokens — CSS custom properties for anything
web — so any palette composes with any layout and the user flips them independently.

This pays twice. It halves what the user has to judge at once, and the token file is
already the artifact the implementer wants: a small, machine-readable, semantically named
set of values that lifts directly into the real code. Name tokens for their role, not
their value — `--surface-raised`, not `--grey-800`.

Where the project has **no** styling system yet, the winning option would settle that by
implication. Surface it as its own decision instead, and say so in `prototype.html`.

## 3. Build the switcher

Mount the options on the route that already exists, gated by a `?variant=` search param,
with the page's real data fetching left above the switch — only the rendered subtree
changes. Reach for a new throwaway route only when the thing genuinely has no page to live
inside; follow whatever routing convention the project already uses.

A small fixed bar, bottom-centre, holds the controls: previous / current label / next for
the variant, plus a control per parameter group. Cycling writes the search param through
the project's router so a variant is shareable and survives reload. Bind the arrow keys
too, and leave them alone while an input is focused. Style the bar so it is obviously not
part of the design under evaluation.

## 4. Hand it over

Give the user the URL and the variant keys, and say what each option was trying to do —
the one-line brief its agent was given. Then stop and let them look.

The useful answer is usually not one of the options. *"The header from B with the sidebar
from C"* is the real design, and the round succeeded. Take the composite as the verdict
and record the pieces it came from.

Expect a round of tweaks against the parameters before it settles. That is the branch
working: parameters exist to be moved.

## 5. Lift

`prototype.html` carries the token file inline, the structure of the winning option, and the
composite's provenance where the choice was a mix. Enough that the implementer builds it
fresh from the doc.

The option code itself does not get promoted. It was written to the spike bar — no tests,
no error handling, no abstractions — and a promoted Feature rebuilds it properly.
