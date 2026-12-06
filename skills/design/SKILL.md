---
name: design
description: Turn the request and its research into a living design document with every open choice pre-answered as a numbered proposal, then an outline of testable vertical slices. Writes design.html. Use after research for a Feature, or after grill. The user accepts or swaps proposals tersely; nothing is built here.
---

# Design

Decide how to deliver the request, grounded in the research, and get the user to agree with as
little effort as possible. Existing code beats docs, plans and instruction files.

## 1. Read

Read `intent.md`, `research.html` and any files they name, in full. If `grill` has run,
`design.html` already holds its decisions under *Resolved*: keep them, make proposals only for
what's under *Still open* or newly found, and if nothing is open go straight to the outline. If the desired result is unclear, ask before
drafting. If a choice depends on a fact research didn't establish, send one fresh sub-agent to
find it (labels `read` · `ran` · `docs`, as in research), add it to `research.html`, then go on.

## 2. Write `design.html`

One self-contained HTML file in the item's folder (inline CSS and SVG, no external assets or
scripts, readable in light and dark). Agents read and edit it too. Headings state the point, so
skimming them explains the change. Sections:

1. **Request:** link to `intent.md`, one-line summary.
2. **Current state:** what users see and can do today, cited to research.
3. **Desired end state:** what they'll see and can do after.
4. **Scope:** in, out.
5. **Proposed architecture:** how the pieces fit, with small before/after views (trees, call
   trees, contracts, diffs, inline SVG). Mark what is still a proposal.
6. **Proposals:** every choice you'd otherwise ask the user about (step 3).
7. **Resolved:** each accepted choice: what, why, why the alternatives were set aside.
8. **Patterns to follow:** existing code to copy, with path, a short excerpt, and how it's tested today;
   and any visible pattern *not* to copy.
9. **Outline:** added once nothing is open (step 4).

For a UI choice, save a small `mockup-<name>.html` beside it with real labels, and link it.
Aim for about 10 minutes to read.

## 3. Proposals (lplan style)

Don't ask questions: answer each one yourself as a proposal.
- Number them 1, 2, 3, ordered by how much of the design would change if rejected, most first.
  4–10 per round; leave later-stage choices for later rounds.
- Each has a collapsed `<details>` with the rationale, then **Alternatives:** A, B, C. Title it
  after the road not taken, e.g. "Why not a database?". Give each an anchor (`#p1`).
- In the reply, list each proposal in one line with a link to its anchor. The first time only,
  end with this table:

  | Reply | Meaning |
  |---|---|
  | `accept` | Accepts all proposals |
  | `accept, but not 4` | Accepts 1–3; 4 onwards treated as unread |
  | `3b` | Accepts 1–2, takes alternative B for 3; 4 onwards treated as unread |
  | `outline` | Accepts all and moves on to the outline |

- Let the user be terse. Start your next reply with one line saying how you read theirs, and a
  tally of what's still open.
- On pushback, assume they haven't read past that proposal; rewrite the later ones if needed.
- Move each accepted proposal to *Resolved* and rewrite the sections it affects in place, so the
  document always reads as one coherent design, never a Q&A log. Repeat until nothing is open.

## 4. Outline

Divide the work into vertical slices: small end-to-end results, each working and checkable when it
ends, ordered so each slice's checks run on what came before. Start with an overview checklist.
Per slice:
- **Result**, and why it comes next.
- **Change outline:** contracts and data shapes.
- **Owns:** the files (globs) only this slice may create or edit, tests included; and
  **Reads:** files it depends on but must not change. Two slices never own the same file.
  Globs are relative to the repo root; * stays inside one folder, ** crosses folders (e.g.
  src/**/*.ts); no braces, list each pattern on its own line. No leading ./, no trailing /
  (write dir/** for a folder), and [!…] rather than [^…]: the two guards read those differently.
- **Test seams:** the interface each test crosses, the effects injected (clock, filesystem,
  processes, network), what it asserts, and the one command that runs it. Expected values come
  from this design or worked examples, never recomputed from the code.
- **Checks:** automated (the repo's real commands) and manual (needs human judgement), kept apart.

A change to a shared interface, schema or registry gets its own slice, before the slices that use
it (or a final wire-up slice after them). Mark slices **independent** only when their Owns lists
don't overlap and no shared contract changes between them.

Before proposing a new abstraction, apply two tests: delete it in your head, and if the complexity
just vanishes it was a pass-through; and a seam is real only if it has two adapters (or will in
this design). If the change needs a new boundary rule (e.g. an import direction), say so and write
the rule's error message, phrased as how to fix it.

One slice is one stacked PR by default; if you merge tiny slices, say so. End with *Open questions*.

## 5. Stop

Show the outline's overview and the path to `design.html`. Don't start goldfish or implement.

## Commit

When you stop, commit the item folder in `~/.medrengard` (a git repo of its own):
`git -C ~/.medrengard add <folder> && git -C ~/.medrengard commit -m "design: <slug>"`. Never push.
