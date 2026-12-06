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

    def run_hook(self, stdin, env=None, stuck=STUCK):
        args = [sys.executable, str(HOOK), str(self.owns)] + ([stuck] if stuck else [])
        return subprocess.run(args, input=stdin, capture_output=True, text=True,
                              cwd=self.repo, env=env or self.env)

    def edit(self, path, **kw):
        payload = {"tool_name": "Write", "cwd": str(self.repo), "tool_input": {"file_path": path}}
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


if __name__ == "__main__":
    unittest.main()
