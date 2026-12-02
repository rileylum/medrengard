---
name: implement
description: Build an approved design.html slice by slice, each slice in a fresh visible child session on its own stacked branch, with progress ticked in the design's outline. Stops on any conflict with the design's contract and writes stuck.md; rules on everything else. Also runs fix rounds after review. Use after Gate 1.
---

# Implement

Build what `design.html` says, one slice at a time, and leave a record good enough for review.
Structure from HumanLayer RPI's `implement-outline`; rulings and ledger idea from Superpowers.

Three modes:
- **Lead** (`/implement <item folder>`): the attended session. Runs the slices, never writes code.
- **Slice** (`/implement <item folder> slice N`): a child session. Builds one slice.
- **Fix** (`/implement <item folder> fix <review file>`): a fix round after review.

## Lead

### 1. Read and resume

Read `intent.md`, `research.html` and `design.html` in full. If they conflict, the order is
outline > Resolved > rest of design > research > request; the user's latest word beats all.
Resume at the first slice not marked ✅. After a restart, git is the truth: check each slice's
branch and commits against the ticks.

### 2. Preflight

Before any code, check and list:
- Every check command in the outline exists and runs here.
- Slices that touch the same file or interface agree with each other.
- The current branch is not `main`/`master`, and the tree is clean.
- Every slice has an Owns list, and no two slices own the same file.

Anything wrong: write `stuck.md` (below) and stop. Nothing is built.

### 3. Run the slices

For each slice, in order, start a **fresh visible child session** in the item's repo: a herdr
tab today, the app later (the user can look in or step in). Fallback when neither is available:
a fresh sub-agent. Prompt it with `/implement <item folder> slice N` and nothing else; it reads
the documents itself.

**Guard the slice mechanically, not in prose.** Before starting a Claude child, write
`<item folder>/slice-N.owns` (the slice's Owns globs, one per line) and
`<item folder>/slice-N.settings.json`, and start the child with `claude --settings <that file>`:

```json
{"hooks": {
  "PreToolUse": [{"matcher": "Edit|Write|MultiEdit|NotebookEdit", "hooks": [{"type": "command",
    "command": "python3 ~/dev/medrengard/hooks/guard-owns.py '<item folder>/slice-N.owns'"}]}],
  "Stop": [{"hooks": [{"type": "command",
    "command": "python3 ~/dev/medrengard/hooks/check-on-stop.py '<slice check command>'"}]}]}}
```

Starting the child in herdr (use the `herdr` skill; it checks `HERDR_ENV` and the CLI is the
authority on syntax):

```sh
herdr tab create --workspace "$HERDR_WORKSPACE_ID" --cwd <repo or worktree> --label <slug>-s<N>
herdr agent start <slug>-s<N> --kind claude --pane <root pane id> -- --settings <item folder>/slice-N.settings.json
herdr agent prompt <slug>-s<N> '/implement <item folder> slice N'
herdr agent wait <slug>-s<N>        # run in the background; check the slice's outline tick after
```

Tabs open without focus by default; leave the user's focus alone and tell them the tab's label.

The first blocks edits outside the slice's files (tests, lint and boundary config included unless
the design gave them to this slice); the second won't let the child stop until its check passes,
once. A Codex child has no hooks: say so in the report, and the review council's gate-integrity
lens is the only guard.

Model: Opus-class by default, never downgraded to save usage. On a quota limit, hand the slice to
Codex and say so. The user can override harness or model at any point.

**Serial by default.** Run slices in parallel only when the design marks them independent, their
Owns lists don't overlap, and any shared contract they use was built in an earlier slice: at most
4, each in its own worktree, merged back into the stack in outline order. When in doubt, run them
one after another; a serial hand-off loses little.

When a child reports back, check its evidence yourself (rerun the slice's automated checks), then
start the next. Manual checks don't pause the run; they wait for Gate 2, unless a later slice
depends on one, in which case stop and ask.

### 4. Finish

When every slice is ✅ or a child has stopped, report: slices done, branch and head SHA per slice,
manual checks waiting, rulings made, and `stuck.md` if any. Don't open PRs and don't start review.

## Slice

1. Read `intent.md`, `research.html` and `design.html` in full (same precedence), then the files
   slice N names and the patterns it points to.
2. Branch `<item slug>/<N>-<slice name>` off the previous slice's branch (slice 1 off the default
   branch). Never work on `main`/`master`; never push.
3. Build the slice's change outline, including the tests at its **test seams**. Expected values
   come from the design, never recomputed from the code. Never edit a test to make the code pass.
   Edit only the files in the slice's Owns list; needing another file is a design change: stop and
   write `stuck.md`.
4. **The contract** is the design's behaviours, interfaces, *Resolved* decisions and test seams.
   If the code makes any of it impossible or wrong, stop and write `stuck.md`. Stopping to report
   is a successful outcome; quietly working around the design is not.
5. **Everything else is yours to decide.** Record each non-obvious call in `design.html`'s
   *Rulings* list (create it after *Outline* if missing):
   `Ruling (slice N): <what> — <why> — <cost if wrong>`. These become the packet's drift section.
6. Run the slice's automated checks. Tick a check in the outline only when you've seen it pass;
   fix failures first. Leave manual checks unticked.
7. Commit (conventional commit) once the checks pass. If an earlier slice's branch changed, carry
   the stack along with `git rebase --update-refs`.
8. Mark the slice ✅ in the outline (heading and overview item) and report to the lead in five
   lines or fewer: done or stuck, branch, SHA, checks run, rulings added.

## Fix

Input: the review's confirmed findings. One fresh child per round, given the item folder and the
review file; it fixes on the affected slice branches, reruns their checks, commits on top, and
rebases the stack. Guard it the same way, with the affected slices' Owns lists combined. Round 2 runs on a stronger model or higher effort. **At most 2 rounds.** Whatever
is left goes into `stuck.md` for the user.

## `stuck.md`

Written in the item folder; one open at a time. Then stop and hold for the user; keep the branches
and worktrees.

```markdown
# Stuck: <item title>
Stopped at: <preflight | slice N | fix round N> · Branch: <branch> · SHA: <sha>

## Expected
<what the design says>
## Found
<what the code or checks actually show, with file:line or command output>
## Why it matters
## Tried
## Best guess
## Options
- Retry with a hint: <the hint you'd want>
- Re-scope: <what to cut or change in the design>
- Switch lane / Switch harness or model / Drop
```

## Commit

When you stop, commit the item folder in `~/.medrengard` (a git repo of its own):
`git -C ~/.medrengard add <folder> && git -C ~/.medrengard commit -m "implement: <slug>"`. Never push.
