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

    # Review round 1 (design §7b)

    def test_uses_shell_ready_strings(self):
        for key in ("tab_args_sh", "agent_args_sh", "before_sh"):
            self.assertIn(key, self.text)

    def test_says_per_guard_truth_about_new_tests(self):
        self.assertNotIn("Either way, tests", self.text)
        self.assertIn("new tests and ADRs may be created", self.text)

    def test_documents_edits_outside_the_checkout(self):
        self.assertIn("allows edits outside the checkout", self.text)
        self.assertIn("bypass mode", self.text)

    def test_documents_lead_running_repo_code(self):
        self.assertIn("lifecycle scripts", self.text)


if __name__ == "__main__":
    unittest.main()
