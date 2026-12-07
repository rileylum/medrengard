"""The implement skill's text names the launcher and per-name stuck files, not the old inline wiring; the
architecture doc states the same tampering line."""
import pathlib
import unittest

SKILL = pathlib.Path(__file__).resolve().parent.parent / "skills" / "implement" / "SKILL.md"
ARCHITECTURE = pathlib.Path(__file__).resolve().parent.parent / "docs" / "architecture.md"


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

    # Review round 2 (design §7c)

    def test_untrusted_wired_codex_is_a_stop_not_none(self):
        self.assertNotIn("Otherwise it runs unguarded", self.text)
        self.assertIn("A wired standard project that Codex doesn't trust is never", self.text)

    def test_children_never_run_in_a_bypass_mode(self):
        self.assertIn("Children never run in a bypass permission mode", self.text)

    def test_no_sub_agent_fallback_under_the_standard_guard(self):
        self.assertIn("Never use it for a child the launcher puts under the standard guard", self.text)

    def test_states_the_tampering_line(self):
        for text in (self.text, ARCHITECTURE.read_text()):
            self.assertIn("keep honest children on their slice", text)
            self.assertIn("tampering through Bash is out of", text)

    # Gate 2 (design §7d)

    def test_no_codex_child_in_a_standard_project(self):
        self.assertIn("In a standard project, start Claude children only", self.text)
        self.assertIn("fix the setup", self.text)
        self.assertIn("use `--kind claude`", self.text)
        self.assertNotIn("trusted them in Codex's `/hooks`", self.text)

    def test_startup_prompt_is_a_preflight_stop(self):
        for text in ("stops at startup", "folder-trust prompt", "update prompt", "agent_not_ready"):
            self.assertIn(text, self.text)


if __name__ == "__main__":
    unittest.main()
