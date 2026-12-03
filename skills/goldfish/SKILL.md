---
name: goldfish
description: Check that design.html stands on its own before Gate 1. A fresh agent from another model family reads only the design and the repo, paraphrases what will be built, and lists blockers, guesses and code mismatches. Then this session compares the paraphrase with the design and sends findings back to design. Use after design, before the user approves it.
---

# Goldfish

Find out whether a builder with no memory of the conversation would build what was meant.
Pattern from Elephant-Goldfish (stage 6) and Superpowers' "review as the builder would".

## 1. Run the goldfish

A fresh agent, **another model family** than the one that wrote the design, on its strongest
model, read-only. It gets `design.html` and the repo; **never** `intent.md`, `research.html`
or this conversation. If the design only makes sense with those, that is a finding.

Default (Codex; the user can override harness or model):

```sh
timeout 30m codex exec -C <repo> -s read-only --ephemeral [-m <model>] \
  -o <item folder>/goldfish.html "<brief>" < <item folder>/design.html > <tmp>/codex-goldfish.log 2>&1
echo "codex exit=$? (124 = timed out)"
```

The design arrives on stdin, so stdin ends; never drop that redirect without `< /dev/null`, or
`codex exec` waits for input and hangs. If it times out or `goldfish.html` is missing, read the log.

Fallback when the design came from Codex: a fresh Claude sub-agent on the strongest model,
given only the path to `design.html`, the repo and the same brief.

The brief:

> You will build the design in <stdin> in this repository, slice by slice, with nothing else to go
> on. Don't build. Read the design and any code it refers to, then reply with one self-contained
> HTML document (inline CSS, readable in light and dark) with four sections:
> 1. **Paraphrase:** what will be built, slice by slice, in your own words.
> 2. **Blockers:** what you could not build without asking someone.
> 3. **Guesses:** what you would have to assume to keep going.
> 4. **Code mismatches:** where the design says one thing about the code and the code says
>    another; cite file:line for each. Also list any two slices marked independent whose Owns
>    lists overlap or that both change a shared contract: those are blockers.
> No style comments, no alternative designs, no praise.

## 2. Compare

You know what was meant; the goldfish doesn't. Read its paraphrase against `design.html` and add
a fifth section to `goldfish.html`, **Differences from the design**: each place the paraphrase
diverges, with the design passage that allowed it. Each one is an ambiguity in the design.

## 3. Back to design

- Wording fixes for blockers, mismatches and ambiguities: rewrite `design.html` in place.
- Anything that would change a decision: put it to the user as a proposal, lplan-style
  (numbered, recommended answer, alternatives folded), as design does.
- Guesses: answer them in the design, or list them for the user.

Re-run the goldfish once only if the fixes were substantial. Two runs at most; whatever is left
is listed for Gate 1.

## 4. Stop

Show what was found, what was fixed, and what's left, with the paths to `design.html` and
`goldfish.html`. The user approves at Gate 1. Don't start implement.

## Commit

When you stop, commit the item folder in `~/.medrengard` (a git repo of its own):
`git -C ~/.medrengard add <folder> && git -C ~/.medrengard commit -m "goldfish: <slug>"`. Never push.
