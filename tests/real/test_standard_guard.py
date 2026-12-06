"""The switch proved on a rendered v0.3.2 project (design slice 3). Opt-in: MEDRENGARD_REAL=1.

setUpClass clones ~/dev/standard, renders tag v0.3.2 with Copier through uvx, then runs git init, a commit,
pnpm install and a commit of pnpm-lock.yaml. The tests run the launcher against the render, then run the
template's own Claude hook command strings with sh -c, the launcher's env and Claude-shaped payloads.

The render goes under $XDG_CACHE_HOME/medrengard-test (default ~/.cache), not /tmp: an installed render is tens of
thousands of files, and /tmp is often a small tmpfs. HOME is left alone so the uvx and pnpm caches work.
"""
import json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

from tests import fixtures

ROOT = Path(__file__).resolve().parent.parent.parent
LAUNCHER = ROOT / "hooks" / "slice-launch.py"
STANDARD = Path(os.path.expanduser("~/dev/standard"))
TAG = "v0.3.2"
COPIER = ["uvx", "--from", "copier==9.19.1", "copier"]
PROJECT = "probe-app"
NAME = "slice-1"
CHECK = "exit 1"
SESSION = "6f1d2c3e-0b8a-4d55-9a61-7c1e2f3a4b5c"
FROZEN = ["pnpm install --frozen-lockfile"]
GUARD_FILE = Path("node_modules") / fixtures.MARKER


def run(cmd, cwd, env=None):
    """Run a setup step; a failure raises with its output, so the failing step names itself."""
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd))} (in {cwd}) exited {r.returncode}:\n{r.stdout}{r.stderr}")
    return r.stdout


def require_tools():
    missing = [tool for tool in ("uvx", "pnpm", "git", "node") if shutil.which(tool) is None]
    if missing:
        raise RuntimeError(f"the real test needs {', '.join(missing)} on PATH: install it, or unset MEDRENGARD_REAL")
    tag = subprocess.run(["git", "-C", str(STANDARD), "rev-parse", "-q", "--verify", f"refs/tags/{TAG}"],
                         capture_output=True, text=True)
    if tag.returncode != 0:
        raise RuntimeError(f"the real test needs tag {TAG} in {STANDARD}: fetch it (git -C {STANDARD} fetch --tags)")


def render_base():
    cache = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    base = Path(cache) / "medrengard-test"
    base.mkdir(parents=True, exist_ok=True)
    inside = subprocess.run(["git", "-C", str(base), "rev-parse", "--is-inside-work-tree"], capture_output=True)
    if inside.returncode == 0:
        raise RuntimeError(f"{base} is inside a git repo; set XDG_CACHE_HOME to a folder outside one")
    for folder in [base, *base.parents]:
        if (folder / "pnpm-workspace.yaml").exists():
            raise RuntimeError(f"{base} is inside the pnpm workspace at {folder}; set XDG_CACHE_HOME elsewhere")
    return base


@unittest.skipUnless(os.environ.get("MEDRENGARD_REAL") == "1", "set MEDRENGARD_REAL=1 to render v0.3.2 and run it")
class StandardGuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        require_tools()
        tmp = tempfile.TemporaryDirectory(dir=render_base(), prefix="standard-guard-")
        cls.addClassCleanup(tmp.cleanup)
        cls.tmp = Path(os.path.realpath(tmp.name))
        clone = cls.tmp / "standard"
        cls.root = cls.tmp / PROJECT
        run(["git", "clone", "--quiet", str(STANDARD), str(clone)], cls.tmp)
        run([*COPIER, "copy", "--defaults", "--quiet", "-r", TAG, "--data", f"project_name={PROJECT}",
             "--data", f"standard_source=git+file://{clone}", str(clone), str(cls.root)], cls.tmp)
        run(["git", "init", "--quiet", "--initial-branch=main"], cls.root, fixtures.GIT_ENV)
        run(["git", "add", "-A"], cls.root, fixtures.GIT_ENV)
        run(["git", "commit", "--quiet", "-m", "copier copy"], cls.root, fixtures.GIT_ENV)
        run(["pnpm", "install", "--reporter=silent"], cls.root)
        # The launcher needs a committed lockfile: a fresh worktree installs from it with --frozen-lockfile.
        run(["git", "add", "pnpm-lock.yaml"], cls.root, fixtures.GIT_ENV)
        run(["git", "commit", "--quiet", "-m", "lockfile"], cls.root, fixtures.GIT_ENV)

        cls.mhome = cls.tmp / "mhome"
        cls.item = cls.mhome / "work" / PROJECT / "item"
        cls.item.mkdir(parents=True)
        cls.owns = cls.item / f"{NAME}.owns"
        cls.owns.write_text("apps/server/src/**\n")
        cls.stuck = cls.item / f"stuck-{NAME}.md"
        cls.xdg = cls.tmp / "xdg"
        cls.xdg.mkdir(mode=0o700)

    def launch(self, cwd):
        env = dict(os.environ, MEDRENGARD_HOME=str(self.mhome))
        r = subprocess.run([sys.executable, str(LAUNCHER), "--cwd", str(cwd), "--item", str(self.item),
                            "--name", NAME, "--kind", "claude", "--check", CHECK],
                           env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def hook_env(self, out):
        """The env a herdr tab made with the launcher's tab_args gives a Claude hook."""
        env = {k: v for k, v in os.environ.items() if not k.startswith("STANDARD_")}
        args = out["tab_args"]
        for flag, pair in zip(args[::2], args[1::2]):
            self.assertEqual(flag, "--env")
            key, _, value = pair.partition("=")
            env[key] = value
        env.update(CLAUDE_PROJECT_DIR=str(self.root), XDG_RUNTIME_DIR=str(self.xdg))
        return env

    def hooks(self, event):
        settings = json.loads((self.root / ".claude" / "settings.json").read_text())
        commands = [h["command"] for group in settings["hooks"][event] for h in group["hooks"]]
        self.assertTrue(commands, f"no {event} hook in the rendered .claude/settings.json")
        return commands

    def fire(self, env, event, **fields):
        """Run each of the template's hook commands for event; return the last (exit code, stderr)."""
        payload = json.dumps({"session_id": SESSION, "cwd": str(self.root), "hook_event_name": event, **fields})
        for command in self.hooks(event):
            r = subprocess.run(["sh", "-c", command], cwd=self.root, env=env, input=payload,
                               capture_output=True, text=True)
        return r.returncode, r.stderr

    def write_call(self, env, path):
        return self.fire(env, "PreToolUse", tool_name="Write",
                         tool_input={"file_path": str(path), "content": "export const x = 1\n"})

    def test_guard_enforces_owns_and_gives_up_into_the_item_folder(self):
        out = self.launch(self.root)
        self.assertEqual(out["guard"], "standard", out["note"])
        self.assertEqual(out["before"], [])
        self.assertEqual(out["agent_args"], [])
        env = self.hook_env(out)
        self.assertEqual(env["STANDARD_OWNS"], str(self.owns))
        self.assertEqual(env["STANDARD_STUCK"], str(self.stuck))
        self.assertEqual(env["STANDARD_CHECK"], CHECK)

        self.assertEqual(self.fire(env, "SessionStart", source="startup")[0], 0)

        target = self.root / "apps" / "server" / "src" / "x.ts"
        code, err = self.write_call(env, target)
        self.assertEqual(code, 0, err)
        code, err = self.write_call(env, self.root / "README.md")
        self.assertEqual(code, 2, err)
        code, err = self.write_call(env, self.item / "design.html")
        self.assertEqual(code, 0, err)
        code, err = self.write_call(env, self.owns)
        self.assertEqual(code, 2, err)

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("export const x = 1\n")
        self.fire(env, "PostToolUse", tool_name="Write",
                  tool_input={"file_path": str(target), "content": "export const x = 1\n"},
                  tool_response={"filePath": str(target), "success": True})

        for round_, active in ((1, False), (2, True), (3, True)):
            code, err = self.fire(env, "Stop", stop_hook_active=active, last_assistant_message="done")
            self.assertEqual(code, 2, f"stop {round_}: {err}")
            self.assertIn(f"round {round_} of 3", err)
            self.assertFalse(self.stuck.exists(), f"stuck file written early, at stop {round_}")
        code, err = self.fire(env, "Stop", stop_hook_active=True, last_assistant_message="done")
        self.assertEqual(code, 0, err)
        self.assertTrue(self.stuck.exists(), f"no {self.stuck} after the fourth stop")
        self.assertFalse((self.root / "stuck.md").exists())

    def test_unwired_guard_falls_back_to_the_python_hooks(self):
        settings = self.root / ".claude" / "settings.json"
        wired = settings.read_text()
        self.addCleanup(settings.write_text, wired)
        settings.write_text(wired.replace(fixtures.MARKER, "guard-removed.js"))
        out = self.launch(self.root)
        self.assertEqual(out["guard"], "python", out["note"])
        self.assertEqual(out["agent_args"], ["--settings", str(self.item / f"{NAME}.settings.json")])
        self.assertEqual(out["tab_args"], [])

    def test_fresh_worktree_installs_the_guard_first(self):
        tree = self.tmp / "tree"
        run(["git", "worktree", "add", "--quiet", "-b", "tree", str(tree)], self.root, fixtures.GIT_ENV)
        self.assertFalse((tree / GUARD_FILE).exists())
        out = self.launch(tree)
        self.assertEqual(out["guard"], "standard", out["note"])
        self.assertEqual(out["before"], FROZEN)
        for command in out["before"]:
            run(["sh", "-c", command], tree)
        self.assertTrue((tree / GUARD_FILE).is_file(), f"no {GUARD_FILE} in {tree} after {out['before']}")


if __name__ == "__main__":
    unittest.main()
