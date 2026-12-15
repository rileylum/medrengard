---
name: research
description: Establish the facts about what exists before anything is decided. Drafts research questions for the user to adjust, sends each to a fresh read-only sub-agent that never sees the request, and writes research.html with every fact cited and labelled read, ran, docs or you. Use after clarify and triage for a Feature, or to answer a Question-lane question about the code or the tools in use. Never recommends or designs.
---

# Research

Find out what is true *today*: in the code, in the installed dependencies, and in what they
actually do. Decisions belong to design. Existing code beats docs, plans and instruction files.

## 1. Questions

Read the item's `intent.md`. If it's a Question-lane item about the outside world (surveys,
"what's out there", comparing tools), hand it to the `deep-research` skill unchanged, with its
report saved in the item's folder, and stop.

Otherwise draft 2–7 research questions:
- Descriptive: about what exists, never about what should be. Leave the goal and any
  solution out of them; a question that only makes sense with the goal attached is badly written.
- Tagged **codebase** or **external** (a library, API or tool the project uses).
- Each answerable on its own.
- For codebase work, always include one **standing question**: "What is the repo's single check
  command (and an affected-only variant), which boundary or architecture checks exist and what
  they forbid, and which existing pattern is the one to copy (and which visible one must not be)?"
- When the item needs a capability (parsing, mutation testing, retries, diffing…), always include a
  second **standing question**, naming the capability but not the goal: "What already provides
  <capability> here: the installed dependencies (each direct one's commands and subcommands, from
  `--help`), the language's and runtime's standard library, and the platform's built-in commands?
  Name each with its version and the command or API." A missed built-in is a design built twice.

Show them and wait. The user adjusts them. If a question mixes a code fact with an
outside-world survey, say so and suggest splitting.

## 2. Researchers

Spawn one fresh sub-agent per approved question, all in parallel, on a Sonnet-class model
(Claude Code: Agent tool, `model: sonnet`; Codex: a sub-agent or `codex exec` with the equivalent,
run as `timeout 30m codex exec … < /dev/null > <log> 2>&1`, because off a terminal it waits on stdin
and hangs silently).
**Never give them `intent.md` or the request.** Brief each with only:

> Answer this question about the system as it exists today: <question> (<tag>).
> Facts only: no advice, no critique, no improvements. Cite every fact and label it:
> `read` (file:line), `ran` (command + short output), or `docs` (URL + version).
> External: check the installed version first (lockfile, node_modules, vendored source),
> then official docs for that version.
> You may run existing commands that change nothing (tests, type check, --help, dry runs).
> To settle one yes/no fact you may write a probe of a few dozen lines in <work folder>/probes/,
> using only what's installed. Never write to the repo, install anything or touch anything outside.
> If answering needs comparing options or trying a design, stop and say so.
> Return: a heading that states the answer as a fact, up to ~10 cited bullets, the tests that
> cover it (read or ran), and anything you could not establish.

## 3. Verify and write

Spot-check the cited lines yourself. Settle conflicts against the live code. Then write
`research.html` in the item's folder: one self-contained HTML file (inline CSS, no external
assets, readable in light and dark), which agents read and edit as well. Structure:

- **Header:** title, link to `intent.md`, the approved questions.
- **One section per question:** a heading stating the answer as a fact; cited bullets, each
  `<fact> — <file:line | command → output | url@version>` with a visible label
  (read · ran · docs · you); the covering tests, read or ran.
- **Worth knowing:** facts nobody asked for that could change the request, e.g. it's already half-built.
- **Not established:** what couldn't be answered, and why.

About 10 bullets per question; readable in about 5 minutes. Diagrams only where they show a flow.

**Question lane:** put an **Answer** section at the top. If the question asks for a judgement,
give the options with their evidence, then the agent's lean last, under its own heading.

## 4. Stop

Show one screen: the headings, *Worth knowing* and *Not established*. Ask "anything wrong or
missing?" and stop; don't start design.
- A fact the user says is wrong: re-run that question in a fresh sub-agent with their
  correction as a hint, and update it.
- Something only the user knows: add it, labelled `(you)`.
- If *Worth knowing* changes the request, say so plainly. Going back to clarify or shape is the user's call.

## Commit

When you stop, commit the item folder in `~/.medrengard` (a git repo of its own):
`git -C ~/.medrengard add <folder> && git -C ~/.medrengard commit -m "research: <slug>"`. Never push.
