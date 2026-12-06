"""guard-owns.py run as a subprocess: JSON on stdin, a temp folder as cwd (design slice 1 seams)."""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "hooks" / "guard-owns.py"
STUCK = "stuck-slice-1.md"


class GuardOwnsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.owns = self.tmp / "slice-1.owns"
        self.owns.write_text("# slice 1\nsrc/*.py\n\ntests/**\n")
        self.env = {k: v for k, v in os.environ.items() if k != "MEDRENGARD_HOME"}

    def run_hook(self, stdin, env=None, stuck=STUCK, root=None, pre=None):
        args = [str(self.owns)] + ([stuck] if stuck else []) + ([str(root)] if root else [])
        if pre:  # run the hook in-process after `pre`, e.g. to delete a stdlib method
            cmd = [sys.executable, "-c",
                   f"import runpy, sys; {pre}; sys.argv = [{str(HOOK)!r}] + sys.argv[1:]; "
                   f"runpy.run_path({str(HOOK)!r}, run_name='__main__')"] + args
        else:
            cmd = [sys.executable, str(HOOK)] + args
        return subprocess.run(cmd, input=stdin, capture_output=True, text=True,
                              cwd=self.repo, env=env or self.env)

    def edit(self, path, cwd=None, **kw):
        payload = {"tool_name": "Write", "cwd": str(cwd or self.repo), "tool_input": {"file_path": path}}
        return self.run_hook(json.dumps(payload), **kw)

    def test_star_matches_within_one_folder(self):
        self.assertEqual(self.edit("src/a.py").returncode, 0)

    def test_star_does_not_cross_folders(self):
        self.assertEqual(self.edit("src/sub/a.py").returncode, 2)

    def test_double_star_crosses_folders(self):
        self.assertEqual(self.edit("tests/x/y.py").returncode, 0)

    def test_absolute_path_inside_owns(self):
        self.assertEqual(self.edit(str(self.repo / "src" / "a.py")).returncode, 0)

    def test_outside_owns_names_stuck_file(self):
        r = self.edit("README.md")
        self.assertEqual(r.returncode, 2)
        self.assertIn("stuck-slice-1.md", r.stderr)

    def test_stuck_file_defaults_to_stuck_md(self):
        r = self.edit("README.md", stuck=None)
        self.assertEqual(r.returncode, 2)
        self.assertIn("stuck.md", r.stderr)

    def test_default_medrengard_home_is_allowed(self):
        r = self.edit(os.path.expanduser("~/.medrengard/x"))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_medrengard_home_env_is_allowed(self):
        home = self.tmp / "mhome"
        (home / "item").mkdir(parents=True)
        env = dict(self.env, MEDRENGARD_HOME=str(home))
        self.assertEqual(self.edit(str(home / "item" / "design.html"), env=env).returncode, 0)

    def test_parent_path_is_blocked(self):
        r = self.edit("../other/a.py")
        self.assertEqual(r.returncode, 2)
        self.assertIn(STUCK, r.stderr)

    def test_dotdot_named_file_in_repo_is_not_outside(self):
        self.owns.write_text("..x\n")
        self.assertEqual(self.edit("..x").returncode, 0)

    def test_empty_stdin_blocks(self):
        r = self.run_hook("")
        self.assertEqual(r.returncode, 2)
        self.assertIn("couldn't read its input", r.stderr)
        self.assertIn(STUCK, r.stderr)

    def test_no_file_path_allows(self):
        payload = {"tool_name": "Write", "cwd": str(self.repo), "tool_input": {}}
        self.assertEqual(self.run_hook(json.dumps(payload)).returncode, 0)

    # Review round 1 (design §7b)

    def test_missing_full_match_blocks(self):
        r = self.edit("README.md", pre="import pathlib; del pathlib.PurePath.full_match")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn(STUCK, r.stderr)
        r = self.edit("src/a.py", pre="import pathlib; del pathlib.PurePath.full_match")
        self.assertEqual(r.returncode, 2, r.stderr)

    def own_files_env(self):
        return dict(self.env, MEDRENGARD_HOME=str(self.tmp))  # the owns file sits under the home

    def test_own_owns_file_is_blocked(self):
        env = self.own_files_env()
        self.assertEqual(self.edit(str(self.tmp / "design.html"), env=env).returncode, 0)
        r = self.edit(str(self.owns), env=env)
        self.assertEqual(r.returncode, 2)
        self.assertIn(STUCK, r.stderr)

    def test_own_settings_file_is_blocked(self):
        r = self.edit(str(self.tmp / "slice-1.settings.json"), env=self.own_files_env())
        self.assertEqual(r.returncode, 2)
        self.assertIn(STUCK, r.stderr)

    def test_root_argument_beats_payload_cwd(self):
        sub = self.repo / "pkg"
        sub.mkdir()
        target = str(sub / "src" / "a.py")
        self.assertEqual(self.edit(target, cwd=sub).returncode, 0)  # no root: globs follow the cwd
        r = self.edit(target, cwd=sub, root=self.repo)
        self.assertEqual(r.returncode, 2)
        self.assertIn(STUCK, r.stderr)
        self.assertEqual(self.edit(str(self.repo / "src" / "a.py"), cwd=sub, root=self.repo).returncode, 0)

    def test_rejected_glob_forms(self):
        for line in ("./src/a.py", "src/", "src/[^b].py"):
            with self.subTest(line=line):
                self.owns.write_text(f"src/*.py\n{line}\n")
                r = self.edit("src/a.py")
                self.assertEqual(r.returncode, 2)
                self.assertIn(repr(line), r.stderr)
                self.assertIn(STUCK, r.stderr)

    # Review round 2 (design §7c)

    def test_sibling_guard_files_are_blocked(self):
        env = self.own_files_env()
        for name in ("slice-2.owns", "slice-2.settings.json", "fix-1.owns", "fix-1.settings.json"):
            with self.subTest(name=name):
                r = self.edit(str(self.tmp / name), env=env)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn(STUCK, r.stderr)
        for name in ("stuck-slice-1.md", "design.html", "sub/slice-2.owns"):
            with self.subTest(name=name):
                self.assertEqual(self.edit(str(self.tmp / name), env=env).returncode, 0)

    def test_non_utf8_owns_file_blocks(self):
        self.owns.write_bytes(b"src/*.py\n\xff\xfe\n")
        r = self.edit("src/a.py")
        self.assertEqual(r.returncode, 2)
        self.assertIn("couldn't read the Owns list", r.stderr)
        self.assertIn(STUCK, r.stderr)

    def test_rejected_glob_still_lets_the_stuck_file_be_written(self):
        self.owns.write_text("./src/a.py\n")
        home = self.tmp / "mhome"
        (home / "item").mkdir(parents=True)
        env = dict(self.env, MEDRENGARD_HOME=str(home))
        self.assertEqual(self.edit(str(home / "item" / STUCK), env=env).returncode, 0)


if __name__ == "__main__":
    unittest.main()
