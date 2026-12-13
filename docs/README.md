# Medrengard docs

The files in this repo are the source of truth. The board is a visual map only: if they
disagree, these docs win.

## Decision records

- [skills-plan.md](skills-plan.md): the skills, what each settled on, and why.
- [architecture.md](architecture.md): the cross-project architecture standard (23 decisions).
- [mvp-plan.md](mvp-plan.md): the meta-harness app MVP (not started).

## Code here

- `../skills/<name>/SKILL.md`: the skills, symlinked into `~/.claude/skills/` and
  `~/.agents/skills/` (Codex).
- `../hooks/`: the slice guard used by `implement`. `slice-launch.py` picks it per child: the
  standard's own guard (`@standard/rules`) for Claude and Codex children in generated projects;
  elsewhere the Python hooks `guard-owns.py` and `check-on-stop.py` for Claude, and none for Codex
  (sandboxed, unguarded). `complexity.py` shows how the complexity of the functions a change touched
  moved since the base; `implement` and `review-packet` run it, as advice only.
- `../tests/`: `python3 -m unittest discover -s tests -t .` (Python 3.13 or later, as for the
  launcher and hooks); the real test on a rendered standard project runs with `MEDRENGARD_REAL=1`.

## Elsewhere

- Board (visual flow): https://claude.ai/artifact/4udtrBDmrACuANtUaxGF7E
- Work items: `~/.medrengard/work/<project>/<slug>/`, ideas in `~/.medrengard/ideas/`
  (its own git repo; skills commit there when they stop).
- Research reports: `~/dev/factory-archive/reports/`
  - `Codebase architecture for coding agents.md`
  - `Modular architecture standard for agents.md`
  - `Workshop sessions and orchestration.md`, `Agentic SDLC skills and frameworks.md`,
    `Recent agent orchestration research.md`
- Research notes: `~/dev/factory-archive/research_notes/`
- The architecture standard itself: `~/dev/standard` (to be built via the skills).
