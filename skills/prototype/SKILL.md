---
name: prototype
description: Answer an open question with throwaway code. Judged questions (look, shape, feel) get about 3 structurally different variants behind a switcher for the user to try; measured questions (feasible, fast, correct) get a harness whose numbers decide. Writes prototype.html, keeps the prototype/<slug> branch unmerged. Use for the Prototype lane, or when a design names a risk it can't settle on paper.
---

# Prototype

Answer a question with code cheap enough to delete. `prototype.html` is the deliverable; it
outlives the code. Adapted from the user's own `prototype` skill.

A **spike** is off-architecture and disposable: no tests, no error handling beyond what makes it
run, no abstractions, no persistence unless persistence is the question. A spike that needs tests
has become real work; stop and say so.

## 1. Frame

Read `intent.md`. Write the framing at the top of `prototype.html` and show it to the user
before any code:

- **The question**, in one sentence. Required.
- **The options:** the variants or rivals, each in a phrase, and the axis each one owns. Options
  that differ only cosmetically are one option written twice.
- **What settles it:** the measurement and its threshold, or what the user will look at.
  Name it now; evidence named after the build gets fitted to the result. For an exploratory
  round ("I just want to see something"), say so: the user looking is the evidence.
- **Optional, only if the user has them:** a kill criterion (the result that would drop the
  idea) and a timebox. Ask once in the framing; don't push. Over the timebox is a flag, never a
  stop.

Pick the branch by the evidence, not the subject:
- **Judged:** the user decides by looking. Default 3 variants (2–5). Read [`JUDGE.md`](JUDGE.md).
- **Measured:** numbers decide. Default 1 build; 2–4 rivals only when the question is "which of
  these approaches". Read [`MEASURE.md`](MEASURE.md).

The user can veto or change any option's axis before building.

## 2. Build

One throwaway worktree on branch `prototype/<slug>` off the default branch. Judged variants
mount inside the real app behind `?variant=` (see JUDGE); use a standalone HTML file when there
is no app yet or the question is a state model.

One fresh builder per option, all started at once, each given the question, what settles it,
its own option and axis, and its own files, **and nothing about its siblings**. Spread them
across harnesses where possible (e.g. A Claude, B Codex, C another), each on its strongest model;
Claude builders and the lead are Opus-class. Each touches only its own files; the lead wires the
switcher. Start a Codex builder in a herdr tab, or with
`timeout <limit> codex exec … < /dev/null > <log> 2>&1`: off a terminal, `codex exec` waits for stdin,
and a background shell never closes it, so the builder would hang without saying so.

## 3. Gather the evidence

Follow the branch file. **Judged:** give the user the URL, the variant keys and each variant's
one-line brief, then stop and let them look. **No recommendation from you.** A composite
("header from B, sidebar from C") is a good verdict. **Measured:** every option carries its
numbers; the threshold (or kill criterion, if set) decides.

## 4. Write `prototype.html`

Self-contained HTML in the item folder (inline CSS, light and dark). Write it to survive
deleting the code: quote anything worth keeping inline.

1. **Framing:** question, options and axes, what settles it, kill criterion and timebox if set.
2. **Verdict:** first, in a few sentences (or "exploratory: what it sparked").
3. **Options and evidence:** one section per option, winner first, each with adopted or
   rejected and why. A screenshot per judged variant (saved beside the file); numbers in tables.
   Report a rejected option as fully as the winner: it's why nobody reopens it.
4. **Lift:** the code worth keeping, inline (tokens, the pure module, the signature).
5. **Traps:** what bit and will bite again.
6. **Note:** "The prototype's effort is not an estimate of the real build."
7. **Branch:** `prototype/<slug>` @ SHA. Never merged.

A later round appends *Round 2* to the same file.

## 5. Outcome

The user decides:
- **Discard:** verdict recorded, `intent.md` gets `Status: done`. Remove the worktree; keep the
  branch.
- **Promote:** a new Feature item; its `intent.md` links `prototype.html` and the branch. It is
  rebuilt from a clean base; the prototype is never merged.
- **Another round:** same item, back to step 1 with what the user said.

Report the path to `prototype.html` and stop.

## Commit

When you stop, commit the item folder in `~/.medrengard` (a git repo of its own):
`git -C ~/.medrengard add <folder> && git -C ~/.medrengard commit -m "prototype: <slug>"`. Never push.
