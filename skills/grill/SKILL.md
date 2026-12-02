---
name: grill
description: Interview the user relentlessly about every decision in a critical or wide-open piece of work, after research and before design. Asks in dependency-ordered batches with a recommended answer each, then starts design.html with every decision under Resolved. Use only when the user asks for it; otherwise design's proposals cover this.
---

# Grill

Reach a shared understanding of every decision in this piece of work, product and technical,
before design writes it up. Structure borrowed from Matt Pocock's `grilling`.

## Read

Read `intent.md` and `research.html` in full. Facts are never the user's job: if a decision
depends on something research didn't establish, send a fresh sub-agent to find it (labels
`read` · `ran` · `docs`), add it to `research.html`, and carry on with other questions meanwhile.

## The tree

Map the work as a tree of decisions. The **frontier** is every decision whose prerequisites are
settled. A question that depends on another still open belongs to a later round.

If the approach is wide open, the first question is the broad one: 2–3 distinct approaches,
each sketched in a few lines. The rest of the tree follows from the choice.

Skip pure trivia (naming, file layout); design will propose those.

## Rounds

Ask the whole frontier in one numbered batch, then wait:

> **Q1 · <title>**: <the question, the options and the evidence for each, cited to research>
> → Recommended: <answer and one-line reason>

Word each question so "yes" accepts the recommendation. The user can answer all, some, or reply
`yes` to accept every recommendation in the round. Start your next reply with one line saying
how you read theirs, then the next frontier. If they say "one at a time", switch to that.

If they say **"enough"**, stop asking: whatever is still open goes to design as proposals.

## Output

Create `design.html` in the item's folder (self-contained HTML, inline CSS, readable in light and
dark) with only:
- **Request:** link to `intent.md` and a one-line summary.
- **Resolved:** one entry per decision: what was decided, why, the alternatives set aside, and
  whether the user took the recommendation or changed it.
- **Still open:** anything left when the user said "enough".

Design fills in the rest. If `design.html` already exists, add to its *Resolved* section and
leave everything else alone.

## Done

When the frontier is empty or the user says "enough": show the list of decisions and the path to
`design.html`, and stop. Don't start design.

## Commit

When you stop, commit the item folder in `~/.medrengard` (a git repo of its own):
`git -C ~/.medrengard add <folder> && git -C ~/.medrengard commit -m "grill: <slug>"`. Never push.
