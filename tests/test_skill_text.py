"""The implement skill's text names the launcher and per-name stuck files, not the old inline wiring; the
architecture doc states the same tampering line."""
import pathlib
import unittest

SKILL = pathlib.Path(__file__).resolve().parent.parent / "skills" / "implement" / "SKILL.md"
REVIEW_PACKET = SKILL.parent.parent / "review-packet" / "SKILL.md"
ARCHITECTURE = pathlib.Path(__file__).resolve().parent.parent / "docs" / "architecture.md"
README = pathlib.Path(__file__).resolve().parent.parent / "docs" / "README.md"
LAUNCHER = pathlib.Path(__file__).resolve().parent.parent / "hooks" / "slice-launch.py"


class ImplementSkillText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SKILL.read_text()

    def test_mentions_the_launcher(self):
        self.assertIn("slice-launch.py", self.text)

    def test_children_iterate_on_targeted_tests_and_run_the_full_check_once(self):
        self.assertIn("run only the tests your change touches", self.text)
        self.assertIn("full automated checks once, before committing", self.text)
        self.assertIn("then that slice's full checks once", self.text)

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

    # Gate 2 (design §7d), reversed by codex-children-standard-guard slice 3

    def test_codex_children_allowed_in_a_standard_project(self):
        self.assertNotIn("start Claude children only", self.text)
        self.assertNotIn("use `--kind claude`", self.text)
        self.assertNotIn("fix the setup", self.text)
        self.assertNotIn("trusted them in Codex's `/hooks`", self.text)
        self.assertIn("--no-daemon", self.text)

    def test_startup_prompt_is_a_preflight_stop(self):
        for text in ("stops at startup", "folder-trust prompt", "update prompt", "agent_not_ready"):
            self.assertIn(text, self.text)

    # codex-children-standard-guard slice 3

    def test_codex_canary(self):
        for text in ("canary", ".canary.prompt", ".canary.path", "not in this slice's Owns list"):
            self.assertIn(text, self.text)
        self.assertIn("A canary that got through is a stop", self.text)

    def test_codex_hook_review_is_a_hold_the_lead_never_answers(self):
        self.assertIn("hook review", self.text)
        self.assertIn("The lead never approves it and sends no keys to the tab", self.text)
        self.assertIn("A rejected hook or a closed tab is a stop", self.text)

    def test_lead_branches_and_commits_for_every_codex_child(self):
        self.assertIn("For every Codex child", self.text)
        self.assertIn("the lead branches before launch and commits after", self.text)
        self.assertIn("herdr agent wait <slug>-s<N>", self.text)

    def test_codex_fix_round_per_slice_branch(self):
        self.assertIn("fix-N-slice-K", self.text)
        self.assertIn("git rebase --update-refs --onto", self.text)
        self.assertIn("A rebase conflict is a stop", self.text)
        self.assertIn("counts rounds, not children", self.text)

    def test_quota_hand_off_to_codex_everywhere(self):
        self.assertIn("On a quota limit, hand the slice to Codex", " ".join(self.text.split()))
        self.assertNotIn("a quota limit is a stop", self.text)
        self.assertNotIn("where the launcher refuses Codex", self.text)

    def test_codex_shell_writes_are_a_known_limit(self):
        for text in (self.text, ARCHITECTURE.read_text()):
            self.assertIn("apply_patch", text)

    def test_architecture_no_longer_excludes_codex(self):
        text = ARCHITECTURE.read_text()
        self.assertNotIn("Codex children aren't started there yet", text)
        self.assertIn("--no-daemon", text)

    # codex-children-standard-guard review round 1 (fix 1)

    def test_codex_fix_child_rulings_go_in_the_design(self):
        codex_fix = self.text.split("**Codex fix child**", 1)[1].split("## ", 1)[0]
        self.assertIn("Ruling (fix N)", codex_fix)

    def test_lead_stages_only_owns_for_a_codex_child(self):
        # Review round 2 replaced round 1's pathspec staging with the launcher's path check.
        self.assertNotIn("add -A", self.text)
        self.assertNotIn(":(glob)", self.text)
        self.assertIn("--owns-check", self.text)
        self.assertIn("--owns-sha256 <.owns_sha256>", self.text)
        self.assertIn("add -- <.paths_sh>", self.text)
        self.assertIn("outside Owns", self.text)

    def test_stop_catches_shell_writes(self):
        for text in (self.text, ARCHITECTURE.read_text()):
            self.assertNotIn("not its shell writes", text)
            self.assertNotIn("and so are Codex's shell writes", text)
            self.assertIn("integrity", text)
        self.assertIn("approve all of the guard's hooks", self.text)

    def test_waits_on_a_codex_child_without_until_idle(self):
        self.assertNotIn("--until idle", self.text)
        self.assertIn("blocked", self.text)

    def test_hook_review_waits_for_the_users_word(self):
        self.assertIn("word in chat", self.text)

    def test_existing_slice_branch_is_reused(self):
        self.assertIn("If the slice's branch already exists", self.text)

    def test_fix_rebase_moves_other_branches(self):
        self.assertIn("a tag, not a branch", self.text)

    def test_canary_prompt_sent_pre_quoted(self):
        self.assertIn(".canary.prompt_sh", self.text)
        self.assertNotIn("shell-quoted>", self.text)

    # codex-children-standard-guard review round 2 (fix 2)

    def test_slice_prompt_is_sent_with_wait(self):
        self.assertEqual(self.text.count("'/implement <item folder> slice N' --wait"), 1)
        self.assertEqual(self.text.count("'$implement <item folder> slice N' --wait"), 1)
        self.assertNotIn("'/implement <item folder> slice N'\n", self.text)
        self.assertNotIn("'$implement <item folder> slice N'\n", self.text)

    def test_codex_branch_names_its_base_for_slice_1(self):
        self.assertIn("<previous slice's branch, or the default branch for slice 1>", self.text)

    def test_launch_prints_owns_sha256(self):
        self.assertIn("`owns_sha256`", self.text)

    def test_owns_check_in_the_codex_fix_round(self):
        fix = self.text.split("## Fix", 1)[1]
        self.assertIn("--name fix-N-slice-K", fix)
        self.assertNotIn("porcelain", fix)

    def test_stop_check_runs_outside_the_sandbox_is_a_known_limit(self):
        self.assertIn("the guard's Stop check runs outside Codex's sandbox, with the user's permissions",
                      " ".join(self.text.split()))

    def test_architecture_names_the_owns_check(self):
        text = ARCHITECTURE.read_text()
        self.assertIn("--owns-check", text)
        self.assertNotIn("stages only Owns", text)

    # codex-children-standard-guard review round 3 (fix 3)

    def test_lead_stages_with_literal_pathspecs(self):
        # A checked path such as src/* or :docs/x is a pathspec to plain git add (round 3, For you 1).
        self.assertEqual(self.text.count("git --literal-pathspecs -C <.root> add -- <.paths_sh>"), 2)
        self.assertNotIn("git -C <.root> add", self.text)
        launcher = LAUNCHER.read_text()
        self.assertIn("git --literal-pathspecs -C <root> add -- <paths_sh>", launcher)
        self.assertNotIn("git -C <root> add", launcher)

    def test_item_folder_rewrites_are_a_known_limit(self):
        limits = " ".join(self.text.split("Known limits under that line", 1)[1].split("\n\n", 1)[0].split())
        self.assertIn("`design.html`", limits)
        self.assertIn("review files", limits)

    def test_check_can_write_git(self):
        # The child's tools can't write .git; the check runs its code with the user's permissions (For you 4).
        flat = " ".join(self.text.split())
        self.assertNotIn("The child never touches `.git`", flat)
        self.assertIn("can write `.git`", flat)
        launcher = " ".join(LAUNCHER.read_text().split())
        self.assertNotIn(".git read-only,", launcher)
        self.assertNotIn("keeps .git read-only.", launcher)
        self.assertIn("which can write .git", launcher)

    def test_owns_check_matcher_named_as_python(self):
        flat = " ".join(self.text.split())
        self.assertNotIn("the guard's `full_match` rule", flat)
        self.assertIn("Python's `full_match`, at least as strict as the guard's `matchesGlob` on the cases checked",
                      flat)
        self.assertNotIn("the guard's rule", " ".join(LAUNCHER.read_text().split()))

    # codex-children-standard-guard Gate 2 (fix 4)

    def test_codex_children_are_prompted_with_dollar_implement(self):
        # Codex 0.175.0: "/implement" is an unrecognized command; "$implement" is its skill mention.
        claude_block = self.text.split("build the herdr arguments:", 1)[1].split("For a Codex child the loop", 1)[0]
        self.assertIn("herdr agent prompt <slug>-s<N> '/implement <item folder> slice N' --wait", claude_block)
        self.assertNotIn("$implement", claude_block)
        codex_block = self.text.split("For a Codex child the loop", 1)[1].split("```", 2)[1]
        self.assertIn("herdr agent prompt <slug>-s<N> '$implement <item folder> slice N' --wait", codex_block)
        self.assertNotIn("/implement", codex_block)
        fix = self.text.split("## Fix", 1)[1]
        self.assertIn("`$implement <item folder> fix-N-slice-K <review file>`", fix)
        self.assertNotIn("/implement <item folder> fix-N-slice-K", self.text)
        # Claude's fix child keeps /implement.
        self.assertIn("`/implement <item folder> fix-N <review file>` and nothing else", fix)
        flat = " ".join(self.text.split())
        self.assertIn("Prompt the child with `/implement <item folder> slice N` (a Codex child:"
                      " `$implement <item folder> slice N`", flat)

    def test_codex_children_do_not_escalate_for_the_network(self):
        # The sandbox denies every socket, loopback included; the lead's rerun outside it is the full run.
        flat = " ".join(self.text.split())
        for phrase in (
            "Your sandbox has no network, loopback included",
            "CODEX_SANDBOX_NETWORK_DISABLED=1",
            "Never ask to run a check outside the sandbox for that",
            "name the tests it skipped or that failed only for the network",
            "Your rerun is the check's full run",
            "If it fails, write stuck.md with its output and stop: no commit",
            "A failure only for the network is not one to fix or to stop for.",
        ):
            self.assertIn(phrase, flat)
        # The lead's rerun unsets the variable in its shell, so every command of a compound check
        # (`pnpm check && pnpm test`) runs without it; `env -u` covered only the first command.
        self.assertIn("Rerun the slice's check as `unset CODEX_SANDBOX_NETWORK_DISABLED; <check>`", flat)
        self.assertNotIn("env -u CODEX_SANDBOX_NETWORK_DISABLED", flat)
        self.assertNotIn("fail loudly", flat)
        # The child text applies to Codex fix children too, and fix step 4's rerun is the full run.
        fix = " ".join(self.text.split("## Fix", 1)[1].split("## `stuck.md`", 1)[0].split())
        self.assertIn("full run", fix)
        self.assertIn("rerun slice K's check as `unset CODEX_SANDBOX_NETWORK_DISABLED; <check>`", fix)
        self.assertIn("network", fix.split("**Codex fix child**", 1)[1])

    # skills-use-quality-report slice 2

    def test_children_run_the_complexity_script_after_each_change(self):
        flat = " ".join(self.text.split())
        step_6 = flat.split("6. While you build", 1)[1].split("7. Commit", 1)[0]
        self.assertIn("After each change that passes its tests, run `python3 ~/dev/medrengard/hooks/complexity.py`",
                      step_6)
        # Mid-stack the report covers the slices below too, which aren't this child's to change
        self.assertIn("the functions this stack changed so far, earlier slices included", step_6)
        self.assertIn("Look again only at those in your Owns", step_6)
        # Advice, not a gate
        self.assertIn("or says the project can't measure it, and then you carry on", step_6)
        self.assertIn("not a number to chase, and never a reason to stop or to fail", step_6)

    def test_both_fix_children_run_the_complexity_script(self):
        flat = " ".join(self.text.split())
        fix, codex_fix = flat.split("**Fix child**", 1)[1].split("## `stuck.md`", 1)[0].split("**Codex fix child**", 1)
        for paragraph in (fix, codex_fix):
            self.assertIn("the complexity script after each change that passes its tests, as step 6 says", paragraph)


class ReviewPacketSkillText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        flat = " ".join(REVIEW_PACKET.read_text().split())
        cls.evidence = flat.split("5. **Evidence:**", 1)[1].split("6. **Findings:**", 1)[0]

    def test_evidence_carries_the_complexity_output_verbatim(self):
        self.assertIn("hooks/complexity.py", self.evidence)
        self.assertIn("insert its output verbatim", self.evidence)
        self.assertIn("clean checkout of the top slice", self.evidence)
        self.assertIn("if the project can't measure it, the script's one line, as it prints it", self.evidence)
        self.assertIn("it is advice, not a verdict", self.evidence)

    def test_evidence_says_what_the_complexity_output_trusts_and_misses(self):
        # Review round 2 (For you a and b): as built, and said plainly
        self.assertIn("the project's own installed `check`", self.evidence)
        self.assertIn("a clean `git status` doesn't vouch for", self.evidence)
        self.assertIn("run with the same trust as the project's checks", self.evidence)
        self.assertIn("unnamed functions show only when a file's count of them changes, so one can grow while the "
                      'text says "no changed functions"', self.evidence)


class Docs(unittest.TestCase):
    def test_readme_no_longer_says_codex_children_are_refused(self):
        self.assertNotIn("refuse Codex children", " ".join(README.read_text().split()))

    def test_architecture_names_the_sandbox_network_variable(self):
        self.assertIn("CODEX_SANDBOX_NETWORK_DISABLED", ARCHITECTURE.read_text())


if __name__ == "__main__":
    unittest.main()


class ResearchSkillText(unittest.TestCase):
    """Research asks what already provides a capability before design builds it (fallow mutation was missed, 2026-12-15)."""

    def test_standing_question_covers_installed_tools_and_the_standard_library(self):
        text = (SKILL.parent.parent / "research" / "SKILL.md").read_text()
        self.assertIn("What already provides", text)
        self.assertIn("standard library", text)
        self.assertIn("commands and subcommands", text)
