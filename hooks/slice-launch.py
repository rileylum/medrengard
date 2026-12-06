#!/usr/bin/env python3
"""Launcher for a slice or fix child: pick its guard and build the herdr arguments.

Usage: python3 slice-launch.py --cwd <repo or worktree> --item <item folder> --name <slice-N | fix-N>
                               --kind <claude | codex> --check '<check command>'
Reads <item>/<name>.owns (written by the lead). Prints one JSON object (guard, tab_args, agent_args,
before, stuck, note) and exits 0. In python mode it also writes <item>/<name>.settings.json.

The guard is "standard" when <root>/.copier-answers.yml exists, the root's package.json lists
@standard/rules in devDependencies, and the harness's hook file calls the guard (for codex: in the
root and the main checkout, and $CODEX_HOME/config.toml trusts the main checkout). Otherwise it is
"python" for claude and "none" for codex. Bad input exits 2 with a message on stderr.
"""
import argparse, json, os, shlex, subprocess, sys, tomllib

MARKER = "@standard/rules/dist/guard/main.js"
GUARD_FILE = os.path.join("node_modules", "@standard", "rules", "dist", "guard", "main.js")
MEDRENGARD = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def fail(msg):
    print(f"slice-launch: {msg}", file=sys.stderr)
    sys.exit(2)


def read_text(path):
    try:
        with open(path) as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def lists_rules(root):
    try:
        with open(os.path.join(root, "package.json")) as f:
            deps = json.load(f).get("devDependencies") or {}
    except (OSError, ValueError, AttributeError):
        return False
    return isinstance(deps, dict) and "@standard/rules" in deps


def calls_guard(path):
    text = read_text(path)
    return text is not None and MARKER in text


def project_reason(root, hook_files):
    """Why root isn't a wired standard project for these hook files, or None when it is."""
    if not os.path.isfile(os.path.join(root, ".copier-answers.yml")):
        return "no .copier-answers.yml"
    if not lists_rules(root):
        return "package.json doesn't list @standard/rules in devDependencies"
    for path in hook_files:
        if not calls_guard(path):
            return f"{path} doesn't call the guard"
    return None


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

    home = os.path.realpath(os.path.expanduser(os.environ.get("MEDRENGARD_HOME") or "~/.medrengard"))
    item = os.path.realpath(a.item)
    if not item.startswith(home + os.sep):
        fail(f"the item folder {item} must be under {home} ($MEDRENGARD_HOME): "
             "the python hooks only let a child write its stuck file there")
    owns = os.path.join(item, f"{a.name}.owns")
    if not os.path.isfile(owns):
        fail(f"no Owns file {owns}: write the slice's Owns globs there first")

    cwd = os.path.realpath(a.cwd)
    root = git(cwd, "rev-parse", "--show-toplevel") if os.path.isdir(cwd) else None
    if not root:
        fail(f"{cwd} is not in a git repository")
    root = os.path.realpath(root)
    common = git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    main_checkout = os.path.realpath(os.path.dirname(common)) if common else root

    stuck = os.path.join(item, f"stuck-{a.name}.md")
    if a.kind == "claude":
        reason = project_reason(root, [os.path.join(root, ".claude", "settings.json")])
    else:
        hook_files = [os.path.join(root, ".codex", "hooks.json")]
        if main_checkout != root:
            hook_files.append(os.path.join(main_checkout, ".codex", "hooks.json"))
        reason = project_reason(root, hook_files)
        if reason == "no .copier-answers.yml":
            reason = "not a standard project (no .copier-answers.yml)"
        reason = reason or codex_trust_reason(main_checkout)

    out = {"guard": None, "tab_args": [], "agent_args": [], "before": [], "stuck": stuck, "note": ""}
    if reason is None:
        if not os.path.isfile(os.path.join(root, "pnpm-lock.yaml")):
            fail(f"run pnpm install in {root} and commit pnpm-lock.yaml")
        out["guard"] = "standard"
        out["tab_args"] = ["--env", f"STANDARD_OWNS={owns}", "--env", f"STANDARD_CHECK={a.check}",
                           "--env", f"STANDARD_STUCK={stuck}", "--env", "STANDARD_STOP_ROUNDS="]
        if not os.path.isfile(os.path.join(root, GUARD_FILE)):
            out["before"] = ["pnpm install --frozen-lockfile"]
        out["note"] = f"standard guard: {root} is a wired standard project; its own {a.kind} hooks enforce Owns"
        if a.kind == "codex":
            out["note"] += "; trust the guard's hooks in Codex's /hooks if you haven't"
    elif a.kind == "claude":
        settings = os.path.join(item, f"{a.name}.settings.json")
        hooks = os.path.join(MEDRENGARD, "hooks")
        q = shlex.quote
        doc = {"hooks": {
            "PreToolUse": [{"matcher": "Edit|Write|NotebookEdit", "hooks": [{"type": "command",
                "command": f"python3 {q(os.path.join(hooks, 'guard-owns.py'))} {q(owns)} {q(stuck)}"}]}],
            "Stop": [{"hooks": [{"type": "command",
                "command": f"python3 {q(os.path.join(hooks, 'check-on-stop.py'))} {q(a.check)} {q(stuck)}"}]}]}}
        with open(settings, "w") as f:
            json.dump(doc, f, indent=2)
            f.write("\n")
        out["guard"] = "python"
        out["agent_args"] = ["--settings", settings]
        out["note"] = f"python hooks: {reason}"
    else:
        out["guard"] = "none"
        out["note"] = f"unguarded codex: {reason}; the gate-integrity lens is the only guard"

    json.dump(out, sys.stdout)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
