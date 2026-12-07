"""slice-launch.py run as a subprocess against fixture repos (design slice 2 seams)."""
import json, os, shlex, subprocess, sys, tempfile, unittest
from pathlib import Path

from tests import fixtures

ROOT = Path(__file__).resolve().parent.parent
LAUNCHER = ROOT / "hooks" / "slice-launch.py"
NAME = "slice-2"
CHECK = "python3 -m unittest discover -s tests -t ."
FROZEN = ["pnpm install --frozen-lockfile"]
CODEX_SETUP = ("fix the setup: Codex children don't receive the slice's STANDARD_* settings yet "
               "(their hooks run without the tab's env); use --kind claude")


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

    def assert_python(self, out, root):
        self.assertEqual(out["guard"], "python")
        self.assertEqual(out["tab_args"], [])
        self.assertEqual(out["agent_args"], ["--settings", self.settings])
        self.assertEqual(out["before"], [])
        self.assertTrue(out["note"].startswith("python hooks: "), out["note"])
        hooks = ROOT.resolve() / "hooks"
        q = shlex.quote
        run = f"MEDRENGARD_HOME={q(str(self.mhome))} {q(sys.executable)}"  # the launcher's own Python (§7c)
        expected = {"disableAllHooks": False, "hooks": {
            "PreToolUse": [{"matcher": "Edit|Write|NotebookEdit", "hooks": [{"type": "command",
                "command": f"{run} {q(str(hooks / 'guard-owns.py'))} {q(self.owns)} {q(self.stuck)} {q(str(root))}"}]}],
            "Stop": [{"hooks": [{"type": "command",
                "command": f"{run} {q(str(hooks / 'check-on-stop.py'))} {q(CHECK)} {q(self.stuck)} {q(str(root))}"}]}]}}
        self.assertEqual(json.loads(Path(self.settings).read_text()), expected)
        self.assertEqual(out["agent_args_sh"], f"--settings {q(self.settings)}")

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

    def test_claude_wired_without_rules_dev_dependency_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p", rules=None)
        self.assert_error(self.launch(repo), "fix the project: ")
        self.assert_error(self.launch(repo), "package.json doesn't list @standard/rules in devDependencies")
        self.assertFalse(Path(self.settings).exists())

    def test_claude_wired_without_copier_answers_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p", copier=False)
        self.assert_error(self.launch(repo), "fix the project: ")
        self.assert_error(self.launch(repo), "no .copier-answers.yml")

    def test_claude_unwired_without_rules_dev_dependency_is_python(self):
        repo = fixtures.make_repo(self.tmp / "p", rules=None, claude=False)
        out = self.ok(repo)
        self.assert_python(out, repo)
        self.assertIn("@standard/rules", out["note"])

    def test_claude_unwired_without_copier_answers_is_python(self):
        repo = fixtures.make_repo(self.tmp / "p", copier=False, claude=False)
        out = self.ok(repo)
        self.assert_python(out, repo)
        self.assertIn("python hooks: no .copier-answers.yml", out["note"])

    def test_claude_settings_without_guard_is_python(self):
        repo = fixtures.make_repo(self.tmp / "p", claude=False)
        out = self.ok(repo)
        self.assert_python(out, repo)
        self.assertIn(".claude/settings.json doesn't call the guard", out["note"])

    def write_claude(self, repo, doc, name="settings.json"):
        (Path(repo) / ".claude" / name).write_text(json.dumps(doc))

    def wired_doc(self, **extra):
        return dict(json.loads(fixtures.hook_file(True)), **extra)

    def test_claude_disable_all_hooks_is_python(self):
        """A project's disableAllHooks can't switch the python hooks off: the settings turn hooks on (§7c)."""
        for name in ("settings.json", "settings.local.json"):
            with self.subTest(name=name):
                repo = fixtures.make_repo(self.tmp / name, claude=False)
                doc = json.loads(fixtures.hook_file(False)) if name == "settings.json" else {}
                self.write_claude(repo, dict(doc, disableAllHooks=True), name)
                out = self.ok(repo)
                self.assert_python(out, repo)
                self.assertIs(json.loads(Path(self.settings).read_text())["disableAllHooks"], False)

    def test_claude_wired_with_disable_all_hooks_exits_2(self):
        for name in ("settings.json", "settings.local.json"):
            with self.subTest(name=name):
                repo = fixtures.make_repo(self.tmp / name)
                if name == "settings.json":
                    self.write_claude(repo, self.wired_doc(disableAllHooks=True))
                else:
                    self.write_claude(repo, {"disableAllHooks": True}, name)
                self.assert_error(self.launch(repo), f"fix the project: {repo} runs the guard from its claude hooks, "
                                  f"but {repo}/.claude/{name} sets disableAllHooks")
                self.assertFalse(Path(self.settings).exists())

    def assert_incomplete(self, repo, doc, missing):
        self.write_claude(repo, doc)
        self.assert_error(self.launch(repo), f"fix the project: {repo} runs the guard from its claude hooks, "
                          f"but {repo}/.claude/settings.json doesn't call the guard on {missing}")
        self.assertFalse(Path(self.settings).exists())

    def test_claude_stop_only_exits_2(self):
        doc = self.wired_doc()
        del doc["hooks"]["PreToolUse"]
        self.assert_incomplete(fixtures.make_repo(self.tmp / "p"), doc, "Edit and Write")

    def test_claude_pre_tool_use_on_bash_only_exits_2(self):
        doc = self.wired_doc()
        doc["hooks"]["PreToolUse"][0]["matcher"] = "Bash"
        self.assert_incomplete(fixtures.make_repo(self.tmp / "p"), doc, "Edit and Write")

    def test_claude_edit_only_matcher_exits_2(self):
        doc = self.wired_doc()
        doc["hooks"]["PreToolUse"][0]["matcher"] = "Edit"
        self.assert_incomplete(fixtures.make_repo(self.tmp / "p"), doc, "Write")

    def test_claude_no_stop_exits_2(self):
        doc = self.wired_doc()
        del doc["hooks"]["Stop"]
        self.assert_incomplete(fixtures.make_repo(self.tmp / "p"), doc, "Stop")

    def test_claude_split_edit_and_write_registrations_are_standard(self):
        repo = fixtures.make_repo(self.tmp / "p")
        doc = self.wired_doc()
        entry = doc["hooks"]["PreToolUse"][0]
        doc["hooks"]["PreToolUse"] = [dict(entry, matcher="Edit"), dict(entry, matcher="Write")]
        self.write_claude(repo, doc)
        out = self.ok(repo)
        self.assertEqual(out["guard"], "standard")
        self.assertEqual(out["tab_args"], self.standard_env())

    def test_claude_settings_local_hooks_count_with_settings(self):
        """Claude Code merges both files' hooks, so the launcher reads them together."""
        repo = fixtures.make_repo(self.tmp / "p", claude=False)
        wired = self.wired_doc()
        self.write_claude(repo, {"hooks": {"Stop": wired["hooks"]["Stop"]}}, "settings.local.json")
        self.assert_error(self.launch(repo), f"{repo}/.claude/settings.local.json doesn't call the guard on Edit and Write")
        self.write_claude(repo, {"hooks": {"PreToolUse": wired["hooks"]["PreToolUse"]}})
        self.assertEqual(self.ok(repo)["guard"], "standard")

    def test_claude_marker_in_unused_key_is_python(self):
        repo = fixtures.make_repo(self.tmp / "p")
        self.write_claude(repo, {"env": {"NOTE": fixtures.MARKER}})
        out = self.ok(repo)
        self.assert_python(out, repo)
        self.assertIn(f"{repo}/.claude/settings.json doesn't call the guard", out["note"])

    def test_claude_empty_and_star_matchers_cover_edits(self):
        for matcher in (None, "", "*"):
            with self.subTest(matcher=matcher):
                repo = fixtures.make_repo(self.tmp / f"p{matcher!r}")
                doc = self.wired_doc()
                if matcher is None:
                    del doc["hooks"]["PreToolUse"][0]["matcher"]
                else:
                    doc["hooks"]["PreToolUse"][0]["matcher"] = matcher
                self.write_claude(repo, doc)
                self.assertEqual(self.ok(repo)["guard"], "standard")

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
        self.assert_python(self.ok(repo), repo)

    # codex

    def assert_codex_setup_stop(self, cwd):
        """Gate 2 (design §7d): a Codex child's hooks don't get the tab's env, so a standard project
        refuses it instead of reporting the guard as enforcing Owns."""
        self.assert_error(self.launch(cwd, "codex"), CODEX_SETUP)
        self.assertFalse(Path(self.settings).exists())

    def test_codex_in_standard_project_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p")
        fixtures.codex_config(self.codex_home, trusted=[repo])
        self.assert_codex_setup_stop(repo)

    def test_codex_in_standard_worktree_with_main_trusted_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p")
        wt = fixtures.add_worktree(repo, self.tmp / "wt")
        fixtures.codex_config(self.codex_home, trusted=[repo])
        self.assert_codex_setup_stop(wt)

    def test_claude_in_the_same_standard_project_is_standard(self):
        """The setup stop is Codex's alone: the same project still gives a Claude child the guard."""
        repo = fixtures.make_repo(self.tmp / "p")
        fixtures.codex_config(self.codex_home, trusted=[repo])
        self.assert_codex_setup_stop(repo)
        out = self.ok(repo)
        self.assertEqual(out["guard"], "standard")
        self.assertEqual(out["tab_args"], self.standard_env())

    def test_codex_only_parent_trusted_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p")
        fixtures.codex_config(self.codex_home, trusted=[self.tmp])
        self.assert_error(self.launch(repo, "codex"), f"fix the project: {repo} runs the guard from its codex hooks, "
                          f"but Codex doesn't trust {repo}")

    # The trust key forms of §7b r6 still count as trusted: an untrusted project would stop with
    # "Codex doesn't trust" before the setup stop.

    def test_codex_trust_key_with_tilde(self):
        repo = fixtures.make_repo(self.tmp / "p")
        fixtures.codex_config(self.codex_home, text='[projects."~/p"]\ntrust_level = "trusted"\n')
        self.env["HOME"] = str(self.tmp)
        self.assert_codex_setup_stop(repo)

    def test_codex_trust_key_through_symlink(self):
        repo = fixtures.make_repo(self.tmp / "p")
        link = self.tmp / "link"
        link.symlink_to(repo)
        fixtures.codex_config(self.codex_home, trusted=[link])
        self.assert_codex_setup_stop(repo)

    def test_codex_wired_without_copier_answers_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p", copier=False)
        fixtures.codex_config(self.codex_home, trusted=[repo])
        self.assert_error(self.launch(repo, "codex"), "fix the project: ")

    def test_codex_pre_tool_use_without_apply_patch_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p")
        doc = json.loads(fixtures.hook_file(True, "codex"))
        doc["hooks"]["PreToolUse"][0]["matcher"] = "Edit|Write"
        (repo / ".codex" / "hooks.json").write_text(json.dumps(doc))
        fixtures.codex_config(self.codex_home, trusted=[repo])
        self.assert_error(self.launch(repo, "codex"), f"fix the project: {repo} runs the guard from its codex hooks, "
                          f"but {repo}/.codex/hooks.json doesn't call the guard on apply_patch")

    def test_codex_plain_repo_is_none(self):
        repo = self.tmp / "plain"
        repo.mkdir()
        fixtures.git(repo, "init", "-q")
        fixtures.codex_config(self.codex_home, trusted=[repo])
        out = self.ok(repo, "codex")
        self.assert_none(out)
        self.assertIn("not a standard project", out["note"])

    def test_codex_worktree_wired_but_main_not_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p", codex=False)
        wt = fixtures.add_worktree(repo, self.tmp / "wt")
        fixtures.set_hooks(wt, codex=True)
        fixtures.codex_config(self.codex_home, trusted=[repo])
        self.assert_error(self.launch(wt, "codex"), f"fix the project: {wt} runs the guard from its codex hooks, "
                          f"but {repo}/.codex/hooks.json doesn't call the guard")

    def test_codex_main_wired_but_worktree_not_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p")
        wt = fixtures.add_worktree(repo, self.tmp / "wt")
        fixtures.set_hooks(wt, codex=False)
        fixtures.codex_config(self.codex_home, trusted=[repo])
        self.assert_error(self.launch(wt, "codex"), f"but {wt}/.codex/hooks.json doesn't call the guard")

    def test_codex_worktree_with_neither_wired_is_none(self):
        repo = fixtures.make_repo(self.tmp / "p", codex=False)
        wt = fixtures.add_worktree(repo, self.tmp / "wt")
        fixtures.codex_config(self.codex_home, trusted=[repo])
        out = self.ok(wt, "codex")
        self.assert_none(out)
        self.assertIn(f"{wt}/.codex/hooks.json doesn't call the guard", out["note"])

    def test_codex_unparseable_config_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p")
        fixtures.codex_config(self.codex_home, text="[projects\nnot toml")
        self.assert_error(self.launch(repo, "codex"), f"couldn't read {self.codex_home / 'config.toml'}")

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

    def test_unreadable_owns_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p")
        Path(self.owns).write_bytes(b"src/*.py\n\xff\xfe\n")
        self.assert_error(self.launch(repo), f"couldn't read the Owns file {self.owns}")
        if os.geteuid() != 0:  # root reads a mode-000 file anyway
            Path(self.owns).write_text("src/*.py\n")
            os.chmod(self.owns, 0)
            self.addCleanup(os.chmod, self.owns, 0o644)
            self.assert_error(self.launch(repo), f"couldn't read the Owns file {self.owns}")

    def test_python_older_than_3_13_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p")
        for version in ((3, 12, 9, "final", 0), (3, 10, 0, "final", 0)):
            with self.subTest(version=version):
                code = (f"import runpy, sys; sys.version_info = {version!r}; sys.argv = [{str(LAUNCHER)!r}] + sys.argv[1:]; "
                        f"runpy.run_path({str(LAUNCHER)!r}, run_name='__main__')")
                args = [sys.executable, "-c", code, "--cwd", str(repo), "--item", str(self.item), "--name", NAME,
                        "--kind", "claude", "--check", CHECK]
                r = subprocess.run(args, capture_output=True, text=True, env=self.env)
                self.assert_error(r, "3.13 or later")
                self.assertFalse(Path(self.settings).exists())

    def test_rejected_owns_forms_exit_2(self):
        repo = fixtures.make_repo(self.tmp / "p")
        for line in ("./src/a.py", "src/", "src/[^b].py"):
            with self.subTest(line=line):
                Path(self.owns).write_text(f"src/*.py\n{line}\n")
                self.assert_error(self.launch(repo), repr(line))

    def test_shell_strings(self):
        repo = fixtures.make_repo(self.tmp / "p", installed=False)
        check = "pnpm check && echo 'it''s done'"
        out = json.loads(self.launch(repo, check=check).stdout)
        self.assertEqual(shlex.split(out["tab_args_sh"]), out["tab_args"])
        self.assertIn(f"STANDARD_CHECK={check}", shlex.split(out["tab_args_sh"]))
        self.assertEqual(out["agent_args_sh"], "")
        self.assertEqual([shlex.split(c) for c in out["before_sh"]], [[c] for c in FROZEN])

    def test_python_settings_hook_gets_medrengard_home(self):
        """The generated guard command works with MEDRENGARD_HOME unset in the child (review round 1)."""
        repo = fixtures.make_repo(self.tmp / "p", claude=False)
        self.ok(repo)
        cmd = json.loads(Path(self.settings).read_text())["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        env = {k: v for k, v in self.env.items() if k != "MEDRENGARD_HOME"}
        payload = {"tool_name": "Write", "cwd": str(repo), "tool_input": {"file_path": self.stuck}}
        r = subprocess.run(["sh", "-c", cmd], input=json.dumps(payload), capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        payload["tool_input"]["file_path"] = str(repo / "README.md")
        r = subprocess.run(["sh", "-c", cmd], input=json.dumps(payload), capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 2)

    def test_python_stop_hook_runs_the_check_at_the_root(self):
        """After a `cd` into a subfolder, the generated Stop command still runs the check at the root (§7c)."""
        repo = fixtures.make_repo(self.tmp / "p", claude=False)
        sub = repo / "packages" / "x"
        sub.mkdir(parents=True)
        self.assertEqual(self.launch(repo, check="test -f README.md").returncode, 0)
        cmd = json.loads(Path(self.settings).read_text())["hooks"]["Stop"][0]["hooks"][0]["command"]
        payload = json.dumps({"cwd": str(sub), "stop_hook_active": False})
        r = subprocess.run(["sh", "-c", cmd], input=payload, capture_output=True, text=True, cwd=sub, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)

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
