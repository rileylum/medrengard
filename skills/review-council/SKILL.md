---
name: review-council
description: Review a built item before Gate 2 with a council of reviewer lenses, each a fresh agent, then verify every finding (run-proven where possible) and sort them into Fix / For you / Unverified in review.md. Contract, adversarial (Codex) and gate-integrity lenses always run; security and UX when the change calls for them. Report only. Use after implement and the checks pass.
---

# Review council

Find what would fail a test, break production, lose data or secrets, or break the design's
contract, and prove it. Nothing else is a finding. You orchestrate; you never edit code.
Built from your `review-work` and `adversarial-review`, pstack's `interrogate` (run-proven),
Compound Engineering's validator, and gstack's gate-integrity checks.

## 1. Read

Read `intent.md`, `design.html` (outline, *Resolved*, *Rulings*) and, on a later round, the
previous `review.md`. Record each slice branch and its head SHA: that is what this round
reviews. The diff is the whole stack against the default branch; tag every finding with its
slice. An uncommitted change is a finding, not something to review.

The implementer's report and rulings are claims, never evidence.

## 2. Pick the lenses

Lenses live in `lenses/<name>.md`, one file each.
- Always: `contract`, `adversarial`, `gate-integrity`.
- `security` when the change touches auth, permissions, input handling, secrets or stored data,
  or triage called it a one-way door.
- `ux` when the change touches anything a user sees.

Announce the team with a one-line reason per picked lens. The user can add or drop one.

## 3. Run them

Every lens is a **fresh agent**, all started at once, each told to read its lens file and report
findings only. Each gets `intent.md` verbatim and the diff (branch names and base). The
`contract` lens also gets `design.html`; no other lens does. Carry no opinion about the work.

Claude lenses: fresh Opus-class sub-agents. `adversarial` runs on Codex, strongest model, in a
throwaway worktree, never shown the design:

```sh
git worktree add --detach <tmp>/challenge-<slug> <top slice branch>
timeout 30m codex exec -C <tmp>/challenge-<slug> -s read-only --ephemeral [-m <model>] \
  -c model_reasoning_effort=xhigh -o <item folder>/adversarial.md \
  "Read <skill dir>/lenses/adversarial.md and follow it. Base: <default branch>." \
  < /dev/null > <tmp>/codex-<slug>.log 2>&1
echo "codex exit=$? (124 = timed out)"
git worktree remove --force <tmp>/challenge-<slug>
```

Keep `< /dev/null`. Off a terminal, `codex exec` waits for extra prompt text on stdin, and a background
shell never closes it, so the run hangs with no output. Keep the log too, and never send Codex's output to
`/dev/null`. If the run times out or `adversarial.md` is missing, read the log and say so in `review.md`;
don't wait on it silently.

Alongside them, one small fresh agent rates **door** (one-way / two-way) and **blast radius**
from the diff alone. It never sees triage's call; you compare afterwards.

Every finding a lens returns must carry: `file:line` with the line quoted, a failure scenario
(input or interleaving → path through the code → what the user or data ends up in), and a
command or test that shows it, if one can exist.

## 4. Verify

- **Run-proven:** rerun each finding's command yourself. Keep it only if the output shows the
  failure and the failure matters for the intent or the contract.
- **Can't be run** (a race, an auth path, needs a service): send it to one fresh validator
  agent (Opus-class) that tries to disprove it from the code. It may reject only with cited
  evidence; lack of disproof is not confirmation. Neither proven nor disproven → *Unverified*.
- No quoted line → dropped.
- Merge duplicates. A Codex finding that matches a Claude lens's finding is stronger; Claude
  lenses agreeing with each other is not.
- Drop nits, style, naming and anything a linter would catch.

## 5. Sort and write `review.md`

In the item folder. On a later round, write `review-2.md`; never overwrite.

```markdown
# Review: <item title>
Round: <N> · Reviewed: <slice branch @ sha, one per slice> · Lenses: <picked, with reasons>
Door / blast radius (blind): <rating> · Triage said: <rating> · <match | MISMATCH>
Verdict: <clean | fix | needs you>

## Fix
<!-- Breaks the contract or fails, with an obvious remedy. Goes to an implement fix round. -->
- [slice N] <what> — `file:line` — <failure scenario> — proof: `<command>` → <output> — <lens>

## For you
<!-- Needs a decision: the design looks wrong, a risk nobody named, a bigger refactor. -->
- [slice N] <concern> — <what addressing it would cost> — <lens>

## Unverified
- [slice N] <claim> — <what was tried> — settled by: <command, machine or slice>

## Dropped
<!-- One line per lens: how many findings dropped, and why. -->
```

When in doubt between Fix and For you, it's For you: an implementer can't make design decisions.
Verdict is **clean** only when Fix and For you are both empty.

## 6. Re-review after a fix round

Always a **full, fresh** council over the whole stack, never a check of the fixes alone, and
never in the session that wrote the fixes. A finding clears only when a fresh lens has covered
its file again. Fix rounds stop at 2 (see `implement`); what's left goes to the user.

## 7. Stop

Report in five lines or fewer: verdict, counts per list, door/blast-radius match, path to
`review.md`. Don't start a fix round or the packet.

## Commit

When you stop, commit the item folder in `~/.medrengard` (a git repo of its own):
`git -C ~/.medrengard add <folder> && git -C ~/.medrengard commit -m "review-council: <slug>"`. Never push.
