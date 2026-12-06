"""check-on-stop.py run as a subprocess: JSON on stdin, a temp folder as cwd (design slice 1 seams)."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "hooks" / "check-on-stop.py"
STUCK = "/items/x/stuck-slice-1.md"


class CheckOnStopTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = tmp.name

    def run_hook(self, stdin, check="exit 3"):
        return subprocess.run([sys.executable, str(HOOK), check, STUCK], input=stdin,
                              capture_output=True, text=True, cwd=self.cwd)

    def stop(self, active, check="exit 3"):
        return self.run_hook(json.dumps({"cwd": self.cwd, "stop_hook_active": active}), check)

    def test_failing_check_blocks_and_names_stuck_file(self):
        r = self.stop(False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("exited 3", r.stderr)
        self.assertIn(STUCK, r.stderr)

    def test_second_stop_is_let_through(self):
        self.assertEqual(self.stop(True).returncode, 0)

    def test_passing_check_allows(self):
        self.assertEqual(self.stop(False, check="true").returncode, 0)

    def test_check_runs_in_payload_cwd(self):
        Path(self.cwd, "marker").write_text("")
        self.assertEqual(self.stop(False, check="test -f marker").returncode, 0)

    def test_empty_stdin_lets_stop_through(self):
        r = self.run_hook("")
        self.assertEqual(r.returncode, 0)
        self.assertIn("couldn't read", r.stderr)


if __name__ == "__main__":
    unittest.main()
