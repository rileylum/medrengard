# MVP plan (rough)

A very simple meta-harness: spawn agent sessions, see them grouped by project with their children
nested underneath, and know at a glance which ones need you. Everything else in the flow runs by hand
through the skills in [skills-plan.md](skills-plan.md) until it earns a place in the app.

**Visual baseline:** the old medrengard-web UI, in
`~/dev/factory-archive/medrengard-web/ui/web/`.

## In scope

- **Projects in a sidebar.** Repos are added by path, and each groups its sessions. Children nest
  under their parent, and a parent's row rolls up its children's state.
- **Spawn a session.** Pick:
  - the project;
  - the harness (Claude Code first, then Codex);
  - the model;
  - the main checkout or a new worktree;
  - an optional parent;
  - an optional first prompt.
- **Work in a session.** Sessions are real interactive harness sessions, embedded in the app. They
  keep running when the UI closes, and you can re-attach.
- **Status per session:**
  - working
  - needs you
  - done, unseen
  - idle
  - failed

  "Needs you" sorts to the top and sends a desktop notification naming the session and what it needs.
- **Parent/child links for agent-spawned sessions.** A session can start a child with a small app
  command that records the parent, for example `medrengard spawn --parent <id> ...`.
- **Persistence.** The app stores projects, sessions, parent links, harness, model, worktree and
  status locally.

## Not in scope

- Lanes, triage, gates, the review council in the app, and review packets in the app.
- The front-door orchestrator: you are level 0 for now.
- The tracker or inbox beyond, at most, a plain list.
- Retro and graduation.
- Harnesses beyond Claude Code and Codex.
- Phone access.
- Security beyond official CLIs on your own logins and worktrees per session.

## Decisions to make before building

1. **How the app drives each harness.** This shapes everything else.
   - **Embed the real terminal (PTY), as herdr does.** True interactive sessions, and the clearest fit
     with Anthropic's "unmodified binary" rule. The app learns state only from hooks, transcripts and
     `claude agents --json`.
   - **Structured protocols, as T3 Code does.** A richer UI. For Claude Code that means `-p` or the
     Agent SDK, which is less interactive and, with a subscription login, a grey area.
   - **Hybrid, as Orca does.** A PTY for Claude Code, with status from hooks and transcripts; Codex
     through its app-server, which OpenAI supports.
   - Leaning hybrid.
2. **Shell.**
   - A desktop app, which you're leaning towards. Electron makes reusing the TypeScript easiest.
   - Or a local server plus a web UI, as medrengard-web was. That's reachable from any device, and a
     desktop shell can be wrapped around it later.
3. **Where state lives.**
   - A local database for sessions, links and statuses.
   - Work files at `~/.medrengard/work/<project>/<id>/`, the same layout the skills use.
4. **Where status comes from, per harness.**
   - Claude Code: `Notification` hooks (`agent_needs_input`, `agent_completed`) and transcript JSONL.
   - Codex: app-server events.
   - PTY output heuristics only as a fallback.
5. **What to take from the archive.** Candidates, to be checked before reuse rather than assumed:
   - **The neutral conversation protocol:** `medrengard-web/core/adapters/conversation.ts`.
   - **The harness drivers:**
     - `medrengard-web/core/adapters/claude-code.ts` and `claude-code-broker.ts`
     - `medrengard-web/core/adapters/codex.ts` and `codex-broker.ts`
   - **The session hub:** `medrengard-web/ui/server/sessions.ts`.
   - **UI parts:** `terminal.tsx`, `conversation.tsx` and `children.tsx` in
     `medrengard-web/ui/web/parts/`.
   - **Terminal panes and transcripts:** `factory/ui/pane.ts` and `factory/cockpit/transcript.ts`.

## Rough milestones

1. **One session.**
   - Add a project.
   - Spawn an interactive Claude Code session in a worktree and work in it from the app.
   - Close and reopen the UI, and it's still there.
2. **The sidebar.** Projects with their sessions, and statuses from hooks.
3. **Needs you.** Sorting, the badge and desktop notifications.
4. **Children.** A spawn command with `--parent`, children nested under their parent, and parent rows
   rolling up their children's state.
5. **Codex.** A second harness behind the same session model.
6. **Work files.** A read-only view of a session's work folder (`intent.md`, `design.md` and so on),
   so the skills' outputs are visible in the app.

From milestone 1 onwards, build the app inside the app.
