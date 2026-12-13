---
name: review-packet
description: Write the one document the user reads at Gate 2 — packet.html — from the request, the design, the review and the diff of the stacked slice branches, plus a short markdown PR body per slice. Intent verbatim, how the diff achieves it, door and blast radius, drift, evidence, findings, then the diff riskiest-first. Faithfulness checked by a fresh agent. On the user's word after Gate 2, pushes the stack and opens draft PRs. Use after review-council comes back clean or with only For-you items.
---

# Review packet

Give the user everything they need to decide at Gate 2, in one page, and nothing the code
doesn't back. Run in a fresh session: describe the diff, not what anyone remembers building.
Structure from HumanLayer's `visual-pr` and Cursor's review canvas.

Two modes: **write** (`/review-packet <item folder>`) and **open** (`/review-packet <item folder>
open`, only when the user says so at Gate 2).

## Write

### 1. Read

`intent.md`, `design.html` (outline, *Rulings*), the latest `review*.md`, and the diff of each
slice branch against the one below it (slice 1 against the default branch). Record each
branch and head SHA. If the review's verdict is **fix**, stop: the packet comes after the fix
rounds.

### 2. Write `packet.html`

Self-contained HTML in the item folder (inline CSS, no external assets, light and dark).
Headings state the point. Sections, in this order:

1. **Intent:** the request verbatim from `intent.md`, linked.
2. **How this diff achieves it:** one sentence on why, 1–3 things to note (migrations,
   compatibility, deliberate omissions, surprises), then a change outline: the smallest set of
   views that explains it (contracts, data shapes, a shallow file tree of changed
   responsibilities, call or data flow), as before/after where something existed.
3. **Door and blast radius:** triage's estimate beside the council's blind re-check; flag any
   mismatch at the top of the page.
4. **Drift from the design:** every ruling from `design.html`, and any contract finding the
   user accepted. Feature only.
5. **Evidence:** each check run, with the command and its output (folded); manual checks from
   the outline, unticked; everything under *Unverified* with what would settle it; and one line:
   lines added / moved / deleted, duplicated blocks, new import edges, tests removed or loosened.
   Complexity, base → top slice: in a clean checkout of the top slice (`git status` empty, HEAD at
   the top slice's SHA), run `python3 ~/dev/medrengard/hooks/complexity.py` and insert its output
   verbatim (escaped) in a `<pre>`: the table or, if the project can't measure it, the script's one
   line, as it prints it. Never retype it; it is advice, not a verdict. Under a table, say plainly
   that it comes from the project's own installed `check`, which git ignores and a clean `git status`
   doesn't vouch for, run with the same trust as the project's checks; and that unnamed functions
   show only when a file's count of them changes, so one can grow while the text says "no changed
   functions".
6. **Findings:** the review's *For you* items, and one line per item fixed in a fix round.
7. **The diff,** one part per slice, riskiest first (below).

**No merge recommendation.** At Gate 2 the user makes their call first.

### 3. The diff

- **Order:** core logic, contracts, data and auth first; tests next to the code they test;
  wiring condensed; mechanical changes summarised in a list.
- **Each file** is marked **read**, **skim** or **skip** with a one-line reason. Skim and skip
  must be backed (e.g. "rename only; tests unchanged and passing").
- **Folded to one line:** generated files, lockfiles, moved code (`git diff -M --color-moved`).
- **Always open:** any hunk the gate-integrity lens flagged, and any hunk that changes a test
  assertion.
- **Never retype the diff.** Insert hunks from `git diff` output through the shell (escaped for
  HTML). You write only the order, labels and notes.
- If a slice's **read** portion is over about 400 lines, say so at the top of that slice and
  suggest a split. Don't enforce it.

### 4. Check faithfulness

Send one fresh sub-agent `packet.html`, `design.html` and the branches. It checks every claim
in sections 1–6 against the diff, citing `file:line`, and checks that every behaviour in the
design's outline appears in the diff. Cut each claim it can't back; list missing behaviours
under *Findings*. Don't argue with it.

### 5. PR bodies

For each slice, write `pr-<N>.md` (markdown, GitHub renders it), cut from the packet:
the intent (verbatim, short form), why, the things to note, door and blast radius, the checks
run with results, unticked manual checks, unverified items, and the path or link to
`packet.html`. Nothing in it that isn't in the packet.

### 6. Stop

Give the path to `packet.html`, slice count, and the door/blast-radius mismatch if any. Gate 2 is
the user's; don't push, don't open PRs, don't offer a verdict.

## Open

Only when the user says so after their Gate 2 call. For each slice in order:

```sh
git push -u origin <slice branch>
gh pr create --draft --base <previous slice branch or default> --head <slice branch> \
  --title "<conventional title>" --body-file <item folder>/pr-<N>.md
```

Report the PR URLs. Never mark ready, never merge.

## Commit

When you stop, commit the item folder in `~/.medrengard` (a git repo of its own):
`git -C ~/.medrengard add <folder> && git -C ~/.medrengard commit -m "review-packet: <slug>"`. Never push.
