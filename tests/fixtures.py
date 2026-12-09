"""Fixture git repos for the launcher's tests: real git init, marker files written by hand.

No network and no pnpm: node_modules/@standard/rules/dist/guard/main.js is an empty file when a
fixture says the guard is installed.
"""
import json, os, subprocess
from pathlib import Path

MARKER = "@standard/rules/dist/guard/main.js"
GIT_ENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, env=GIT_ENV, check=True, capture_output=True)


def hook_file(wired, kind="claude"):
    """A hook file shaped like the template's (PreToolUse on edits plus Stop), or an unwired one."""
    if not wired:
        return json.dumps({"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": "true"}]}]}})
    if kind == "claude":
        cmd = f'node "$CLAUDE_PROJECT_DIR/node_modules/{MARKER}" claude'
    else:  # the template's shape: a Codex tab blanks CLAUDE_PROJECT_DIR, so the root comes from git
        cmd = f'r=$(git rev-parse --show-toplevel 2>/dev/null) || exit 2; node "$r/node_modules/{MARKER}" codex'
    matcher = "Edit|Write|NotebookEdit" if kind == "claude" else "apply_patch"
    return json.dumps({"hooks": {
        "PreToolUse": [{"matcher": matcher, "hooks": [{"type": "command", "command": f"{cmd} pre-edit"}]}],
        "Stop": [{"hooks": [{"type": "command", "command": f"{cmd} stop"}]}]}})


def make_repo(path, *, copier=True, rules="git+file:///standard#v0.3.2&path:packages/rules",
              claude=True, codex=True, lock=True, installed=True):
    """A committed git repo at path. rules=None leaves @standard/rules out of devDependencies."""
    path = Path(path)
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    files = {".gitignore": "node_modules/\n", "README.md": "fixture\n",
             ".claude/settings.json": hook_file(claude), ".codex/hooks.json": hook_file(codex, "codex")}
    if copier:
        files[".copier-answers.yml"] = "_commit: v0.3.2\n"
    files["package.json"] = json.dumps({"devDependencies": {"@standard/rules": rules} if rules else {}})
    if lock:
        files["pnpm-lock.yaml"] = "lockfileVersion: '9.0'\n"
    for rel, text in files.items():
        (path / rel).parent.mkdir(parents=True, exist_ok=True)
        (path / rel).write_text(text)
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "fixture")
    if installed:
        install(path)
    return path


def install(path):
    guard = Path(path) / "node_modules" / MARKER
    guard.parent.mkdir(parents=True, exist_ok=True)
    guard.write_text("")


def add_worktree(repo, path):
    """A linked worktree of repo at path, on a new branch; node_modules isn't committed, so it has none."""
    git(repo, "worktree", "add", "-q", "-b", Path(path).name, str(path))
    return Path(path)


def set_hooks(repo, *, claude=None, codex=None):
    """Rewrite a checkout's hook files on disk (wired True/False); None leaves one as it is."""
    if claude is not None:
        (Path(repo) / ".claude" / "settings.json").write_text(hook_file(claude))
    if codex is not None:
        (Path(repo) / ".codex" / "hooks.json").write_text(hook_file(codex, "codex"))


def codex_config(codex_home, *, trusted=(), text=None):
    """$CODEX_HOME/config.toml trusting each path in trusted, or holding text as given."""
    codex_home = Path(codex_home)
    codex_home.mkdir(parents=True, exist_ok=True)
    if text is None:
        text = "".join(f'[projects."{p}"]\ntrust_level = "trusted"\n\n' for p in trusted)
    (codex_home / "config.toml").write_text(text)
