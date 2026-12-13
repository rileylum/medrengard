"""complexity.py on the real standard repo (design slice 1). Opt-in: MEDRENGARD_REAL=1.

Needs ~/dev/standard installed and built. Only check's own git-ignored files are written there.
"""
import json, os, subprocess, sys, unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent.parent / "hooks" / "complexity.py"
STANDARD = Path(os.path.expanduser("~/dev/standard"))


@unittest.skipUnless(os.environ.get("MEDRENGARD_REAL") == "1", "set MEDRENGARD_REAL=1 to measure ~/dev/standard")
class ComplexityRealTest(unittest.TestCase):
    def test_measures_standard(self):
        r = subprocess.run([sys.executable, str(SCRIPT), "--format", "json", "--base", "HEAD~1"], cwd=STANDARD,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertIs(out["supported"], True, out)
        self.assertRegex(out["base"], r"\A[0-9a-f]{40}\Z")


if __name__ == "__main__":
    unittest.main()
