# Architecture standard (decisions)

Agreed with the user on 2026-12-02. This is the decision record; the standard itself will live in
a separate `standard` repo, built later through medrengard's own flow.
Every threshold is a starting guess; none has been measured.

Evidence:
- `~/dev/factory-archive/reports/Codebase architecture for coding agents.md`
- `~/dev/factory-archive/reports/Modular architecture standard for agents.md`
- Notes: `~/dev/factory-archive/research_notes/Modular architecture standard for agents/`
  (incl. `fallow.md`, `changeability-and-fuzzing.md`)

## The idea

Easy to test, change, understand and revert. Folders per feature or interface, each with one
public interface where its tests live; internals untested. Strategic DDD with anti-corruption
layers. Enforced by lint and static analysis, never by prose rules.

The weight goes on the **dependency graph**; the public interface is how the graph shows up,
not a goal in itself (Shopify dropped packwerk's privacy checks when interfaces became "an added
layer of indirection").

## Structure

1. **Graph rules, default-deny:** no module cycles; no imports of another module's internals;
   one config file lists who each module may depend on (the context map); unknown folders are
   errors from day one.
2. **Public interface:** one hand-written `index.ts` per module, named exports only, no
   `export *`, no root-level barrels.
3. **DDD, strategic only:** module = bounded context. Every outside SDK, CLI, HTTP API or LLM
   stream sits in `acl/<vendor>/`, the only place that imports it; it decodes with Schema, maps
   errors to our tagged errors, holds no business rules. Tactical patterns opt-in per module.
   Direct typed calls between modules; events only to break a cycle.
4. **Data:** each module owns its storage (tables, files, in-memory state); only the owner
   imports its persistence code; no cross-module joins or transactions.
5. **Contracts:** per-module types by default; a `protocol/` module of Schemas only (imports
   nothing) for process and wire boundaries.
6. **Process boundaries at the top:** `apps/server` and `apps/ui` (no Electron in the standard;
   a project may choose it, user's call 2026-12-03), each with
   its own features, `platform/` and `acl/`; shared `protocol/`.
7. **Cross-cutting:** one `platform/` module of Effect services (logger, config, clock, process
   spawner, Pty, HTTP client); only it touches `console`, `process.env`, `Date.now`,
   `node:child_process`, node-pty, global `fetch`; it wraps Effect's unstable modules. Pure logic
   takes data, not services.
8. **Sizing:** one module per user-facing capability or external system (~10–15 for a
   medrengard-sized app); deletion test before adding one; co-change flagged in the review packet.

## Stack

9. **Effect v4,** exact version pinned; subset: services, Layers, Schema, tagged errors,
   generators. v3 APIs and old `@effect/*` packages lint-banned. Effect diagnostics in CI
   (`@effect/tsgo` or the language-service CLI). AGENTS.md points at Effect's `LLMS.md` and one
   example module.
10. **UI: Effect UI now** (user's call, knowing it's experimental and breaking changes are
    expected). Since effect 4.2.0 (2026-12-02) it ships inside the `effect` package as `effect/ui`,
    so it's pinned with Effect itself (updated 2026-12-04; it was a separate preview, not on npm).
    Features own their UI; `shared/ui` is a kit that imports no feature.
    The old medrengard-web React UI is a visual reference only.
11. **TypeScript only for now;** Python/Go mirrors written when first needed.

## Testing

12. Tests import only their own module's `index.ts` plus `testing/`. Substitution only through
    Effect test layers; module mocking banned. Complex internals become nested modules. Tests
    come from the design's seams and are read-only to the implementer.
13. One contract suite per port: against the fake every build, against the real adapter on
    demand with recorded fixtures checked by the same Schema (for medrengard: recorded Claude
    Code and Codex transcripts).
14. **Property tests required** at every `acl/` and `protocol/` Schema (`it.prop` with Schema
    arbitraries): round-trip, and adapters never fail with untyped errors.
15. **Stryker incremental at Gate 2,** changed modules only, report-only (surviving mutants in
    the packet).
16. No coverage-guided fuzzing by default (Jazzer.js per project); no agent-run change benchmark.

## Toolchain

17. **Four tools** behind one `check` script with an affected-only variant:
    - `tsgo` strict + Effect diagnostics.
    - **oxlint** with `@cloudflare/oxlint-config`, plus vendored dmmulroy rules (5 Effect rules,
      `no-module-mocking`, `no-runtime-typeof`); test `no-object-parameters` against Effect code.
      Owns size limits: cyclomatic 12, depth 4, params 4, 80-line functions, 400-line files.
    - **fallow** (pinned, `--ci`, CRAP off, `added-suppression: error`): unused code, duplication,
      cognitive complexity 15, cycles, boundaries (zones with `allow: []` for default-deny;
      per-module test zones generated from the folder list).
    - **Stryker** (Gate 2 only).
    - Swap-back path: boundary rules stay in config so dependency-cruiser can replace fallow's
      boundaries if fallow stalls (one maintainer, ~8.5 months old).
18. **Messages:** every rule says what's wrong, how to fix it, and where the entry or ADR is; the
    `check` formatter adds this for tools that can't (fallow boundaries, size rules).
19. **Anti-weakening:** no inline suppressions; exceptions are per-file config overrides linked
    to an ADR; a hook blocks edits to config, baselines and tests; CI fails any baseline growth;
    the Stop loop gives up after 3–4 rounds and writes `stuck.md`.
20. **Commonly missed, as rules now:** no `console` outside `platform/`; one config reader;
    generated files not editable (hook redirect); append-only migrations; new dependencies gated,
    pinned and existence-checked; no network in unit tests. Performance budgets and accessibility
    per project.

## Changeability probe

21. A deterministic ts-morph script in the standard package, run at Gate 2, report-only. It
    perturbs each exported union, Schema, error type and service once in memory (add variant,
    add required field, rename field, add error, add requirement), re-checks types, and reports:
    **expected** (breaks only at exhaustive matches in the owner and intended consumers),
    **leak** (breaks elsewhere), **silent** (absorbed by wildcard, `as`, `any`). Spike first to
    time it; not a gate until its numbers prove to track real change cost.

## Distribution

22. A new `standard` repo: rules as a versioned package (lint presets, fallow base, tsconfig,
    check script, hooks, probe); owned code through a private shadcn-style registry (service and
    ACL scaffolds with fakes and contract suites, `platform/` providers); the folder skeleton as a
    Copier template with `copier check-update` in CI. The standard has a version and changelog;
    every new rule ships with a baseline.

## Infrastructure

23. **Alchemy v2** (`alchemy`, Infrastructure-as-Effects, Apache-2.0) is the default
    infrastructure-as-code tool for any project that deploys to the cloud (added 2026-12-03). Not
    in the standard's packages or template until a project first needs it; medrengard itself
    deploys nothing.
    - Exact version pinned, upgraded together with Effect (it peers on `effect` ^4.1.4; v2 is beta,
      breaking changes expected; mostly one author).
    - Resources and bindings live in `acl/<vendor>/` and provide our own service Layers; feature
      code never yields a vendor binding directly (decision 3).
    - `alchemy.run.ts` is the composition root, given its own zone in the boundary config.
    - Alchemy's real-cloud deploy → assert → destroy tests count as the real-adapter run of the
      contract suite (decision 13); fakes stay for unit tests. Tests stay on vitest +
      `@effect/vitest`, not the Bun-only `alchemy-test`.
    - Learned from the Proxmox prototype (2026-12-03, `~/.medrengard/work/homelab/proxmox-alchemy/prototype.html`):
      - Effect, Alchemy and any `@distilled.cloud/*` SDK are pinned and upgraded as one set; their
        Effect peer ranges already clashed once (fixed with a pnpm peer override).
      - Every provider we write checks in `diff` that the resource still exists; Alchemy doesn't
        re-read deployed resources on deploy, so an out-of-band delete otherwise looks like "no
        change".
      - `alchemy/Output` is the one allowed deep import (to combine Outputs without `as any`);
        other internal Alchemy imports are banned, as they break silently on beta upgrades.

## Built into the medrengard skills already

research standing question; design Owns/Reads, contract slices, seams, deletion and two-adapter
tests; goldfish Owns-overlap blocker; implement parallel rules and `hooks/slice-launch.py`, which
guards each slice child with the standard's own guard (`@standard/rules`) in generated projects
(Claude children, and Codex children started with `--no-daemon` so their hooks get the slice's env,
in a fixed sandbox, after a canary edit the guard must block; the lead does a Codex child's git
writes) and Claude children with `hooks/guard-owns.py` and `hooks/check-on-stop.py` elsewhere;
review-council boundary and erosion checks; review-packet erosion line.
The slice guards keep honest children on their slice; deliberate tampering through Bash is out of
scope, as in the standard. The guard's PreToolUse sees Codex's `apply_patch` but no shell write; its
Stop hook's integrity check catches shell writes, and before committing a Codex child's work the lead
checks every changed path against Owns (`slice-launch.py --owns-check`), which also refuses a `.owns`
rewritten since the launch. The Stop check itself runs outside Codex's sandbox.
Codex children run their check in a sandbox with no network, loopback included; it sets
`CODEX_SANDBOX_NETWORK_DISABLED=1` for their commands, and in standard projects the socket tests skip
on it there. The full run, socket tests included, is the guard's Stop and the lead's rerun on the
host, which must pass before the lead commits; children never ask to escalate for the network. A child can still plant files that change later launches, or edit medrengard's
own hooks, so children never run in a bypass permission mode.
No periodic clean-up pass (user's call).

## Corrections

- "62% → 16%" compares one agent with both requirements against two blind parallel agents on
  clashing tasks (ParallACT); it doesn't show that independence cut conflicts.
- The "~28.5% of agent tests share the implementation's bug" figure has no traceable source;
  nearest verified: 8–17% of LLM regression tests assert the bug.
- The user's `install-anti-slop` skill installs dmmulroy's rules, not miqdadbadjuber's prose
  rulebook, and omits the Effect rule group; superseded by item 17.
