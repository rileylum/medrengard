#!/usr/bin/env python3
"""Launcher for a slice or fix child: pick its guard and build the herdr arguments.

Usage: python3 slice-launch.py --cwd <repo or worktree> --item <item folder> --name <slice-N | fix-N>
                               --kind <claude | codex> --check '<check command>'
Reads <item>/<name>.owns (written by the lead). Prints one JSON object (guard, tab_args, agent_args,
before, stuck, note) and exits 0. In python mode it also writes <item>/<name>.settings.json, whose
hooks run on this launcher's own Python (3.13 or later; older ones exit 2).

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

A codex child in a standard project also exits 2 ("fix the setup: ..."): Codex runs the project's
hooks without the tab's env, so the guard would never see the slice's STANDARD_* settings (design
§7d, Gate 2). Only claude children get "standard".
"""
import sys

if sys.version_info < (3, 13):
    print(f"slice-launch: Python {'.'.join(map(str, sys.version_info[:3]))} is too old: the launcher and the "
          "python hooks need 3.13 or later (PurePath.full_match); run it with a newer python3", file=sys.stderr)
    sys.exit(2)

import argparse, json, os, re, shlex, subprocess, tomllib

MARKER = "@standard/rules/dist/guard/main.js"
GUARD_FILE = os.path.join("node_modules", "@standard", "rules", "dist", "guard", "main.js")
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
    try:
        with open(owns, encoding="utf-8") as f:
            lines = [s.strip() for s in f]
    except (OSError, UnicodeDecodeError) as e:
        fail(f"couldn't read the Owns file {owns} ({e}): write it again as UTF-8 text, one glob per line")
    for line in lines:
        if line and not line.startswith("#") and bad_glob(line):
            fail(f"the Owns line {line!r} in {owns} isn't in the shared glob language: {bad_glob(line)}")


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
    p = argparse.ArgumentParser(description="Pick a slice child's guard and build its herdr arguments.")
    for flag in ("--cwd", "--item", "--name", "--kind", "--check"):
        p.add_argument(flag, required=True)
    a = p.parse_args()

    if a.kind not in ("claude", "codex"):
        fail(f"unknown --kind {a.kind!r}: use claude or codex")
    if not a.name or "/" in a.name or a.name in (".", ".."):
        fail(f"bad --name {a.name!r}: use slice-N or fix-N")
    if not a.check.strip():
        fail("--check is empty: give the slice's check command")
    if not sys.executable:
        fail("can't tell which Python runs the launcher (sys.executable is empty); the python hooks need it")

    home = os.path.realpath(os.path.expanduser(os.environ.get("MEDRENGARD_HOME") or "~/.medrengard"))
    item = os.path.realpath(a.item)
    if not item.startswith(home + os.sep):
        fail(f"the item folder {item} must be under {home} ($MEDRENGARD_HOME): "
             "the python hooks only let a child write its stuck file there")
    owns = os.path.join(item, f"{a.name}.owns")
    if not os.path.isfile(owns):
        fail(f"no Owns file {owns}: write the slice's Owns globs there first")
    check_owns(owns)

    cwd = os.path.realpath(a.cwd)
    root = git(cwd, "rev-parse", "--show-toplevel") if os.path.isdir(cwd) else None
    if not root:
        fail(f"{cwd} is not in a git repository")
    root = os.path.realpath(root)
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

    out = {"guard": None, "tab_args": [], "agent_args": [], "before": [], "stuck": stuck, "note": ""}
    if reason is None:
        if not os.path.isfile(os.path.join(root, "pnpm-lock.yaml")):
            fail(f"fix the project: run pnpm install in {root} and commit pnpm-lock.yaml")
        if a.kind == "codex":
            # Gate 2: a live Codex child's guard record had owns: null, though its TUI had the env.
            fail("fix the setup: Codex children don't receive the slice's STANDARD_* settings yet "
                 "(their hooks run without the tab's env); use --kind claude")
        out["guard"] = "standard"
        out["tab_args"] = ["--env", f"STANDARD_OWNS={owns}", "--env", f"STANDARD_CHECK={a.check}",
                           "--env", f"STANDARD_STUCK={stuck}", "--env", "STANDARD_STOP_ROUNDS="]
        if not os.path.isfile(os.path.join(root, GUARD_FILE)):
            out["before"] = ["pnpm install --frozen-lockfile"]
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
        out["note"] = f"unguarded codex: {reason}; the gate-integrity lens is the only guard"

    out["tab_args_sh"] = shlex.join(out["tab_args"])
    out["agent_args_sh"] = shlex.join(out["agent_args"])
    out["before_sh"] = [shlex.quote(c) for c in out["before"]]
    json.dump(out, sys.stdout)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
