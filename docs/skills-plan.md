# Skills plan

The skills that carry work through the flow on the
[Medrengard flow board](https://claude.ai/artifact/4udtrBDmrACuANtUaxGF7E), built before the app so the
app can be built with them. Each one is worked through on its own, choices first, before anything is
written.

## What we're building

| # | Skill | Stage on the board | One line |
|---|---|---|---|
| 1 | `clarify` | 0 · Clarify, before triage, every lane | Firm up your request so the next step acts on the right thing |
| 1b | `shape` | Intake: produces inbox items, upstream of clarify | Turn a vague idea, notes or existing issues into several scoped items, then offer `clarify` |
| 2 | `research` | 2 · Research, and the Question lane | Draft research questions for you to adjust, then document what exists, with evidence and no opinions |
| 3 | `design` | 3 · Design + outline | The decisions, then vertical slices with how each is verified |
| 4 | `goldfish` | 4 · Goldfish check | A fresh agent reads only the design and says what would block it |
| 5 | `prototype` | Prototype lane | Answer a question with throwaway variants, then a verdict |
| 6 | `implement` | 6 · Implement | One slice per fresh session; stop when code and outline disagree |
| 7 | `review-council` | 8 · Review council | Separate lens reviewers, then one orchestrator verifies and rates |
| 8 | `review-packet` | 9 · Gate 2 | The one-screen packet and a diff ordered for the reader |

**Not building now:** `flow` and `triage`. You triage by hand for now.

**Published skills we lean on, unchanged, when a stage calls for them:** Matt Pocock's `tdd` (inside
`implement`), `diagnosing-bugs` (Bug lane) and `retro`.

## Principles for all of them

- **Light.** A skill is short instructions plus small templates; under about 60 lines unless a reason
  is written down. Borrow from a published skill before writing our own.
- **Self-contained.** With no `flow` skill, each skill says what it reads, what it writes and when it
  stops. No skill assumes another has run.
- **Shared conventions, repeated where needed** rather than kept in a separate skill:
  - Your original request travels word for word (`intent.md`).
  - At a decision you see the options and make your call before the agent's lean.
  - When stuck, stop and write a stuck report: what was tried, the evidence, a best guess, the options.
  - Existing code beats plans and instruction files.
- **Harness-neutral.** Plain markdown skills that work in Claude Code and Codex. Defaults name a
  harness and model, and you can always override them.

## Decisions to make before the first skill

1. **Where work files live.** **Settled (2026-12-02).**
   - `~/.medrengard/work/<project>/<slug>/`, outside the repo, so every worktree and child session
     sees one folder by absolute path and work notes never land in diffs. Needs one setup line per
     harness: Claude `permissions.additionalDirectories`, Codex `--add-dir` / `writable_roots`.
   - `~/.medrengard` is its own git repo; each skill commits the folder it wrote when it stops
     (`<skill>: <slug>`), never pushed.
   - `<project>` = repo folder name, `_general` for no repo; a change spanning two repos is two
     linked items. `<slug>` = short kebab-case, `-2` if taken, no date.
   - Ideas stay in `~/.medrengard/ideas/<slug>/`. Done items stay put with `Status: done`.
   - Item folder holds only documents (intent, research, probes, design, mockups, goldfish, stuck,
     review, adversarial, packet, pr bodies, prototype, screenshots); code lives on branches.
2. **Where the skills live.** **Done (2026-12-02).**
   - `~/dev/medrengard/skills/<name>/`, symlinked into `~/.claude/skills/` (Claude Code) and
     `~/.agents/skills/` (Codex), one copy for every harness.
   - `~/.medrengard/` created as its own git repo (`work/`, `ideas/`). Writable without prompts:
     Claude `permissions.additionalDirectories`, Codex `[sandbox_workspace_write] writable_roots`
     (backups of both configs saved as `*.bak-20261202`).
3. **How we test each skill.**
   - Proposal: use each one on the MVP's own work as soon as it exists.
   - Each skill gets a short "tried on" note: what happened, and what you corrected.

## Per skill: what it is, what it borrows, the choices to talk through

### 1. `clarify`

**Settled (2026-12-01).**

- **What it is.** It only firms up your original input. It makes no product or design decisions,
  since those go to `design` after research, as in RPI's design discussion.
- **Where it sits.** Before triage, for every lane: intake → clarify → triage. Triage needs a clear
  input to pick a lane and estimate door and blast radius. Later the front door runs it at intake.
- **The "enough to start" checklist moves here from triage.** If the lane is known or obvious,
  clarify uses that lane's row. Otherwise it asks the generic three: which reading you mean, the goal
  behind the ask, and any hard constraints you already hold.

| Lane | Enough to start |
|---|---|
| Feature | the problem, and what done looks like |
| Bug | what's wrong, and how to see it |
| Standard | the recipe, parameters, target |
| Prototype | the question (kill criterion and timebox optional) |
| Question | the question |

- **How it asks.**
  - 0–3 questions, all at once.
  - Often none: when the request is clear, it says so and records its assumptions.
  - No recommended answers, because these are about what *you* meant. It may say which reading it
    would assume if you don't answer.
- **Reads** your request. **Writes** `intent.md`: your words verbatim, then your answers and any
  assumptions underneath, never replacing them.
- **Doesn't** look things up beyond a quick glance, decide how, or write research questions. Research
  writes its own research questions, and you review them there.
- **Base.** Our own skill, about 30 lines. Not `grilling`, which is a full design interview.

- **`intent.md`:** header line (lane, status, source), then *Request* (verbatim), *Answers*,
  *Assumptions*, and *Open questions* (unattended only).
- **"About 3 questions" is a guide,** and needing more suggests splitting.
- **Modes:** one item (interactive, also used when creating an issue) and unattended (writes open
  questions, sets `Status: needs you`, stops).
- **Draft:** `skills/clarify/SKILL.md`.

### 1b. `shape`

**Settled (2026-12-01).** Split out of `clarify` so that `clarify` stays slim.

- **Input:** a vague idea, notes, or existing items. **Writes** `~/.medrengard/ideas/<slug>/idea.md`
  (verbatim) and one `intent.md` per item with `Status: inbox`.
- **Process:** a brief talk-through (what and why only), with the agent's own ideas kept in a
  separate list that you accept one by one. It proposes items split by outcome; you confirm them.
- **Existing items:** it may propose merge, re-scope or drop. Originals are never edited beyond
  their status line, and only after you confirm.
- **Ends** by offering, with no lean, to clarify now (one batch of questions) or later.
- **Named `shape`,** not `brainstorm`, to avoid confusion with Superpowers' `brainstorming`.
- **Draft:** `skills/shape/SKILL.md`.

### 2. `research`

**Settled (2026-12-01).**

- **Questions first.** It drafts 2–7 descriptive questions, each tagged *codebase* or *external*,
  and you adjust them. A question mixing a code fact with an outside-world survey is split.
- **Researchers never see your request.** The research session reads it to write the questions;
  that's all.
- **One fresh Sonnet-class sub-agent per question,** in parallel, with the equivalent model on
  other providers. It is never done inline, since that would break the hiding.
- **External facts** are checked against the installed version first, then the official docs for
  that version.
- **It may run things:** existing commands that change nothing, plus throwaway probes of a few dozen
  lines in `<work folder>/probes/`, one fact each. Comparing options is Prototype-lane work.
- **Every fact is labelled** `read`, `ran`, `docs` or `(you)`.
- **`research.md`:** headings state facts, with about 10 cited bullets per question, tests read or
  ran, *Worth knowing* and *Not established*. Readable in about 5 minutes.
- **It ends with a one-screen stop:** the headings, *Worth knowing* and *Not established*. A fact
  you say is wrong is re-run in a fresh sub-agent; something only you know is added as `(you)`.
- **Question lane:** code and tool questions add an *Answer* section at the top, with judgement
  questions giving options and evidence first and the agent's lean last. Outside-world questions go
  to `deep-research` unchanged.
- **Draft:** `skills/research/SKILL.md`.

### 3. `design`

**Settled (2026-12-01).** It follows HumanLayer's design discussion, with lplan's proposals for the
questions.

- **Reads** `intent.md` and `research.html`, filling fact gaps with a sub-agent before deciding.
  **Writes** `design.html`, a living document rewritten in place:
  - request, current state, desired end state and scope;
  - proposed architecture;
  - proposals and resolved decisions;
  - patterns to follow;
  - the outline.
- **Questions arrive pre-answered (lplan).**
  - They are numbered, ordered by impact if rejected, 4–10 per round.
  - Each has its rationale and lettered alternatives folded away.
  - You reply tersely: `accept`, `3b`, `accept, but not 4`.
  - **Why:** you usually agree anyway; the job is checking correctness, and question volume causes
    approval fatigue. "Your call before the lean" is kept for triage, the gates and `grill`.
- **The outline is in the same file,** added once nothing is open. Each vertical slice holds its
  result, a change outline, test seams (expected values from the design) and checks (automated
  apart from manual). One slice = one stacked PR by default.
- **Length:** about 10 minutes to read. UI choices get a small mockup beside the document.
- **No council-of-models step.** Possibly an experiment later.
- **To revisit:** general codebase and architecture guidance, for medrengard and for projects built
  with it, may refine the outline and test-seam guidance.
- **Draft:** `skills/design/SKILL.md`.

### 3b. `grill`

**Settled (2026-12-01).** An optional lead-in, invoked by hand for critical or wide-open pieces,
after research and before `design`. It is close to Pocock's `grilling`.

- **The whole design tree,** product and technical. Trivia is left to `design`.
- **Batches the frontier** in dependency order by default, each question with a recommended answer
  ("yes" accepts). You can switch to one at a time.
- **Wide-open work** starts with 2–3 sketched approaches.
- **Fact gaps** go to a sub-agent, never to you.
- **"Enough"** stops it, and the rest go to `design` as proposals.
- **Output:** it starts `design.html` with Request, Resolved (each entry: decided, why, alternatives,
  recommendation taken or changed) and Still open. `design` runs next, ideally in a fresh session,
  and proposes only what's still open.
- **Draft:** `skills/grill/SKILL.md`.

### 4. `goldfish`

**Settled (2026-12-01).**

- **What the fresh agent sees:** only `design.html` and the repo, read-only. It never sees
  `intent.md`, research or the conversation.
- **Who runs it:** another family, on its strongest model. The default is Codex: `codex exec -s read-only --ephemeral`,
  with `design.html` on stdin, writing `goldfish.html` via `-o`. When Codex wrote the design, a
  fresh Claude sub-agent runs it instead.
- **`goldfish.html` has four sections:** paraphrase (slice by slice), blockers, guesses, code
  mismatches (cited). No style comments.
- **The session that ran it** compares the paraphrase with the design and adds *Differences from the
  design*.
- **Findings go back to `design`.** Wording is fixed in place; decision changes come to you as
  proposals; guesses are answered or listed for you.
- **Runs:** one pass, re-run once only if the fixes were substantial. Two at most, then Gate 1.
- **Draft:** `skills/goldfish/SKILL.md`.

### 5. `prototype`

**Settled (2026-12-02).** Drafted at `skills/prototype/SKILL.md` + `JUDGE.md` + `MEASURE.md`
(adapted from the user's safecom `prototype` skill).

- **Framing first:** question (required), options with named axes, what settles it (named before
  building; "exploratory" is allowed). **Kill criterion and timebox are optional**: sometimes the
  user just wants to see something. Over the timebox is a flag, never a stop. Clarify's Prototype
  row changed to match.
- **Judged vs measured** by the evidence. Judged: 3 structurally different variants (2–5),
  tokens for parameters, in the real app behind `?variant=` with a switcher (standalone HTML when
  no app). Measured: 1 build, 2–4 rivals only for "which approach"; headless seeded harness + oracle.
- **Builders:** one fresh, blind builder per option, spread across harnesses; one throwaway
  worktree on `prototype/<slug>`.
- **No agent recommendation** on judged rounds; composites are fine.
- **Output:** `prototype.html` (framing, verdict, options and evidence with screenshots, lift,
  traps, "not an estimate", branch). Rounds append.
- **Outcomes:** discard (keep branch), promote (new Feature, clean base, never merged), another round.
- **No Lavish for now.**

### 6. `implement`

**Settled (2026-12-02).** Drafted at `skills/implement/SKILL.md`.

- **Approach:** HumanLayer RPI's `implement-outline`. No `tdd` or `lazy` skill (not convinced they
  make better code); tests come from the design's test seams, expected values from the design.
- **Modes:** lead (attended session, runs slices, writes no code), slice (one child session per
  slice), fix (a round after review).
- **Who builds:** a fresh *visible* child session per slice (level 2: herdr tab now, the app later);
  fresh sub-agent as fallback. Opus-class, never downgraded to save usage; Codex on quota.
- **Preflight** before any code: check commands exist and run, slices sharing files/interfaces
  agree, not on main, clean tree. Goldfish already covered "is it understandable".
- **Contract vs rulings:** conflict with behaviours, interfaces, Resolved decisions or test seams
  means stop and write `stuck.md`. Everything else the builder decides and records
  `Ruling: what — why — cost if wrong` in `design.html` (feeds the packet's drift section).
- **Branches:** stacked, one per slice, committed when checks pass, `git rebase --update-refs`;
  never main, never pushed; PRs come later.
- **Progress:** ticked in `design.html`'s outline (seen evidence only), ✅ per slice; git is the
  truth after a restart.
- **Manual checks** don't pause; they wait for Gate 2 unless a later slice depends on one.
- **Parallel:** serial by default; at most 4 when the design marks slices independent, each in its
  own worktree.
- **Fix rounds:** 2 after review, the 2nd stronger, then `stuck.md`. Replaces "max 3 rounds".
- **Stuck report:** `stuck.md` (markdown: nothing rich to show): where, Expected / Found / Why it
  matters, tried, best guess, options.

### 7. `review-council`

**Settled (2026-12-02).** Drafted at `skills/review-council/SKILL.md` + `lenses/*.md`.

- **Lenses:** contract, adversarial (Codex), gate-integrity always; security and UX picked per
  change. Orchestrator announces the team with reasons; user can add/drop. Each lens is a fresh
  agent; Opus-class, Codex strongest for adversarial (throwaway worktree, blind to the design).
- **Inputs:** every lens gets `intent.md` verbatim + the diff; only contract gets `design.html`.
  Implementer's report and rulings are claims, not evidence.
- **Verified:** run-proven where possible (orchestrator reruns the command, pstack); otherwise a
  fresh validator may reject only with cited evidence; neither → Unverified. No quoted line →
  dropped. Cross-family agreement strengthens; same-family agreement doesn't.
- **Sorting:** your three lists, Fix / For you / Unverified; bar = fails a test, breaks
  production, loses data or secrets, or breaks the contract. Nits dropped.
- **Blind door/blast-radius re-check** runs inside the council; mismatch flagged for the packet.
- **Scope:** whole stack, findings tagged by slice. Re-review after a fix round is full and
  fresh (gstack: diff-only re-check caught 0 of 8 real faults); a finding clears only when a fresh
  lens covers its file.
- **Retro:** Gate 2 catches go into the missing lens's *Missed before* list. Pruning later.
- **Output:** `review.md` (`review-2.md` for round 2); read by implement's fix round and the packet.

### 8. `review-packet`

**Settled (2026-12-02).** Drafted at `skills/review-packet/SKILL.md`.

- **Output:** `packet.html` is what the user reads (folded hunks, read/skim/skip, structure
  views); `pr-<N>.md` per slice is a short markdown cut made in the same pass, so they don't drift.
- **One packet per stack,** a part per slice.
- **Order:** intent verbatim → how the diff achieves it (visual-pr: one sentence, 1–3 notes,
  change outline) → door/blast radius (triage vs blind re-check) → drift (rulings) → evidence
  (checks with output, manual unticked, unverified) → findings → diff. No merge recommendation:
  the user calls Gate 2 first.
- **Diff:** risk order by a fixed rule (core/contracts/data/auth first, tests beside code, wiring
  condensed, mechanical summarised); read/skim/skip with backed reasons; generated/moved folded;
  gate-integrity hunks and changed assertions always open; hunks inserted from `git diff`, never
  retyped. Over ~400 read lines → warning, not a gate.
- **Faithfulness:** fresh sub-agent checks every claim against the diff (Gong MSR'26: unimplemented
  claims are the top mismatch, 28% vs 80% acceptance); unbacked claims cut.
- **PRs:** only on the user's word after Gate 2: push the stack, draft stacked PRs. Never merge.
- **Who:** a fresh Opus-class session, never the implementer's or council's.

## Suggested order

Follow the flow:

1. `clarify`
2. `research`
3. `design`
4. `goldfish`
5. `implement`
6. `review-council`
7. `review-packet`
8. `prototype`, last, since it's its own lane

From `design` onwards, each new skill can be tried on the MVP's real work.
