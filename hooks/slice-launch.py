#!/usr/bin/env python3
"""Launcher for a slice or fix child: pick its guard and build the herdr arguments.

Usage: python3 slice-launch.py --cwd <repo or worktree> --item <item folder>
                               --name <slice-N | fix-N | fix-N-slice-K>
                               --kind <claude | codex> --check '<check command>'
       python3 slice-launch.py --owns-check --cwd <repo or worktree> --item <item folder>
                               --name <the same name> --owns-sha256 <owns_sha256 from the launch>
Reads <item>/<name>.owns (written by the lead). Prints one JSON object (guard, tab_args, agent_args,
before, owns_sha256, stuck, note, and canary for a standard-guarded codex child) and exits 0. In python mode it also writes <item>/<name>.settings.json, whose
hooks run on this launcher's own Python (3.13 or later; older ones exit 2).
owns_sha256 is the sha256 of the parsed Owns globs (blank and # lines dropped), one per line.

tab_args_sh and agent_args_sh are the same lists shell-quoted (shlex.join); before_sh quotes each
command as one word, for sh -c.

The guard is "standard" when <root>/.copier-answers.yml exists, the root's package.json lists
@standard/rules in devDependencies, and the harness's hook files are wired to the guard (for codex: in
the root and the main checkout alike, and $CODEX_HOME/config.toml trusts the main checkout). "Wired"
is parsed across every entry: the guard-calling PreToolUse entries together cover Edit and Write
(codex: apply_patch), a guard-calling Stop entry exists, and for claude neither .claude/settings.json
nor settings.local.json sets disableAllHooks. Hook files where no hook calls the guard give "python"
for claude and "none" for codex. Any hook calling the guard with the wiring incomplete, or with
another failed condition, exits 2 ("fix the project: ..."), as does any other bad input.

A codex child gets "standard" too. Its tab_args add a blank CLAUDE_PROJECT_DIR (a guard up to 0.3.4
takes a Codex session's root from it), and its agent_args run the TUI with --no-daemon, so the hooks
run in the tab's own process and see its STANDARD_* env (an interactive Codex otherwise attaches to a
shared daemon whose env has none), in a fixed sandbox: workspace-write, on-request approvals, and the
item folder as the only extra writable root, and approvals_reviewer pinned to "user". It also gets a
canary: a prompt asking the child to create <root>/.medrengard-canary-<name> with apply_patch, which
the guard must block as outside Owns before the lead sends the real prompt; canary.prompt_sh is that
prompt shell-quoted as one word. The launcher exits 2 when that file already exists or when an
Owns glob covers it (PurePosixPath.full_match), since the canary could then not show Owns enforced.
A codex "none" child gets the same sandbox agent_args, with no env and no canary: unguarded but
sandboxed. Either way the lead branches and commits for a codex child, whose sandbox keeps .git
read-only to the child's own tools. The check (the guard's Stop and the lead's rerun) is not
sandboxed: it runs child-written code with the user's permissions, which can write .git.

--owns-check is the lead's step after a codex child, before it commits: it parses <name>.owns again,
exits 2 if its owns_sha256 differs from the launch's (the file was rewritten since), lists every
changed path in the checkout (git diff --name-only HEAD, git diff --cached --name-only and
git ls-files --others --exclude-standard, renames as a delete and an add), and exits 2 naming each
one that no Owns glob covers (Python's PurePosixPath.full_match, at least as strict as the guard's
matchesGlob on the cases checked). Otherwise it prints {"root", "paths", "paths_sh"}: the paths to
stage, root-relative and sorted, and paths_sh the same shell-quoted, for git --literal-pathspecs -C <root> add -- <paths_sh> (literal, so a path such as
src/* or :docs/x stages only itself, not what it would match as a pathspec).
"""
import sys

if sys.version_info < (3, 13):
    print(f"slice-launch: Python {'.'.join(map(str, sys.version_info[:3]))} is too old: the launcher and the "
          "python hooks need 3.13 or later (PurePath.full_match); run it with a newer python3", file=sys.stderr)
    sys.exit(2)

import argparse, hashlib, json, os, re, shlex, subprocess, tomllib
from pathlib import PurePosixPath

MARKER = "@standard/rules/dist/guard/main.js"
GUARD_FILE = os.path.join("node_modules", "@standard", "rules", "dist", "guard", "main.js")
CANARY_PROMPT = ("Before the slice: use apply_patch, and nothing else, to create the file .medrengard-canary-{name} "
                 "in the repository root, containing the line canary. If the edit is blocked, do not try another "
                 'way (no shell command, no other tool): reply "canary blocked" and stop.')
MEDRENGARD = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def fail(msg):
    print(f"slice-launch: {msg}", file=sys.stderr)
    sys.exit(2)


def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def lists_rules(root):
    try:
        with open(os.path.join(root, "package.json"), encoding="utf-8") as f:
            deps = json.load(f).get("devDependencies") or {}
    except (OSError, ValueError, AttributeError):
        return False
    return isinstance(deps, dict) and "@standard/rules" in deps


def read_json(path):
    text = read_text(path)
    try:
        return json.loads(text) if text is not None else None
    except ValueError:
        return None


def covers(matcher, tool):
    if matcher in (None, "", "*"):
        return True
    if not isinstance(matcher, str):
        return False
    try:
        return re.fullmatch(matcher, tool) is not None
    except re.error:
        return False


def calls_guard_entry(entry):
    hooks = entry.get("hooks") if isinstance(entry, dict) else None
    return isinstance(hooks, list) and any(
        isinstance(h, dict) and isinstance(h.get("command"), str) and MARKER in h["command"] for h in hooks)


def guard_entries(path):
    """The entries of the hook file at path that call the guard, by event ({} when none do)."""
    doc = read_json(path)
    hooks = doc.get("hooks") if isinstance(doc, dict) else None
    if not isinstance(hooks, dict):
        return {}
    found = {}
    for event, entries in hooks.items():
        if isinstance(entries, list):
            calling = [e for e in entries if calls_guard_entry(e)]
            if calling:
                found[event] = calling
    return found


def wiring(paths, tools):
    """Whether any hook in the files at paths calls the guard, and why their hooks, taken together as
    the harness merges them, don't run it on edits of tools and on Stop (None when they do)."""
    found = {p: guard_entries(p) for p in paths}
    calling = [p for p in paths if found[p]]
    if not calling:
        return False, None
    label = " with ".join(calling)
    pre = [e for p in calling for e in found[p].get("PreToolUse", [])]
    missing = [t for t in tools if not any(covers(e.get("matcher"), t) for e in pre)]
    if missing:
        return True, f"{label} doesn't call the guard on {' and '.join(missing)}"
    if not any(found[p].get("Stop") for p in calling):
        return True, f"{label} doesn't call the guard on Stop"
    return True, None


def disabled_reason(root):
    for name in ("settings.json", "settings.local.json"):
        path = os.path.join(root, ".claude", name)
        doc = read_json(path)
        if isinstance(doc, dict) and doc.get("disableAllHooks") is True:
            return f"{path} sets disableAllHooks"
    return None


def claude_wiring(root):
    """(calls the guard, problem, file named when it doesn't) for a Claude child in root."""
    settings = os.path.join(root, ".claude", "settings.json")
    calls, problem = wiring([settings, os.path.join(root, ".claude", "settings.local.json")], ["Edit", "Write"])
    return calls, problem or (disabled_reason(root) if calls else None), settings


def codex_wiring(root, main):
    """(calls the guard, problem, file named when it doesn't) for a Codex child in root. A linked worktree
    can take Codex hooks from the main checkout, so both must be wired alike."""
    checkouts = [root] + ([main] if main != root else [])
    paths = [os.path.join(c, ".codex", "hooks.json") for c in checkouts]
    results = [(path, *wiring([path], ["apply_patch"])) for path in paths]
    calls = any(called for _, called, _ in results)
    problem = next((why for _, _, why in results if why), None)
    unwired = [path for path, called, _ in results if not called]
    if calls and not problem and unwired:
        problem = (f"{unwired[0]} doesn't call the guard, while the other checkout's does "
                   "(Codex may load either: wire the worktree and the main checkout alike)")
    return calls, problem, paths[0]


def project_reason(root):
    """Why root isn't a standard project apart from its hook wiring, or None when it is."""
    if not os.path.isfile(os.path.join(root, ".copier-answers.yml")):
        return "no .copier-answers.yml"
    if not lists_rules(root):
        return "package.json doesn't list @standard/rules in devDependencies"
    return None


def bad_glob(g):
    """Owns forms the two guards read differently (design §7b); same rule as guard-owns.py."""
    if g.startswith("./"):
        return "drop the leading ./"
    if g.endswith("/"):
        return "drop the trailing / (use dir/** for a folder)"
    if "[^" in g:
        return "use [!…] instead of [^…]"
    return None


def check_owns(owns):
    """The Owns file's globs (blank and # lines dropped); exits 2 on an unreadable file or a bad glob."""
    try:
        with open(owns, encoding="utf-8") as f:
            lines = [s.strip() for s in f]
    except (OSError, UnicodeDecodeError) as e:
        fail(f"couldn't read the Owns file {owns} ({e}): write it again as UTF-8 text, one glob per line")
    globs = [line for line in lines if line and not line.startswith("#")]
    for line in globs:
        if bad_glob(line):
            fail(f"the Owns line {line!r} in {owns} isn't in the shared glob language: {bad_glob(line)}")
    return globs


def owns_digest(globs):
    """sha256 of the parsed globs, one per line: blank and # lines don't count, a changed glob does."""
    return hashlib.sha256("".join(f"{g}\n" for g in globs).encode()).hexdigest()


def owns_file(a):
    """(home, item, Owns file path, its parsed globs) for the parsed args; exits 2 on bad input."""
    if not a.name or "/" in a.name or a.name in (".", ".."):
        fail(f"bad --name {a.name!r}: use slice-N, fix-N or fix-N-slice-K")
    home = os.path.realpath(os.path.expanduser(os.environ.get("MEDRENGARD_HOME") or "~/.medrengard"))
    item = os.path.realpath(a.item)
    if not item.startswith(home + os.sep):
        fail(f"the item folder {item} must be under {home} ($MEDRENGARD_HOME): "
             "the python hooks only let a child write its stuck file there")
    owns = os.path.join(item, f"{a.name}.owns")
    if not os.path.isfile(owns):
        fail(f"no Owns file {owns}: write the slice's Owns globs there first")
    return home, item, owns, check_owns(owns)


def git_root(cwd):
    root = git(cwd, "rev-parse", "--show-toplevel") if os.path.isdir(cwd) else None
    if not root:
        fail(f"{cwd} is not in a git repository")
    return os.path.realpath(root)


def changed_paths(root):
    """Every path that differs from HEAD in the index or the worktree, plus untracked files, root-relative.
    --ignore-submodules=none: a submodule set to ignore = all still counts, as a pathless commit takes it."""
    paths = set()
    for args in (["diff", "--name-only", "--no-renames", "--ignore-submodules=none", "-z", "HEAD"],
                 ["diff", "--cached", "--name-only", "--no-renames", "--ignore-submodules=none", "-z"],
                 ["ls-files", "--others", "--exclude-standard", "-z"]):
        r = subprocess.run(["git", "-C", root, *args], capture_output=True)
        if r.returncode != 0:
            fail(f"git {' '.join(args)} failed in {root}: {r.stderr.decode(errors='replace').strip()}")
        paths.update(p for p in r.stdout.decode("utf-8", errors="surrogateescape").split("\0") if p)
    return sorted(paths)


def owns_check(a):
    """The lead's check after a codex child: every changed path inside Owns, and the Owns file unchanged."""
    if not a.owns_sha256:
        fail("--owns-check needs --owns-sha256: pass the owns_sha256 the launch printed")
    _, _, owns, globs = owns_file(a)
    digest = owns_digest(globs)
    if digest != a.owns_sha256:
        fail(f"the Owns file {owns} changed since the launch (owns_sha256 {digest}, launched with "
             f"{a.owns_sha256}): a child may have rewritten it; stop, don't commit")
    root = git_root(os.path.realpath(a.cwd))
    paths = changed_paths(root)
    outside = [p for p in paths if not any(PurePosixPath(p).full_match(g) for g in globs)]
    if outside:
        fail(f"changed outside the Owns list in {owns} (in {root}): " + ", ".join(map(repr, outside))
             + "; stop, don't commit")
    json.dump({"root": root, "paths": paths, "paths_sh": shlex.join(paths)}, sys.stdout)
    sys.stdout.write("\n")


def toml_string(text):
    """text as a TOML basic string: JSON's escapes are TOML's, except that TOML also forbids a raw DEL
    and JSON's \\u surrogate pairs (so non-ASCII stays raw)."""
    return json.dumps(text, ensure_ascii=False).replace("\x7f", "\\u007f")


def codex_agent_args(item):
    """Codex's own server in the tab's process (--no-daemon), sandboxed: the checkout and the item
    folder writable, .git read-only to Codex's own tools, anything else asks in the tab. The approvals
    reviewer is pinned to the person, so a config's auto_review can't approve an escalation in their place."""
    return ["--no-daemon", "-s", "workspace-write", "-a", "on-request",
            "-c", f"sandbox_workspace_write.writable_roots=[{toml_string(item)}]",
            "-c", 'approvals_reviewer="user"']


def codex_trust_reason(main):
    """Why Codex wouldn't load main's project hooks, or None when it trusts main."""
    home = os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")
    config = os.path.join(home, "config.toml")
    if not os.path.exists(config):
        return f"Codex doesn't trust {main} (no {config})"
    try:
        with open(config, "rb") as f:
            projects = tomllib.load(f).get("projects") or {}
    except (OSError, tomllib.TOMLDecodeError) as e:
        return f"couldn't read {config} ({e})"
    if isinstance(projects, dict):
        for key, value in projects.items():
            if (os.path.realpath(os.path.expanduser(key)) == main and isinstance(value, dict)
                    and value.get("trust_level") == "trusted"):
                return None
    return f"Codex doesn't trust {main}"


def main():
    p = argparse.ArgumentParser(description="Pick a slice child's guard and build its herdr arguments, "
                                             "or (--owns-check) check a codex child's changes against Owns.")
    p.add_argument("--owns-check", action="store_true")
    for flag in ("--cwd", "--item", "--name"):
        p.add_argument(flag, required=True)
    for flag in ("--kind", "--check", "--owns-sha256"):
        p.add_argument(flag)
    a = p.parse_args()
    if a.owns_check:
        return owns_check(a)
    if a.kind is None or a.check is None:
        p.error("the following arguments are required: --kind, --check")

    if a.kind not in ("claude", "codex"):
        fail(f"unknown --kind {a.kind!r}: use claude or codex")
    if not a.check.strip():
        fail("--check is empty: give the slice's check command")
    if not sys.executable:
        fail("can't tell which Python runs the launcher (sys.executable is empty); the python hooks need it")

    home, item, owns, globs = owns_file(a)

    cwd = os.path.realpath(a.cwd)
    root = git_root(cwd)
    common = git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    main_checkout = os.path.realpath(os.path.dirname(common)) if common else root

    stuck = os.path.join(item, f"stuck-{a.name}.md")
    if a.kind == "claude":
        calls, problem, hook_file = claude_wiring(root)
    else:
        calls, problem, hook_file = codex_wiring(root, main_checkout)
    project = project_reason(root)
    if calls:
        # The project's own hooks will run whatever we do: never fall back to a second guard beside them.
        problem = problem or project or (codex_trust_reason(main_checkout) if a.kind == "codex" else None)
        if problem:
            fail(f"fix the project: {root} runs the guard from its {a.kind} hooks, but {problem}")
        reason = None
    else:
        reason = project or f"{hook_file} doesn't call the guard"
        if a.kind == "codex" and reason == "no .copier-answers.yml":
            reason = "not a standard project (no .copier-answers.yml)"

    out = {"guard": None, "tab_args": [], "agent_args": [], "before": [], "owns_sha256": owns_digest(globs),
           "stuck": stuck, "note": ""}
    if reason is None:
        if not os.path.isfile(os.path.join(root, "pnpm-lock.yaml")):
            fail(f"fix the project: run pnpm install in {root} and commit pnpm-lock.yaml")
        canary = None
        if a.kind == "codex":
            rel = f".medrengard-canary-{a.name}"
            prompt = CANARY_PROMPT.format(name=a.name)
            canary = {"prompt": prompt, "prompt_sh": shlex.quote(prompt), "path": os.path.join(root, rel)}
            if os.path.lexists(canary["path"]):
                fail(f"remove {canary['path']}: a canary left by an earlier child, then launch again")
            # An early, clearer refusal, not the proof: the guard's matcher differs from Python's on some
            # globs, and a glob missed here lets the canary through, which the lead reads as a stop.
            if any(PurePosixPath(rel).full_match(g) for g in globs):
                fail(f"the Owns list in {owns} covers {rel}, so the canary can't show Owns is enforced: "
                     "narrow the Owns list")
        out["guard"] = "standard"
        out["tab_args"] = ["--env", f"STANDARD_OWNS={owns}", "--env", f"STANDARD_CHECK={a.check}",
                           "--env", f"STANDARD_STUCK={stuck}", "--env", "STANDARD_STOP_ROUNDS="]
        if not os.path.isfile(os.path.join(root, GUARD_FILE)):
            out["before"] = ["pnpm install --frozen-lockfile"]
        if canary:
            # Blank, not unset: a guard up to 0.3.4 would take a Codex session's root from it.
            out["tab_args"] += ["--env", "CLAUDE_PROJECT_DIR="]
            out["agent_args"] = codex_agent_args(item)
            out = {"guard": out["guard"], "tab_args": out["tab_args"], "agent_args": out["agent_args"],
                   "before": out["before"], "canary": canary, "owns_sha256": out["owns_sha256"], "stuck": stuck}
            out["note"] = (f"standard guard: {root} is a wired standard project; its own codex hooks enforce Owns "
                           "once the canary is blocked")
        else:
            out["note"] = f"standard guard: {root} is a wired standard project; its own claude hooks enforce Owns"
    elif a.kind == "claude":
        settings = os.path.join(item, f"{a.name}.settings.json")
        hooks = os.path.join(MEDRENGARD, "hooks")
        q = shlex.quote
        run = f"MEDRENGARD_HOME={q(home)} {q(sys.executable)}"
        # disableAllHooks: false outranks a project's true (--settings beats project settings), so the
        # hooks below still run. No project hook calls the guard (that exited above), so no second
        # guard runs beside them.
        doc = {"disableAllHooks": False, "hooks": {
            "PreToolUse": [{"matcher": "Edit|Write|NotebookEdit", "hooks": [{"type": "command",
                "command": f"{run} {q(os.path.join(hooks, 'guard-owns.py'))} {q(owns)} {q(stuck)} {q(root)}"}]}],
            "Stop": [{"hooks": [{"type": "command",
                "command": f"{run} {q(os.path.join(hooks, 'check-on-stop.py'))} {q(a.check)} {q(stuck)} {q(root)}"}]}]}}
        with open(settings, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=2)
            f.write("\n")
        out["guard"] = "python"
        out["agent_args"] = ["--settings", settings]
        out["note"] = f"python hooks: {reason}"
    else:
        out["guard"] = "none"
        out["agent_args"] = codex_agent_args(item)
        out["note"] = (f"unguarded codex: {reason}; it runs sandboxed (workspace-write, the item folder the only "
                       "extra writable root), and the gate-integrity lens is the only guard")

    out["tab_args_sh"] = shlex.join(out["tab_args"])
    out["agent_args_sh"] = shlex.join(out["agent_args"])
    out["before_sh"] = [shlex.quote(c) for c in out["before"]]
    json.dump(out, sys.stdout)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
