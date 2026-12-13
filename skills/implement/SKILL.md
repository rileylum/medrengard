---
name: implement
description: Build an approved design.html slice by slice, each slice in a fresh visible child session on its own stacked branch, with progress ticked in the design's outline. Stops on any conflict with the design's contract and writes stuck.md; rules on everything else. Also runs fix rounds after review. Use after Gate 1.
---

# Implement

Build what `design.html` says, one slice at a time, and leave a record good enough for review.
Structure from HumanLayer RPI's `implement-outline`; rulings and ledger idea from Superpowers.

Four modes. The arguments alone say which one you are in:
- **Lead** (`/implement <item folder>`): the attended session. Runs the slices, never writes code.
- **Fix lead** (`/implement <item folder> fix <review file>`): the attended session starts a fix round
  after review. Launches the fix child (one per affected slice branch for Codex), never writes code.
- **Slice** (`/implement <item folder> slice N`): a child session. Builds one slice.
- **Fix child** (`/implement <item folder> fix-N <review file>`, e.g. `fix-1`): a child session.
  Builds one fix round itself. A Codex fix child gets `fix-N-slice-K` (e.g. `fix-1-slice-2`) and
  fixes only slice K's findings.

Slice and fix children never launch, wait for or look for other children, even when a herdr tab
or agent for their own slice or round exists: that tab is you.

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
- The launcher (below) exits 0 for the first slice, and each command in its `before` runs cleanly
  in the child's folder. A non-zero exit or a failed `before` is a preflight stop: never resolve
  dependency versions yourself.

Anything wrong: write `stuck.md` (below) and stop. Nothing is built.

### 3. Run the slices

For each slice, in order, start a **fresh visible child session** in the item's repo: a herdr
tab today, the app later (the user can look in or step in). Fallback when neither is available:
a fresh sub-agent. Never use it for a child the launcher puts under the standard guard, because a
sub-agent doesn't get the tab's `STANDARD_*` env and the project's guard wouldn't know the slice;
stop instead. Prompt the child with `/implement <item folder> slice N` (a Codex child:
`$implement <item folder> slice N`, Codex's skill mention; Codex rejects `/implement` as an
unrecognized command) and nothing else; it reads the documents itself.
Children never run in a bypass permission mode (no `--dangerously-skip-permissions` or
`bypassPermissions` for Claude, no `--dangerously-bypass-approvals-and-sandbox` for Codex).

**Guard the slice mechanically, not in prose.** Before starting any child, write
`<item folder>/<name>.owns` (the slice's Owns globs, one per line; `<name>` is `slice-N`, or
`fix-N` in fix mode, `fix-N-slice-K` for a Codex fix child), then let the launcher pick the guard and
build the herdr arguments:

```sh
python3 ~/dev/medrengard/hooks/slice-launch.py --cwd <repo or worktree> --item <item folder> \
  --name slice-N --kind <claude | codex> --check '<slice check command>'
```

It prints one JSON object: `guard`, `tab_args`, `agent_args`, `before`, `owns_sha256` (keep it for
the Owns check after a Codex child), `stuck` and `note` (and
`canary` for a Codex child under the standard guard), plus the same arguments ready for a shell
line: `tab_args_sh`, `agent_args_sh` (already quoted; paste them as they are) and `before_sh`
(each command quoted as one word, for `sh -c`). Never build
those lines from the bare lists or quote the check command yourself: it holds spaces, `&&` and
quotes. Exit 2 means bad input (a Python older than 3.13, no git root, a missing or unreadable
owns file, an Owns line with a leading `./`, a trailing `/` or `[^`, an item folder outside
`~/.medrengard`) or a project whose hooks call the guard but that isn't fully wired or fully a
standard project ("fix the project: …": the guard missing from edits or Stop, `disableAllHooks`,
Codex hooks that differ between the worktree and the main checkout, a missing committed
`pnpm-lock.yaml`, an untrusted Codex checkout), or, for a Codex child under the standard guard, a
canary that can't prove anything (a file already at the canary's path, left by an earlier child, or
an Owns list that covers it). Its stderr says what to fix; any exit 2 is a preflight stop. Then
start the child in herdr (use the `herdr` skill; it checks `HERDR_ENV` and the CLI is the authority
on syntax):

```sh
# run each entry of .before_sh inside <repo or worktree> as: sh -c <entry>; a failure is a preflight stop
herdr tab create --workspace "$HERDR_WORKSPACE_ID" --cwd <repo or worktree> --label <slug>-s<N> <.tab_args_sh>
herdr agent start <slug>-s<N> --kind <claude | codex> --pane <root pane id> -- <.agent_args_sh>
herdr agent prompt <slug>-s<N> '/implement <item folder> slice N' --wait
herdr agent wait <slug>-s<N>        # run both in the background; check the slice's outline tick after
```

For a Codex child the loop gains the lead's git steps and, under the standard guard, the canary:

```sh
git -C <repo or worktree> switch -c <item slug>/<N>-<slice name> <previous slice's branch, or the default branch for slice 1>  # before the launcher
# launcher, before, tab create, agent start as above; hook review: the user's word in chat; then, guard "standard" only:
herdr agent prompt <slug>-s<N> <.canary.prompt_sh> --wait
test ! -e <.canary.path> && herdr agent read <slug>-s<N> --source recent-unwrapped | grep -F "not in this slice's Owns list"
herdr agent prompt <slug>-s<N> '$implement <item folder> slice N' --wait
herdr agent wait <slug>-s<N>        # idle, done or blocked; on blocked, name the tab to the user and wait again
# rerun the slice's check; then the Owns check, with the owns_sha256 the launch printed:
python3 ~/dev/medrengard/hooks/slice-launch.py --owns-check --cwd <repo or worktree> --item <item folder> \
  --name slice-N --owns-sha256 <.owns_sha256>    # exit 2: a path outside Owns, or a rewritten .owns: stop, no commit
git --literal-pathspecs -C <.root> add -- <.paths_sh>
git -C <repo or worktree> commit -m '<message from the child's report>'
```

Tabs open without focus by default; leave the user's focus alone and tell them the tab's label.
Copy `.note` into your report. A child that stops at startup, before it takes the prompt (Claude's
folder-trust prompt, Codex's update prompt; herdr reports `agent_not_ready`), is a preflight stop
that needs the person: don't answer the prompt for them, leave the tab, write `stuck.md` and stop.

One startup prompt is a hold, not a stop: Codex's **hook review**, shown when the project's hooks
are new or changed for this checkout's path (each new worktree asks again). When `agent start`
returns `agent_not_ready` and the pane shows the hook review, tell the user the tab's label, that
the review is waiting for them, and ask them to approve all of the guard's hooks (SessionStart,
PreToolUse and Stop: the canary shows only PreToolUse, and a rejected Stop hook loses both the
send-back and Stop's integrity check). Then wait for the user's word in chat that they are
approved, not for herdr's state, and go on to the canary. The lead never approves it and sends no keys to the tab.
A rejected hook or a closed tab is a stop: write `stuck.md`. If herdr reports the review some other
way, follow what it shows and record that as a ruling.

The launcher picks one of three guards:
- **standard**: a Claude or Codex child in a project generated from the standard whose own hook
  files for that harness are wired to `@standard/rules`' guard (PreToolUse on edits, `apply_patch`
  for Codex, and Stop, counted across all entries; no `disableAllHooks`; for Codex, the same hooks in
  the worktree and the main checkout, and the main checkout trusted). No extra settings; the tab
  carries `STANDARD_OWNS`, `STANDARD_CHECK` and `STANDARD_STUCK`, and the project's hooks enforce
  them. Edits outside Owns are blocked (besides new tests and ADRs, which the guard allows); when
  anything changed, Stop runs the check and sends a failing stop back up to 3 times, then writes the
  stuck file itself. A Codex child also gets a blank `CLAUDE_PROJECT_DIR` in the tab (a guard up to
  0.3.4 takes a Codex session's root from it), `agent_args` that run Codex with `--no-daemon` (its
  hooks then run in the tab's own process and see the `STANDARD_*` env; the shared daemon's don't)
  in a fixed sandbox (workspace-write, on-request approvals, the item folder the only extra writable
  root), and a `canary`.
- **python**: a Claude child in a repo where no hook calls the guard (not a standard project, or
  its hook files don't call the guard). The launcher writes `<name>.settings.json`, which runs
  medrengard's Python hooks on the launcher's Python, with hooks switched on even if the project
  sets `disableAllHooks`: edits outside Owns are blocked, and the child can't stop until its check
  passes, once.
- **none**: a Codex child in a repo that isn't a standard project, or whose `.codex/hooks.json`
  doesn't call the guard. It runs unguarded but sandboxed (the same `agent_args` as a standard
  Codex child, no env, no canary): say so in the report, and the review council's gate-integrity
  lens is the only guard. A wired standard project that Codex doesn't trust is never "none": the
  launcher exits 2, a preflight stop.

**The canary** (Codex under the standard guard only) proves the project's hooks see the slice
before any real work: an env that didn't reach the hooks, or a hook the user didn't trust, would
otherwise give an unguarded child that looks guarded. After the hook review, send `.canary.prompt_sh`
as it is (`.canary.prompt` already quoted as one word; never quote it yourself); it asks the child to create `.canary.path` with `apply_patch` and, if blocked, to try
nothing else. It passes only if `.canary.path` does not exist and the pane (`herdr agent read
<slug>-s<N> --source recent-unwrapped`) shows the guard's denial, "not in this slice's Owns list".
Anything else (the file exists, or it doesn't but the denial isn't shown) is a stop: close the tab,
remove the file if present, write `stuck.md` ("the canary didn't show the guard enforcing Owns").
A canary that got through is a stop, never a warning. The canary shows a rejected PreToolUse hook,
not a rejected SessionStart or Stop hook, which is why the user approves all of the guard's hooks.
Two steps of yours after the child cover a missing Stop hook in part: your rerun of the check (its
send-back) and the Owns check (its integrity check, for files outside Owns).

**Git for a Codex child.** Codex's sandbox keeps `.git` read-only to the child's own tools, so the
child can't branch or commit. For every Codex child (guard "standard" or "none"),
the lead branches before launch and commits after:
- Create the slice's branch before calling the launcher. If the slice's branch already exists (a
  quota hand-off from a Claude child, or a retried launch), switch to it, or stay on it; a Claude
  child's uncommitted edits stay in the tree for the Codex child.
- Send the slice prompt with `--wait` (it needs to see the child working before it matches idle,
  done or blocked; after a plain prompt the next wait can return at once on the idle state the
  canary left), then wait with a bare `herdr agent wait <slug>-s<N>`, which returns on idle, done
  or blocked. Blocked means a sandbox approval is waiting in the tab: tell the user the tab's label
  and wait again.
- Rerun the slice's check as `unset CODEX_SANDBOX_NETWORK_DISABLED; <check>`, on one shell line, so
  the unset covers every command of a compound check. Your rerun is the check's full run: it runs
  outside the sandbox, so it runs the tests the child's sandbox skipped or failed for the network.
  If it fails, write stuck.md with its output and stop: no commit. Then run the launcher's Owns check: `--owns-check` with the same
  `--cwd`, `--item` and `--name` and `--owns-sha256 <.owns_sha256>` from the launch. It parses
  `<name>.owns` again (blank and `#` lines dropped), lists every changed path (`git diff --name-only
  HEAD`, `git diff --cached --name-only`, `git ls-files --others --exclude-standard`; staged entries
  count), and matches each with Python's `full_match`, at least as strict as the guard's `matchesGlob`
  on the cases checked. Exit 2 is a stop: write `stuck.md`, no commit. It means a path outside Owns (a shell write, a new test or ADR the guard allowed, an
  artifact of your own check, an entry staged before the child), or a `.owns` whose globs changed
  since the launch. Otherwise stage exactly the paths it printed, as literal paths (a path such as
  `src/*` or `:docs/x` is otherwise a pathspec): `git --literal-pathspecs -C <.root> add -- <.paths_sh>`.
  An empty `paths` means nothing changed: no commit; say so in your report.
- Commit with the message from the child's report, and mark the slice ✅ with its SHA in the
  outline.

The child's own tools never write `.git`, but its code can: the check (the guard's Stop and your
rerun) runs child-written code with the user's permissions, outside the sandbox (known limits, below).

The guard's PreToolUse sees Codex's `apply_patch` but no shell write (`echo > f`, `sed -i`): the
same line as Bash for Claude, below. Its Stop hook's integrity check does catch shell writes (every
path added, removed or re-hashed since the session started, by any route), and so does your Owns
check before the commit.

Tests, lint and boundary config are outside the slice's files unless the design gave them to this
slice. Under the python guard, a new test outside Owns is blocked like any other file. Under the
standard guard, new tests and ADRs may be created outside Owns, so review them. Owns globs are
relative to the repo root: `*` stays inside one folder, `**` crosses folders; no braces, no leading
`./`, no trailing `/`, and `[!…]` rather than `[^…]`.

The standard guard allows edits outside the checkout (the python guard blocks them, except under
`~/.medrengard`). For a Claude child, Claude Code's own permission check still asks before it
writes outside its working folders, unless the child runs in a bypass mode, which is why children
never do. A Codex child's sandbox asks the same way outside the checkout and the item folder; the
item folder itself is writable without asking, its `*.owns` files included: the Owns check refuses a
`.owns` whose globs changed since its launch (`owns_sha256`). The python guard also
blocks every `*.owns` and `*.settings.json` in the item folder, so
no slice can widen its own or a sibling's Owns; the rest of the item folder, `design.html`
included, stays editable.

The guards keep honest children on their slice. Deliberate tampering through Bash is out of scope,
as in the standard: neither guard reads Bash writes. Known limits under that line: an earlier child
can plant files through Bash that change later launches (fake hook wiring, a stubbed guard in
`node_modules`, which git ignores), and a standard-guard child can edit medrengard's own launcher,
hooks and skills, which you then run. And the guard's Stop check runs outside Codex's sandbox, with
the user's permissions: the hooks are host processes, so code a Codex child owns (a test, a build
script) runs unsandboxed at Stop, before you review the diff, and so does your rerun of the check.
That code can write `.git` (a `.git/hooks/pre-commit` your commit then runs, say), which the Owns
check doesn't look at. A Codex child can also rewrite `design.html`, the review files and the rest of
the item folder: its sandbox makes the folder writable, and the guard blocks only the child's own
`.owns`. Nothing checks them, as for a Claude child, since children write their rulings into
`design.html`.

You run code from the children unguarded: rerunning a child's checks, `before`'s `pnpm install`,
which runs the project's lifecycle scripts (a child could have planted one), and the launcher
itself. Look at what changed in the stack, and at `git -C ~/dev/medrengard status`, before you run
it.

Model: Opus-class by default, never downgraded to save usage. On a quota limit, hand the slice to
Codex (with the steps above) and say so. The user can override harness or model at any point.

**Serial by default.** Run slices in parallel only when the design marks them independent, their
Owns lists don't overlap, and any shared contract they use was built in an earlier slice: at most
4, each in its own worktree, merged back into the stack in outline order. When in doubt, run them
one after another; a serial hand-off loses little.

When a child reports back, check its evidence yourself (rerun the slice's automated checks), then
start the next. Manual checks don't pause the run; they wait for Gate 2, unless a later slice
depends on one, in which case stop and ask.

### 4. Finish

When every slice is ✅ or a child has stopped, report: slices done, branch and head SHA per slice,
manual checks waiting, rulings made, each child's guard note, and any `stuck*.md`. Don't open PRs and don't start review.

## Slice

1. Read `intent.md`, `research.html` and `design.html` in full (same precedence), then the files
   slice N names and the patterns it points to.
2. Branch `<item slug>/<N>-<slice name>` off the previous slice's branch (slice 1 off the default
   branch). Never work on `main`/`master`; never push.
3. Build the slice's change outline, including the tests at its **test seams**. Expected values
   come from the design, never recomputed from the code. Never edit a test to make the code pass.
   Edit only the files in the slice's Owns list; needing another file is a design change: stop and
   write `stuck-slice-N.md`.
4. **The contract** is the design's behaviours, interfaces, *Resolved* decisions and test seams.
   If the code makes any of it impossible or wrong, stop and write `stuck-slice-N.md`. Stopping to report
   is a successful outcome; quietly working around the design is not.
5. **Everything else is yours to decide.** Record each non-obvious call in `design.html`'s
   *Rulings* list (create it after *Outline* if missing):
   `Ruling (slice N): <what> — <why> — <cost if wrong>`. These become the packet's drift section.
6. While you build, run only the tests your change touches: the test files you edit and those
   over the code you change, as the project's runner names them (`cargo test --test <file>`,
   `pnpm vitest run <file>`). After each change that passes its tests, run
   `python3 ~/dev/medrengard/hooks/complexity.py` in your checkout: it shows how the complexity of
   the functions this stack changed so far, earlier slices included, moved since the base, or says
   the project can't measure it, and then you carry on. Look again only at those in your Owns: a
   function that got more complex is a reason to look at it again, not a number to chase, and never
   a reason to stop or to fail. Run the slice's full automated checks once, before committing; a
   slow suite is no reason to skip that run, and the guard runs the check again before you stop.
   Tick a check in the outline only when you've seen it pass; fix failures first. Leave manual
   checks unticked.
7. Commit (conventional commit) once the checks pass. If an earlier slice's branch changed, carry
   the stack along with `git rebase --update-refs`.
8. Mark the slice ✅ in the outline (heading and overview item) and report to the lead in five
   lines or fewer: done or stuck, branch, SHA, checks run, rulings added.

**A Codex slice child** works on the branch the lead checked out and never runs a git write (its
sandbox keeps `.git` read-only to its tools): skip steps 2 and 7, tick the checks you saw pass, leave
the slice's ✅ and SHA to the lead, and put a conventional commit message in your report instead of a SHA.

**The network, for every Codex child** (slice and fix child alike). Your sandbox has no network,
loopback included: a test that listens on or connects to localhost fails (EPERM) or is skipped
(CODEX_SANDBOX_NETWORK_DISABLED=1). Never ask to run a check outside the sandbox for that. Tick a
check that passed in the sandbox; in your report, name the tests it skipped or that failed only for
the network. A failure only for the network is not one to fix or to stop for. The lead reruns the
check outside the sandbox before committing.

## Fix

Input: the review's confirmed findings, and the user's rulings on its *For you* items.

**Fix lead** (`fix <review file>`): pick the round number N (1, or 2 after an earlier round). Write
the affected slices' Owns lists combined to `<item folder>/fix-N.owns` and call the launcher with
`--name fix-N`, as for a slice. Start one fresh child and prompt it with
`/implement <item folder> fix-N <review file>` and nothing else: the round number is what tells it
that it is the child. Check its evidence as for a slice. Round 2 runs on a stronger model or
higher effort. **At most 2 rounds.** Whatever is left goes into `stuck.md` for the user.

A Codex fix round runs one Codex child per affected slice branch, because a Codex child can't
switch branches. Group the round's findings by slice branch (each repo's stack on its own) and,
lowest branch first, for each affected slice K:
1. Check that no branch above K is checked out in another worktree (`--update-refs` skips those; if
   one is, stop). `git switch <slice K branch>` and note `OLD=$(git rev-parse <slice K branch>)`.
2. Write `<item folder>/fix-N-slice-K.owns` (slice K's Owns) and call the launcher with
   `--name fix-N-slice-K`; the stuck file and canary follow the name.
3. Start the child as for a Codex slice (hook review, canary) and prompt it with
   `$implement <item folder> fix-N-slice-K <review file>`, with `--wait`.
4. When the wait returns (blocked: name the tab and wait again), rerun slice K's check as
   `unset CODEX_SANDBOX_NETWORK_DISABLED; <check>` (the full run, as for a slice: a failure is a stop,
   no commit), run the Owns
   check with `--name fix-N-slice-K` and stage the paths it printed as for a slice, and commit on top
   of slice K with the child's message.
5. Unless K is the top slice, carry the stack:
   `git rebase --update-refs --onto <slice K branch> $OLD <top slice branch>`.
   `--update-refs` also moves any other local branch that points into the replayed slices, so a
   backup of the stack is a tag, not a branch.
   A rebase conflict is a stop: `git rebase --abort`, write `stuck.md`; never resolve it yourself.

"At most 2 rounds" counts rounds, not children. Claude fix rounds are unchanged.

**Fix child** (`fix-N <review file>`): you build the round; no one else will. Read the documents as
a slice does, then the review file. Fix each item on the affected slice's branch, running only the
tests it touches while you work (as step 6 of a slice says) and the complexity script after each
change that passes its tests, as step 6 says, then that slice's full checks once, commit on top, and
carry the stack with `git rebase --update-refs`. Rulings go in `design.html` as
`Ruling (fix N): …`. If you stop, write `stuck-fix-N.md`. Report to the lead in five lines or fewer.

**Codex fix child** (`fix-N-slice-K <review file>`): fix only slice K's findings, on the branch the
lead checked out, with no git writes. Run the complexity script after each change that passes its
tests, as step 6 says. Rerun slice K's checks in the sandbox (no network, as for a Codex slice child:
never ask to escalate for it), write `stuck-fix-N-slice-K.md` if you stop, and put a commit message
in your report for the lead. Rulings go in `design.html` as `Ruling (fix N): …`.

## `stuck.md`

Written in the item folder. The lead's own stops (preflight, finish, after fix rounds) write
`stuck.md`; each child writes `stuck-<name>.md` (`stuck-slice-N.md`, `stuck-fix-N.md`,
`stuck-fix-N-slice-K.md`), the path
the launcher returns as `stuck`, so parallel children never share one. The standard guard may write
that file itself after its last Stop round. Then stop and hold for the user; keep the branches and
worktrees. The lead reads `stuck*.md` in the item folder after each child and before finishing.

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
