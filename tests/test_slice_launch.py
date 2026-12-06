"""slice-launch.py run as a subprocess against fixture repos (design slice 2 seams)."""
import json, os, shlex, subprocess, sys, tempfile, unittest
from pathlib import Path

from tests import fixtures

ROOT = Path(__file__).resolve().parent.parent
LAUNCHER = ROOT / "hooks" / "slice-launch.py"
NAME = "slice-2"
CHECK = "python3 -m unittest discover -s tests -t ."
FROZEN = ["pnpm install --frozen-lockfile"]


class SliceLaunchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(os.path.realpath(tmp.name))
        self.mhome = self.tmp / "mhome"
        self.item = self.mhome / "work" / "repo" / "item"
        self.item.mkdir(parents=True)
        (self.item / f"{NAME}.owns").write_text("hooks/slice-launch.py\n")
        self.codex_home = self.tmp / "codex"
        self.codex_home.mkdir()
        self.env = dict(os.environ, MEDRENGARD_HOME=str(self.mhome), CODEX_HOME=str(self.codex_home))
        self.owns = str(self.item / f"{NAME}.owns")
        self.stuck = str(self.item / f"stuck-{NAME}.md")
        self.settings = str(self.item / f"{NAME}.settings.json")

    def launch(self, cwd, kind="claude", item=None, name=NAME, check=CHECK):
        args = [sys.executable, str(LAUNCHER), "--cwd", str(cwd), "--item", str(item or self.item),
                "--name", name, "--kind", kind, "--check", check]
        return subprocess.run(args, capture_output=True, text=True, env=self.env)

    def ok(self, cwd, kind="claude"):
        r = self.launch(cwd, kind)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["stuck"], self.stuck)
        self.assertTrue(out["note"])
        return out

    def standard_env(self):
        return ["--env", f"STANDARD_OWNS={self.owns}", "--env", f"STANDARD_CHECK={CHECK}",
                "--env", f"STANDARD_STUCK={self.stuck}", "--env", "STANDARD_STOP_ROUNDS="]

    def assert_python(self, out):
        self.assertEqual(out["guard"], "python")
        self.assertEqual(out["tab_args"], [])
        self.assertEqual(out["agent_args"], ["--settings", self.settings])
        self.assertEqual(out["before"], [])
        self.assertTrue(out["note"].startswith("python hooks: "), out["note"])
        hooks = ROOT.resolve() / "hooks"
        q = shlex.quote
        expected = {"hooks": {
            "PreToolUse": [{"matcher": "Edit|Write|NotebookEdit", "hooks": [{"type": "command",
                "command": f"python3 {q(str(hooks / 'guard-owns.py'))} {q(self.owns)} {q(self.stuck)}"}]}],
            "Stop": [{"hooks": [{"type": "command",
                "command": f"python3 {q(str(hooks / 'check-on-stop.py'))} {q(CHECK)} {q(self.stuck)}"}]}]}}
        self.assertEqual(json.loads(Path(self.settings).read_text()), expected)

    def assert_none(self, out):
        self.assertEqual((out["guard"], out["tab_args"], out["agent_args"], out["before"]), ("none", [], [], []))
        self.assertTrue(out["note"].startswith("unguarded codex: "), out["note"])
        self.assertFalse(Path(self.settings).exists())

    def assert_error(self, r, text):
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn(text, r.stderr)
        self.assertEqual(r.stdout, "")

    # claude

    def test_claude_standard_guard_in_root(self):
        out = self.ok(fixtures.make_repo(self.tmp / "p"))
        self.assertEqual(out["guard"], "standard")
        self.assertEqual(out["tab_args"], self.standard_env())
        self.assertEqual((out["agent_args"], out["before"]), ([], []))
        self.assertIn("standard guard: ", out["note"])
        self.assertFalse(Path(self.settings).exists())

    def test_claude_standard_from_worktree_without_node_modules(self):
        repo = fixtures.make_repo(self.tmp / "p")
        wt = fixtures.add_worktree(repo, self.tmp / "wt")
        out = self.ok(wt)
        self.assertEqual(out["guard"], "standard")
        self.assertEqual(out["tab_args"], self.standard_env())
        self.assertEqual((out["agent_args"], out["before"]), ([], FROZEN))

    def test_claude_no_rules_dev_dependency_is_python(self):
        out = self.ok(fixtures.make_repo(self.tmp / "p", rules=None))
        self.assert_python(out)
        self.assertIn("@standard/rules", out["note"])

    def test_claude_no_copier_answers_is_python(self):
        out = self.ok(fixtures.make_repo(self.tmp / "p", copier=False))
        self.assert_python(out)
        self.assertIn("python hooks: no .copier-answers.yml", out["note"])

    def test_claude_settings_without_guard_is_python(self):
        out = self.ok(fixtures.make_repo(self.tmp / "p", claude=False))
        self.assert_python(out)
        self.assertIn(".claude/settings.json doesn't call the guard", out["note"])

    def test_claude_no_node_modules_anywhere_with_lockfile(self):
        out = self.ok(fixtures.make_repo(self.tmp / "p", installed=False))
        self.assertEqual(out["guard"], "standard")
        self.assertEqual(out["tab_args"], self.standard_env())
        self.assertEqual((out["agent_args"], out["before"]), ([], FROZEN))

    def test_claude_no_lockfile_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p", lock=False, installed=False)
        self.assert_error(self.launch(repo), f"run pnpm install in {repo} and commit pnpm-lock.yaml")

    def test_claude_standard_repo_shape_is_python(self):
        repo = fixtures.make_repo(self.tmp / "p", copier=False, rules="workspace:*", claude=False, codex=False)
        self.assert_python(self.ok(repo))

    # codex

    def test_codex_wired_and_trusted(self):
        repo = fixtures.make_repo(self.tmp / "p")
        fixtures.codex_config(self.codex_home, trusted=[repo])
        out = self.ok(repo, "codex")
        self.assertEqual(out["guard"], "standard")
        self.assertEqual(out["tab_args"], self.standard_env())
        self.assertEqual((out["agent_args"], out["before"]), ([], []))
        self.assertIn("standard guard: ", out["note"])
        self.assertIn("trust the guard's hooks in Codex's /hooks if you haven't", out["note"])

    def test_codex_worktree_with_main_trusted(self):
        repo = fixtures.make_repo(self.tmp / "p")
        wt = fixtures.add_worktree(repo, self.tmp / "wt")
        fixtures.codex_config(self.codex_home, trusted=[repo])
        out = self.ok(wt, "codex")
        self.assertEqual(out["guard"], "standard")
        self.assertEqual(out["tab_args"], self.standard_env())
        self.assertEqual((out["agent_args"], out["before"]), ([], FROZEN))

    def test_codex_only_parent_trusted_is_none(self):
        repo = fixtures.make_repo(self.tmp / "p")
        fixtures.codex_config(self.codex_home, trusted=[self.tmp])
        out = self.ok(repo, "codex")
        self.assert_none(out)
        self.assertIn(f"unguarded codex: Codex doesn't trust {repo}", out["note"])

    def test_codex_plain_repo_is_none(self):
        repo = self.tmp / "plain"
        repo.mkdir()
        fixtures.git(repo, "init", "-q")
        fixtures.codex_config(self.codex_home, trusted=[repo])
        out = self.ok(repo, "codex")
        self.assert_none(out)
        self.assertIn("not a standard project", out["note"])

    def test_codex_worktree_wired_but_main_not_is_none(self):
        repo = fixtures.make_repo(self.tmp / "p", codex=False)
        wt = fixtures.add_worktree(repo, self.tmp / "wt")
        fixtures.set_hooks(wt, codex=True)
        fixtures.codex_config(self.codex_home, trusted=[repo])
        out = self.ok(wt, "codex")
        self.assert_none(out)
        self.assertIn(f"{repo}/.codex/hooks.json doesn't call the guard", out["note"])

    def test_codex_unparseable_config_is_none(self):
        repo = fixtures.make_repo(self.tmp / "p")
        fixtures.codex_config(self.codex_home, text="[projects\nnot toml")
        out = self.ok(repo, "codex")
        self.assert_none(out)
        self.assertIn(str(self.codex_home / "config.toml"), out["note"])

    def test_codex_hooks_without_guard_is_none(self):
        repo = fixtures.make_repo(self.tmp / "p", codex=False)
        fixtures.codex_config(self.codex_home, trusted=[repo])
        out = self.ok(repo, "codex")
        self.assert_none(out)
        self.assertIn(".codex/hooks.json doesn't call the guard", out["note"])

    # bad input

    def test_item_outside_medrengard_home_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p")
        other = self.tmp / "elsewhere"
        other.mkdir()
        (other / f"{NAME}.owns").write_text("x\n")
        self.assert_error(self.launch(repo, item=other), f"must be under {self.mhome}")

    def test_not_a_git_repo_exits_2(self):
        d = self.tmp / "nogit"
        d.mkdir()
        self.assert_error(self.launch(d), "not in a git repository")

    def test_missing_owns_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p")
        self.assert_error(self.launch(repo, name="slice-9"), "slice-9.owns")

    def test_unknown_kind_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p")
        self.assert_error(self.launch(repo, kind="gemini"), "unknown --kind 'gemini'")

    def test_relative_paths_are_resolved(self):
        repo = fixtures.make_repo(self.tmp / "p")
        args = [sys.executable, str(LAUNCHER), "--cwd", "p", "--item", os.path.relpath(self.item, self.tmp),
                "--name", NAME, "--kind", "claude", "--check", CHECK]
        r = subprocess.run(args, capture_output=True, text=True, env=self.env, cwd=self.tmp)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["guard"], "standard")
        self.assertEqual(out["stuck"], self.stuck)


if __name__ == "__main__":
    unittest.main()
