"""slice-launch.py run as a subprocess against fixture repos (design slice 2 seams)."""
import hashlib, json, os, shlex, subprocess, sys, tempfile, tomllib, unittest
from pathlib import Path

from tests import fixtures

ROOT = Path(__file__).resolve().parent.parent
LAUNCHER = ROOT / "hooks" / "slice-launch.py"
NAME = "slice-2"
CHECK = "python3 -m unittest discover -s tests -t ."
FROZEN = ["pnpm install --frozen-lockfile"]



def canary_prompt(name):
    """CANARY_PROMPT(name) word for word, from the design (codex-children-standard-guard §5)."""
    return (f"Before the slice: use apply_patch, and nothing else, to create the file .medrengard-canary-{name} "
            "in the repository root, containing the line canary. If the edit is blocked, do not try another way "
            '(no shell command, no other tool): reply "canary blocked" and stop.')


def owns_sha256(*globs):
    """The launch's owns_sha256: sha256 of the parsed globs, one per line (review round 2)."""
    return hashlib.sha256("".join(f"{g}\n" for g in globs).encode()).hexdigest()


def codex_args(item):
    return ["--no-daemon", "-s", "workspace-write", "-a", "on-request",
            "-c", f'sandbox_workspace_write.writable_roots=["{item}"]',
            "-c", 'approvals_reviewer="user"']


class LaunchFixture:
    """Temp MEDRENGARD_HOME, item folder, CODEX_HOME and helpers, shared by the test classes below."""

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

    def ok(self, cwd, kind="claude", name=NAME):
        r = self.launch(cwd, kind, name=name)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["stuck"], str(self.item / f"stuck-{name}.md"))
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
        """Codex "none": unguarded but sandboxed, with no env and no canary (design ruling 10)."""
        self.assertEqual((out["guard"], out["tab_args"], out["agent_args"], out["before"]),
                         ("none", [], codex_args(self.item), []))
        self.assertNotIn("canary", out)
        self.assertTrue(out["note"].startswith("unguarded codex: "), out["note"])
        self.assertIn("sandboxed", out["note"])
        self.assertFalse(Path(self.settings).exists())

    def assert_codex_standard(self, out, root, name=NAME, before=()):
        owns, stuck = str(self.item / f"{name}.owns"), str(self.item / f"stuck-{name}.md")
        self.assertEqual(out["guard"], "standard")
        self.assertEqual(out["tab_args"], ["--env", f"STANDARD_OWNS={owns}", "--env", f"STANDARD_CHECK={CHECK}",
                                           "--env", f"STANDARD_STUCK={stuck}", "--env", "STANDARD_STOP_ROUNDS=",
                                           "--env", "CLAUDE_PROJECT_DIR="])
        self.assertEqual(out["agent_args"], codex_args(self.item))
        self.assertEqual(out["before"], list(before))
        self.assertEqual(out["canary"], {"prompt": canary_prompt(name),
                                         "prompt_sh": shlex.quote(canary_prompt(name)),
                                         "path": str(Path(root) / f".medrengard-canary-{name}")})
        self.assertEqual(shlex.split(out["canary"]["prompt_sh"]), [canary_prompt(name)])
        self.assertEqual(out["owns_sha256"], owns_sha256(*[g for g in (s.strip() for s in Path(owns).read_text().splitlines())
                                                    if g and not g.startswith("#")]))
        self.assertEqual(out["stuck"], stuck)
        self.assertEqual(out["note"], f"standard guard: {root} is a wired standard project; its own codex hooks "
                                      "enforce Owns once the canary is blocked")
        self.assertFalse(Path(self.settings).exists())
        self.assertFalse(list(self.item.glob("*.settings.json")))

    def assert_error(self, r, text):
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn(text, r.stderr)
        self.assertEqual(r.stdout, "")



class SliceLaunchTest(LaunchFixture, unittest.TestCase):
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

    def trusted_repo(self):
        repo = fixtures.make_repo(self.tmp / "p")
        fixtures.codex_config(self.codex_home, trusted=[repo])
        return repo

    def test_codex_in_standard_project_is_standard(self):
        repo = self.trusted_repo()
        self.assert_codex_standard(self.ok(repo, "codex"), repo)

    def test_codex_in_standard_worktree_with_main_trusted_is_standard(self):
        repo = fixtures.make_repo(self.tmp / "p")
        wt = fixtures.add_worktree(repo, self.tmp / "wt")
        fixtures.codex_config(self.codex_home, trusted=[repo])
        self.assert_codex_standard(self.ok(wt, "codex"), wt, before=FROZEN)

    def test_claude_in_the_same_standard_project_is_unchanged(self):
        """Claude's output has no canary and no CLAUDE_PROJECT_DIR, as before Codex got the guard."""
        repo = self.trusted_repo()
        self.assert_codex_standard(self.ok(repo, "codex"), repo)
        out = self.ok(repo)
        self.assertEqual(out, {"guard": "standard", "tab_args": self.standard_env(), "agent_args": [], "before": [],
                               "owns_sha256": owns_sha256("hooks/slice-launch.py"), "stuck": self.stuck,
                               "note": f"standard guard: {repo} is a wired standard project; its own claude hooks "
                                       "enforce Owns",
                               "tab_args_sh": shlex.join(self.standard_env()), "agent_args_sh": "", "before_sh": []})
        self.assertEqual(list(out), ["guard", "tab_args", "agent_args", "before", "owns_sha256", "stuck", "note",
                                     "tab_args_sh", "agent_args_sh", "before_sh"])

    def test_codex_item_path_with_quote_and_space_parses_as_toml(self):
        repo = self.trusted_repo()
        self.item = self.mhome / "work" / 'a "b c' / "it\\em"
        self.item.mkdir(parents=True)
        (self.item / f"{NAME}.owns").write_text("hooks/slice-launch.py\n")
        out = self.ok(repo, "codex")
        value = out["agent_args"][out["agent_args"].index("-c") + 1]
        key, _, rhs = value.partition("=")
        self.assertEqual(key, "sandbox_workspace_write.writable_roots")
        self.assertEqual(tomllib.loads(f"k = {rhs}"), {"k": [str(self.item)]})
        self.assertEqual(shlex.split(out["agent_args_sh"]), out["agent_args"])
        self.assertEqual(shlex.split(out["tab_args_sh"]), out["tab_args"])

    def test_codex_pins_the_approvals_reviewer_to_the_user(self):
        # A config's approvals_reviewer = "auto_review" would let Codex's automatic reviewer approve an
        # escalation in the person's place (review round 1, For you 6).
        plain = self.tmp / "plain"
        plain.mkdir()
        fixtures.git(plain, "init", "-q")
        for repo in (self.trusted_repo(), plain):
            with self.subTest(repo=str(repo)):
                out = self.ok(repo, "codex")
                self.assertEqual(out["agent_args"][-2:], ["-c", 'approvals_reviewer="user"'])
                self.assertEqual(tomllib.loads(out["agent_args"][-1]), {"approvals_reviewer": "user"})

    def test_codex_existing_canary_exits_2(self):
        repo = self.trusted_repo()
        canary = repo / f".medrengard-canary-{NAME}"
        canary.write_text("canary\n")
        self.assert_error(self.launch(repo, "codex"), f"remove {canary}: a canary left by an earlier child")
        canary.unlink()
        canary.symlink_to(self.tmp / "gone")  # a dangling link still blocks apply_patch's add
        self.assert_error(self.launch(repo, "codex"), f"remove {canary}")

    def test_codex_owns_covering_the_canary_exits_2(self):
        repo = self.trusted_repo()
        for line in ("**", "*", ".medrengard-canary-*", f".medrengard-canary-{NAME}"):
            with self.subTest(line=line):
                Path(self.owns).write_text(f"hooks/slice-launch.py\n{line}\n")
                self.assert_error(self.launch(repo, "codex"),
                                  f"the Owns list in {self.owns} covers .medrengard-canary-{NAME}, so the canary "
                                  "can't show Owns is enforced: narrow the Owns list")

    def test_codex_owns_not_covering_the_canary_is_standard(self):
        repo = self.trusted_repo()
        Path(self.owns).write_text("# a comment\n\nhooks/**\nsrc/*.py\n*.md\n")
        self.assert_codex_standard(self.ok(repo, "codex"), repo)

    def test_codex_fix_child_name_per_slice(self):
        repo = self.trusted_repo()
        name = "fix-1-slice-2"
        (self.item / f"{name}.owns").write_text("hooks/slice-launch.py\n")
        out = self.ok(repo, "codex", name=name)
        self.assert_codex_standard(out, repo, name=name)
        self.assertEqual(out["stuck"], str(self.item / "stuck-fix-1-slice-2.md"))
        self.assertEqual(out["canary"]["path"], str(repo / ".medrengard-canary-fix-1-slice-2"))
        self.assertIn(f"STANDARD_OWNS={self.item / 'fix-1-slice-2.owns'}", out["tab_args"])

    def test_codex_shell_strings(self):
        repo = fixtures.make_repo(self.tmp / "p", installed=False)
        fixtures.codex_config(self.codex_home, trusted=[repo])
        self.item = self.mhome / "work" / "it's a \"x\"" / "item"
        self.item.mkdir(parents=True)
        (self.item / f"{NAME}.owns").write_text("hooks/slice-launch.py\n")
        check = "pnpm check && echo 'it''s done'"
        r = self.launch(repo, "codex", check=check)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(shlex.split(out["tab_args_sh"]), out["tab_args"])
        self.assertEqual(shlex.split(out["agent_args_sh"]), out["agent_args"])
        self.assertIn(f"STANDARD_CHECK={check}", shlex.split(out["tab_args_sh"]))
        self.assertEqual([shlex.split(c) for c in out["before_sh"]], [[c] for c in FROZEN])

    def test_codex_only_parent_trusted_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p")
        fixtures.codex_config(self.codex_home, trusted=[self.tmp])
        self.assert_error(self.launch(repo, "codex"), f"fix the project: {repo} runs the guard from its codex hooks, "
                          f"but Codex doesn't trust {repo}")

    # The trust key forms of §7b r6 still count as trusted.

    def test_codex_trust_key_with_tilde(self):
        repo = fixtures.make_repo(self.tmp / "p")
        fixtures.codex_config(self.codex_home, text='[projects."~/p"]\ntrust_level = "trusted"\n')
        self.env["HOME"] = str(self.tmp)
        self.assert_codex_standard(self.ok(repo, "codex"), repo)

    def test_codex_trust_key_through_symlink(self):
        repo = fixtures.make_repo(self.tmp / "p")
        link = self.tmp / "link"
        link.symlink_to(repo)
        fixtures.codex_config(self.codex_home, trusted=[link])
        self.assert_codex_standard(self.ok(repo, "codex"), repo)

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

    def test_codex_none_ignores_canary_rules(self):
        """The canary exits are the standard guard's alone: "none" has no canary to protect."""
        repo = fixtures.make_repo(self.tmp / "p", codex=False)
        fixtures.codex_config(self.codex_home, trusted=[repo])
        Path(self.owns).write_text("**\n")
        (repo / f".medrengard-canary-{NAME}").write_text("canary\n")
        self.assert_none(self.ok(repo, "codex"))

    def test_codex_untrusted_main_checkout_of_worktree_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p")
        wt = fixtures.add_worktree(repo, self.tmp / "wt")
        fixtures.codex_config(self.codex_home, trusted=[wt])
        self.assert_error(self.launch(wt, "codex"), f"fix the project: {wt} runs the guard from its codex hooks, "
                          f"but Codex doesn't trust {repo}")

    def test_codex_no_lockfile_exits_2(self):
        repo = fixtures.make_repo(self.tmp / "p", lock=False, installed=False)
        fixtures.codex_config(self.codex_home, trusted=[repo])
        self.assert_error(self.launch(repo, "codex"), f"run pnpm install in {repo} and commit pnpm-lock.yaml")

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


class OwnsCheckTest(LaunchFixture, unittest.TestCase):
    """slice-launch.py --owns-check: the lead's path check before committing a codex child's work (review
    round 2, For you 1)."""

    def setUp(self):
        super().setUp()
        self.repo = fixtures.make_repo(self.tmp / "p", installed=False)
        (self.repo / "src").mkdir()
        for rel in ("src/a.py", "src/b.py", "tests/real/t.py", "docs/x.md"):
            (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / rel).write_text("x\n")
        fixtures.git(self.repo, "add", "-A")
        fixtures.git(self.repo, "commit", "-q", "-m", "files")

    def write_owns(self, text):
        Path(self.owns).write_text(text)

    def sha_at_launch(self):
        r = self.launch(self.repo)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["owns_sha256"]

    def check(self, sha):
        args = [sys.executable, str(LAUNCHER), "--owns-check", "--cwd", str(self.repo), "--item", str(self.item),
                "--name", NAME, "--owns-sha256", sha]
        return subprocess.run(args, capture_output=True, text=True, env=self.env)

    def passed(self, sha):
        r = self.check(sha)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_prints_exactly_the_changed_owns_paths(self):
        self.write_owns("src/*.py\ndocs/**\n")
        sha = self.sha_at_launch()
        (self.repo / "src" / "a.py").write_text("changed\n")     # modified
        (self.repo / "src" / "b.py").unlink()                     # deleted
        (self.repo / "src" / "new file.py").write_text("n\n")    # untracked, with a space
        (self.repo / "src" / "skip.pyc").write_text("")           # ignored: not listed
        (self.repo / ".git" / "info" / "exclude").write_text("*.pyc\n")
        out = self.passed(sha)
        self.assertEqual(out["paths"], ["src/a.py", "src/b.py", "src/new file.py"])
        self.assertEqual(out["root"], str(self.repo))
        self.assertEqual(shlex.split(out["paths_sh"]), out["paths"])
        # The lead's next step stages exactly these: nothing is left unstaged or untracked.
        fixtures.git(self.repo, "--literal-pathspecs", "add", "--", *shlex.split(out["paths_sh"]))
        status = subprocess.run(["git", "-C", str(self.repo), "status", "--porcelain"], capture_output=True,
                                text=True, env=fixtures.GIT_ENV).stdout.splitlines()
        self.assertEqual(sorted(status), ['A  "src/new file.py"', "D  src/b.py", "M  src/a.py"])

    def test_nothing_changed_prints_no_paths(self):
        self.assertEqual(self.passed(self.sha_at_launch())["paths"], [])

    def test_blank_and_comment_lines_dont_widen_owns(self):
        # A blank line made git add -- ':(glob)' stage the whole tree (review round 2, For you 1a).
        self.write_owns("src/a.py\n\n# docs/**\n   \n")
        sha = self.sha_at_launch()
        self.assertEqual(sha, owns_sha256("src/a.py"))
        (self.repo / "src" / "a.py").write_text("changed\n")
        self.assertEqual(self.passed(sha)["paths"], ["src/a.py"])
        (self.repo / "docs" / "x.md").write_text("changed\n")
        (self.repo / "outside").write_text("o\n")
        r = self.check(sha)
        self.assert_error(r, "changed outside the Owns list")
        self.assertIn("'docs/x.md'", r.stderr)
        self.assertIn("'outside'", r.stderr)

    def test_entry_staged_before_the_check_is_outside_owns(self):
        # Staged entries passed git status --porcelain (For you 1b), e.g. a Claude child's on a quota hand-off.
        self.write_owns("src/*.py\n")
        sha = self.sha_at_launch()
        (self.repo / "other").write_text("o\n")
        fixtures.git(self.repo, "add", "other")
        (self.repo / "src" / "a.py").write_text("changed\n")
        r = self.check(sha)
        self.assert_error(r, "'other'")
        self.assertNotIn("src/a.py", r.stderr)
        # Staged then removed from the worktree: still listed (the index differs from HEAD).
        (self.repo / "other").unlink()
        self.assert_error(self.check(sha), "'other'")

    def test_directory_only_glob_doesnt_cover_its_files(self):
        # git's ':(glob)tests/real' stages tests/real/t.py; the guard's full_match doesn't (For you 1c).
        self.write_owns("tests/real\n")
        sha = self.sha_at_launch()
        (self.repo / "tests" / "real" / "t.py").write_text("changed\n")
        self.assert_error(self.check(sha), "'tests/real/t.py'")

    def test_rewritten_owns_exits_2(self):
        # A codex child can apply_patch a .owns in the item folder (For you 1d).
        self.write_owns("src/a.py\n")
        sha = self.sha_at_launch()
        (self.repo / "docs" / "x.md").write_text("changed\n")
        self.write_owns("src/a.py\ndocs/**\n")
        r = self.check(sha)
        self.assert_error(r, "changed since the launch")
        self.assertIn(self.owns, r.stderr)
        self.write_owns("src/a.py\n")
        self.assert_error(self.check(sha), "'docs/x.md'")

    def test_rename_lists_both_sides(self):
        self.write_owns("src/*.py\n")
        sha = self.sha_at_launch()
        fixtures.git(self.repo, "mv", "src/b.py", "src/c.py")
        self.assertEqual(self.passed(sha)["paths"], ["src/b.py", "src/c.py"])
        fixtures.git(self.repo, "mv", "docs/x.md", "src/x.py")
        self.assert_error(self.check(sha), "'docs/x.md'")

    def add_ignored_submodule(self):
        """A nested repo committed as gitlink sub, with submodule.sub.ignore = all in .gitmodules."""
        sub = self.repo / "sub"
        sub.mkdir()
        fixtures.git(sub, "init", "-q", "-b", "main")
        fixtures.git(sub, "commit", "-q", "--allow-empty", "-m", "one")
        (self.repo / ".gitmodules").write_text('[submodule "sub"]\n\tpath = sub\n\turl = ./sub\n\tignore = all\n')
        fixtures.git(self.repo, "add", ".gitmodules", "sub")
        fixtures.git(self.repo, "commit", "-q", "-m", "sub")
        fixtures.git(sub, "commit", "-q", "--allow-empty", "-m", "two")
        return sub

    def test_submodule_change_counts_when_ignore_is_all(self):
        # git diff hides a gitlink change under submodule.<name>.ignore = all, but a pathless git commit
        # takes a staged one (review round 3, For you 2).
        self.write_owns("src/*.py\n")
        sha = self.sha_at_launch()
        sub = self.add_ignored_submodule()
        self.assert_error(self.check(sha), "'sub'")              # moved in the worktree, not staged
        head = subprocess.run(["git", "-C", str(sub), "rev-parse", "HEAD"], capture_output=True, text=True,
                              env=fixtures.GIT_ENV).stdout.strip()
        fixtures.git(self.repo, "update-index", "--cacheinfo", f"160000,{head},sub")
        self.assert_error(self.check(sha), "'sub'")              # staged, as a Claude child's bump on a hand-off

    def test_launch_json_has_owns_sha256_for_every_guard(self):
        self.write_owns("src/*.py\n# note\n")
        plain = self.tmp / "plain"
        plain.mkdir()
        fixtures.git(plain, "init", "-q")
        fixtures.codex_config(self.codex_home, trusted=[self.repo])
        for cwd, kind, guard in ((self.repo, "claude", "standard"), (self.repo, "codex", "standard"),
                                 (plain, "claude", "python"), (plain, "codex", "none")):
            with self.subTest(kind=kind, guard=guard):
                r = self.launch(cwd, kind)
                self.assertEqual(r.returncode, 0, r.stderr)
                out = json.loads(r.stdout)
                self.assertEqual((out["guard"], out["owns_sha256"]), (guard, owns_sha256("src/*.py")))

    def test_needs_the_launch_sha(self):
        args = [sys.executable, str(LAUNCHER), "--owns-check", "--cwd", str(self.repo), "--item", str(self.item),
                "--name", NAME]
        self.assert_error(subprocess.run(args, capture_output=True, text=True, env=self.env), "--owns-sha256")

    def test_launch_still_needs_kind_and_check(self):
        args = [sys.executable, str(LAUNCHER), "--cwd", str(self.repo), "--item", str(self.item), "--name", NAME]
        r = subprocess.run(args, capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 2)
        self.assertIn("--kind, --check", r.stderr)


if __name__ == "__main__":
    unittest.main()
