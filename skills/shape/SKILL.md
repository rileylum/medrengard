---
name: shape
description: Turn a vague idea, a pile of notes, or a set of existing issues into several scoped work items. Talks the idea through briefly, proposes items split by outcome, and writes one intent.md per item. Use when the user has something too big or fuzzy to be a single item, or wants existing items merged, re-scoped or dropped. Never designs.
---

# Shape

Help the user turn rough input into a few well-scoped items. Stay on *what* and *why*;
how to build anything belongs to design, after research.

## 1. Keep the original

Save the user's input verbatim as `~/.medrengard/ideas/<slug>/idea.md`. If they point at
existing items, list their paths or links there too. Never edit the original afterwards.

## 2. Talk it through (briefly)

A few exchanges, not an interview. Look for:
- the outcome the user wants, and for whom;
- what's in, what's out, what's missing;
- pieces that are really separate things.

You may add ideas of your own. Keep them in a separate list marked **From the agent**, and
only carry one forward if the user accepts it. Never blend them into the user's words.

## 3. Propose the items

One row per item, split by *outcome the user wants*, never by implementation step:

| # | Title | Scope (one line) | From (verbatim excerpt) | Lane, if obvious |
|---|---|---|---|---|

- Flag likely overlaps with existing items (look in `~/.medrengard/work/`).
- For existing items you may propose **merge**, **re-scope** or **drop**. A merged or
  re-scoped item is a new item that links the ones it replaces.
- No recommended split beyond the table itself. Wait for the user to confirm, merge, drop,
  reword or add rows.

## 4. Write the items

For each confirmed row, write `~/.medrengard/work/<project>/<slug>/intent.md`
(ask which project if it isn't clear). `<project>` is the repo's folder name, or `_general` when there is no repo; `<slug>` is short kebab-case, with `-2` added if it's taken. A change spanning two repos is one item per repo, each linking the other.

```markdown
# <title>
Lane: <lane, or not set> · Status: inbox · Source: <link to idea.md>
Scope: <the agreed line>
Replaces: <links, if any>

## Request
<the verbatim excerpt; for an accepted agent idea, write it and mark it "suggested by agent, accepted">
```

Only after the user confirms: set each replaced or dropped item's Status to
`replaced by <link>` or `dropped`. Don't touch its Request.

Append the list of resulting items to `idea.md`.

## 5. Offer clarify

Ask, without leaning either way:
- **Clarify now**: run `clarify` on every item, with all questions in one numbered batch,
  grouped by item.
- **Later**: leave them in the inbox; `clarify` runs when each becomes ready.

Then stop.

## Commit

When you stop, commit the idea folder and every item folder you wrote in `~/.medrengard` (a git repo of its own):
`git -C ~/.medrengard add <folder> && git -C ~/.medrengard commit -m "shape: <slug>"`. Never push.
