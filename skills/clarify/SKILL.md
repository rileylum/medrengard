---
name: clarify
description: Firm up one request before any work starts, so triage and the next stage act on the right thing. Use when creating an issue or work item, or when an inbox item becomes ready for work. Asks only what the user meant; never designs.
---

# Clarify

Firm up the user's request. Settle only what would send the next step the wrong way.
Never decide how to build it: product and technical choices belong to design, after research.

## Modes

- **One item** (default): a new request, or an existing item. Interactive.
- **Unattended**: run with no one to answer (e.g. an inbox item turning ready). Never guess
  an answer to a question you would have asked: write it under *Open questions*, set
  `Status: needs you`, and stop.

## What to check

If the lane is set or obvious, check its row. Otherwise check the generic three.

| Lane | Enough to start |
|---|---|
| Feature | the problem, and what done looks like |
| Bug | what's wrong, and how to see it |
| Standard | the recipe, parameters, target |
| Prototype | the question (a kill criterion and timebox only if you have them) |
| Question | the question |
| Unknown | which reading is meant, the goal behind it, any hard constraints |

Facts are yours to find, never the user's: take a quick look (README, a grep, the issue's links)
rather than ask. Don't dig further; that is research.

## Asking

- Ask at most about 3 questions, all at once, numbered. If you need more, the request is
  probably two items: say so and suggest splitting it before going on.
- Ask only what changes which thing gets built, its lane, or where research should look.
- Give no recommended answer and no default. When the request reads two ways, list the readings
  as plain options (A, B) without picking one.
- If nothing needs asking, say so and write the file.
- One follow-up round at most, only if an answer opened a new ambiguity.

## Output: `intent.md`

Write to the item's folder (the caller gives it; else `~/.medrengard/work/<project>/<slug>/`).
`<project>` is the repo's folder name, or `_general` when there is no repo; `<slug>` is short kebab-case, with `-2` added if it's taken.

```markdown
# <short title>
Lane: <lane, or not set> · Status: <ready | needs you> · Source: <where it came from>

## Request
<the user's words, verbatim, never edited>

## Answers
1. <question> — <the user's answer, in their words where possible>

## Assumptions
- <anything taken as given without asking, so a wrong one is easy to spot>

## Open questions
<only when unattended or unanswered>
```

Omit empty sections. Show the user the file and stop. Don't start research or triage.

## Commit

When you stop, commit the item folder in `~/.medrengard` (a git repo of its own):
`git -C ~/.medrengard add <folder> && git -C ~/.medrengard commit -m "clarify: <slug>"`. Never push.
