"""The implement skill's text names the launcher and per-name stuck files, not the old inline wiring."""
import pathlib
import unittest

SKILL = pathlib.Path(__file__).resolve().parent.parent / "skills" / "implement" / "SKILL.md"


class ImplementSkillText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SKILL.read_text()

    def test_mentions_the_launcher(self):
        self.assertIn("slice-launch.py", self.text)

    def test_mentions_per_name_stuck_files(self):
        self.assertIn("stuck-", self.text)

    def test_lead_reads_every_stuck_file(self):
        self.assertIn("stuck*.md", self.text)

    def test_drops_multiedit(self):
        self.assertNotIn("MultiEdit", self.text)

    def test_drops_inline_python_hook_wiring(self):
        self.assertNotIn("guard-owns.py '", self.text)


if __name__ == "__main__":
    unittest.main()
