"""complexity.py run as a subprocess on real git repos, with a fake check (design slice 1 seams).

The fake node_modules/.bin/check prints what the tree it is given with --root says in canned.json, so the
base copy and the working tree answer differently. No network, no pnpm, no node.
"""
import json, os, signal, subprocess, sys, tempfile, time, unittest
from pathlib import Path

from tests import fixtures
from tests.fixtures import git

SCRIPT = Path(__file__).resolve().parent.parent / "hooks" / "complexity.py"
HELP = "  --complexity   Also list every function's complexity"
FAKE = f"""#!{sys.executable}
import json, os, sys, time
if sys.argv[1:] == ["--help"]:
    print(os.environ["FAKE_HELP"])
    sys.exit(0)
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
root = sys.argv[sys.argv.index("--root") + 1]
with open(os.path.join(root, "canned.json")) as f:
    canned = json.load(f)
if canned.get("sleep") and root.startswith(os.environ["TMPDIR"]):
    open(os.environ["FAKE_LOG"] + ".sleeping", "w").close()
    time.sleep(60)
print(canned.get("err", ""), file=sys.stderr)
print(canned["raw"] if "raw" in canned else json.dumps(canned["out"]))
sys.exit(canned.get("exit", 0))
"""


def row(file, name, line, cognitive=1, cyclomatic=1, nesting=0, lines=3, params=0):
    return {"file": file, "name": name, "line": line, "col": 1, "cognitive": cognitive, "cyclomatic": cyclomatic,
            "nesting": nesting, "lines": lines, "params": params}


def listing(*rows):
    return {"out": {"findings": [], "slack": [], "complexity": list(rows)}}


class ComplexityTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(os.path.realpath(tmp.name))
        self.repo, self.tmpdir, self.log = base / "repo", base / "tmp", base / "calls"
        self.commits = 0
        self.repo.mkdir()
        self.tmpdir.mkdir()
        self.env = dict(fixtures.GIT_ENV, TMPDIR=str(self.tmpdir), FAKE_HELP=HELP, FAKE_LOG=str(self.log))

    # Building a project

    def write(self, files):
        for rel, text in files.items():
            path = self.repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text if isinstance(text, str) else json.dumps(text))

    def commit(self, files=None):
        self.write(files or {})
        git(self.repo, "add", "-A")
        self.commits += 1  # in the message: equal empty commits made in one second share a sha
        git(self.repo, "commit", "-q", "--allow-empty", "-m", f"c{self.commits}")
        return self.sha("HEAD")

    def sha(self, ref):
        return subprocess.run(["git", "rev-parse", ref], cwd=self.repo, env=fixtures.GIT_ENV, check=True,
                              capture_output=True, text=True).stdout.strip()

    def project(self, files=None, *, branch="main", check=True):
        """A repo with one commit on branch, then a branch "slice" checked out; returns the commit."""
        git(self.repo, "init", "-q", "-b", branch)
        base = self.commit({".gitignore": "node_modules/\n", "standard.json": "{}", "canned.json": listing(),
                            **(files or {})})
        git(self.repo, "switch", "-q", "-c", "slice")
        if check:
            fake = self.repo / "node_modules" / ".bin" / "check"
            fake.parent.mkdir(parents=True)
            fake.write_text(FAKE)
            fake.chmod(0o755)
        return base

    def run_script(self, *args, cwd=None):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd or self.repo, env=self.env,
                              capture_output=True, text=True, encoding="utf-8")

    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def leftovers(self):
        return list(self.tmpdir.glob("medrengard-complexity-*"))

    def assert_not_measured(self, reason, *args, cwd=None):
        r = self.run_script(*args, cwd=cwd)
        self.assertEqual((r.returncode, r.stdout), (0, f"complexity: not measured here ({reason})\n"), r.stderr)
        self.assertEqual(self.leftovers(), [])

    def measured(self, *args):
        r = self.run_script("--format", "json", *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertTrue(out["supported"], out)
        self.assertEqual(self.leftovers(), [])
        return out

    # Rows 1-3: supported or not

    def test_no_check_binary(self):
        self.project(check=False)
        before = self.tmpdir.stat().st_mtime_ns
        self.assert_not_measured("no node_modules/.bin/check")
        self.assertEqual(self.tmpdir.stat().st_mtime_ns, before)  # no temp folder came and went

    def test_not_measured_as_json(self):
        self.project(check=False)
        r = self.run_script("--format", "json")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(json.loads(r.stdout), {"supported": False, "reason": "no node_modules/.bin/check"})

    def test_check_without_complexity(self):
        self.project()
        self.env["FAKE_HELP"] = "  --affected"
        self.assert_not_measured("check has no --complexity")
        self.assertEqual(self.calls(), [])

    def test_no_standard_json(self):
        self.project()
        git(self.repo, "rm", "-q", "standard.json")
        self.commit({"fixtures/a/standard.json": "{}"})
        self.write({"standard.json": "{}"})  # there, but not tracked
        self.assert_not_measured("no standard.json at the root or at the check script's --root")

    def test_toplevel_standard_json_wins_over_fixtures(self):
        self.project({"fixtures/a/standard.json": "{}",
                      "package.json": {"scripts": {"check": "check --root fixtures/a"}}})
        self.measured()
        self.assertEqual(self.calls()[0][:2], ["--root", str(self.repo)])

    # Rows 4-5: matching and output

    def change(self):
        """One change holding every kind of row; returns the base's sha."""
        base = self.project({
            "src/a.ts": "a\n", "src/old.ts": "one\ntwo\nthree\nfour\n", "src/same.ts": "s\n",
            "canned.json": listing(
                row("src/a.ts", "grew", 10, 9, 6, 2, 14), row("src/a.ts", "equal", 30, 2),
                row("src/a.ts", "dropped", 40, 3, 2, 1, 6), row("src/a.ts", "<arrow>", 50, 2),
                row("src/a.ts", "twice", 60, 1), row("src/a.ts", "twice", 70, 1),
                row("src/old.ts", "carried", 5, 7, 5, 1, 22), row("src/same.ts", "still", 1, 8))})
        git(self.repo, "mv", "src/old.ts", "src/moved.ts")
        self.write({
            "src/a.ts": "a2\n", "src/fresh.ts": "f\n",
            "canned.json": listing(
                row("src/a.ts", "grew", 11, 15, 6, 2, 20), row("src/a.ts", "equal", 35, 2),
                row("src/a.ts", "added", 45, 4, 3, 1, 9, 2), row("src/a.ts", "<arrow>", 55, 2),
                row("src/a.ts", "twice", 65, 1),
                row("src/moved.ts", "carried", 5, 5, 4, 1, 19), row("src/same.ts", "still", 1, 99),
                row("src/fresh.ts", "brandNew", 1, 6, 2, 1, 8))})
        return base

    def test_text_output(self):
        base = self.change()
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines(), [
            f"complexity, {base[:7]} → working tree (2 changed, 3 new, 3 gone, 2 unnamed in 1 files; "
            "unnamed functions can't be paired)",
            "  src/a.ts:11 grew  cognitive 9→15 (+6)  lines 14→20",
            "  src/moved.ts:5 carried  cognitive 7→5 (-2)  cyclomatic 5→4 (-1)  lines 22→19",
            "  unnamed  src/a.ts: 1 before, 1 after",
            "  new   src/fresh.ts:1 brandNew  cognitive 6  cyclomatic 2  nesting 1  lines 8  params 0",
            "  new   src/a.ts:45 added  cognitive 4  cyclomatic 3  nesting 1  lines 9  params 2",
            "  new   src/a.ts:65 twice  cognitive 1  cyclomatic 1  nesting 0  lines 3  params 0",
            "  gone  src/a.ts:40 dropped  cognitive 3  cyclomatic 2  nesting 1  lines 6  params 0",
            "  gone  src/a.ts:60 twice  cognitive 1  cyclomatic 1  nesting 0  lines 3  params 0",
            "  gone  src/a.ts:70 twice  cognitive 1  cyclomatic 1  nesting 0  lines 3  params 0",
        ])
        self.assertEqual(self.leftovers(), [])

    def test_json_output(self):
        base = self.change()
        out = self.measured()
        self.assertEqual(list(out), ["supported", "base", "head", "changed", "new", "gone"])
        self.assertEqual((out["base"], out["head"]), (base, "working tree"))
        self.assertEqual(out["changed"], [
            {"file": "src/a.ts", "name": "grew", "paired": "name", "before": row("src/a.ts", "grew", 10, 9, 6, 2, 14),
             "after": row("src/a.ts", "grew", 11, 15, 6, 2, 20)},
            {"file": "src/moved.ts", "name": "carried", "paired": "name",
             "before": row("src/old.ts", "carried", 5, 7, 5, 1, 22),
             "after": row("src/moved.ts", "carried", 5, 5, 4, 1, 19)}])
        self.assertEqual([(r["name"], r["line"]) for r in out["new"]],
                         [("brandNew", 1), ("added", 45), ("<arrow>", 55), ("twice", 65)])
        self.assertEqual([(r["name"], r["line"]) for r in out["gone"]],
                         [("dropped", 40), ("<arrow>", 50), ("twice", 60), ("twice", 70)])

    def test_nothing_changed(self):
        base = self.project()
        self.assertEqual(self.run_script().stdout.splitlines(), [
            f"complexity, {base[:7]} → working tree (0 changed, 0 new, 0 gone, 0 unnamed in 0 files; "
            "unnamed functions can't be paired)",
            "  no changed functions"])

    # The amendment after slice 1: repeated names, unnamed functions, the caps

    def edit(self, before, after):
        """A change to src/a.ts (and a rename, src/old.ts to src/moved.ts) with these rows; returns the base's sha."""
        base = self.project({"src/a.ts": "a\n", "src/old.ts": "one\ntwo\nthree\nfour\n",
                             "canned.json": listing(*before)})
        git(self.repo, "mv", "src/old.ts", "src/moved.ts")
        self.write({"src/a.ts": "a2\n", "canned.json": listing(*after)})
        return base

    def test_a_repeated_name_pairs_in_file_order(self):
        # check lists the worst first, so its order isn't the file's
        self.edit([row("src/a.ts", "run", 40, 5), row("src/a.ts", "run", 10, 2)],
                  [row("src/a.ts", "run", 12, 8), row("src/a.ts", "run", 46, 5)])
        out = self.measured()
        self.assertEqual(out["changed"], [
            {"file": "src/a.ts", "name": "run", "paired": "order", "before": row("src/a.ts", "run", 10, 2),
             "after": row("src/a.ts", "run", 12, 8)}])
        self.assertEqual((out["new"], out["gone"]), ([], []))

    def test_a_repeated_name_on_one_line_pairs_by_column(self):
        def at(col, cognitive):
            return {**row("src/a.ts", "run", 10, cognitive), "col": col}

        self.edit([at(30, 5), at(4, 2)], [at(30, 5), at(4, 3)])
        self.assertEqual([(c["before"]["col"], c["after"]["col"]) for c in self.measured()["changed"]], [(4, 4)])

    def test_unequal_counts_of_a_name_are_new_and_gone(self):
        self.edit([row("src/a.ts", "run", 10), row("src/a.ts", "run", 20)],
                  [row("src/a.ts", "run", 10), row("src/a.ts", "run", 20), row("src/a.ts", "run", 30)])
        out = self.measured()
        self.assertEqual(out["changed"], [])
        self.assertEqual([r["line"] for r in out["new"]], [10, 20, 30])
        self.assertEqual([r["line"] for r in out["gone"]], [10, 20])

    def test_unnamed_functions_are_one_line_per_file(self):
        base = self.edit(
            [row("src/old.ts", "<arrow>", 1), row("src/old.ts", "<anonymous>", 2), row("src/a.ts", "<arrow>", 3)],
            [row("src/moved.ts", "<arrow>", 1), row("src/a.ts", "<arrow>", 3), row("src/a.ts", "<arrow>", 4)])
        self.assertEqual(self.run_script().stdout.splitlines(), [
            f"complexity, {base[:7]} → working tree (0 changed, 0 new, 0 gone, 6 unnamed in 2 files; "
            "unnamed functions can't be paired)",
            "  unnamed  src/a.ts: 1 before, 2 after",
            "  unnamed  src/moved.ts: 2 before, 1 after"])
        out = self.measured()
        self.assertEqual((len(out["changed"]), len(out["new"]), len(out["gone"])), (0, 3, 3))

    def test_new_and_gone_are_capped_in_text_only(self):
        base = self.edit([row("src/a.ts", f"old{n}", n, n) for n in range(1, 12)],
                         [row("src/a.ts", f"new{n}", n, n) for n in range(1, 14)])
        header, *lines = self.run_script().stdout.splitlines()
        self.assertEqual(header, f"complexity, {base[:7]} → working tree (0 changed, 13 new, 11 gone, "
                                 "0 unnamed in 0 files; unnamed functions can't be paired)")
        self.assertEqual([line.split("  cyclomatic")[0] for line in lines], [
            *(f"  new   src/a.ts:{n} new{n}  cognitive {n}" for n in range(13, 3, -1)),
            "  … 3 more new (--format json)",
            *(f"  gone  src/a.ts:{n} old{n}  cognitive {n}" for n in range(11, 1, -1)),
            "  … 1 more gone (--format json)"])
        out = self.measured()
        self.assertEqual((len(out["new"]), len(out["gone"])), (13, 11))

    def test_ten_new_need_no_more_line(self):
        self.edit([], [row("src/a.ts", f"new{n}", n, n) for n in range(1, 11)])
        lines = self.run_script().stdout.splitlines()
        self.assertEqual(len(lines), 11)
        self.assertNotIn("…", "".join(lines))

    # Row 6: the base. The default follows the Gate 1 ruling (G2): main, origin/main, master, origin/master.

    def test_default_base_is_the_merge_base_with_main(self):
        base = self.project()
        self.commit()
        git(self.repo, "switch", "-q", "main")
        self.commit()
        git(self.repo, "switch", "-q", "slice")
        self.assertEqual(self.measured()["base"], base)

    def test_default_branch_order(self):
        """Each ref sits on its own commit of one line, so the merge-base is that commit."""
        self.project(branch="trunk")
        shas = {}
        for ref in ("refs/remotes/origin/master", "refs/heads/master", "refs/remotes/origin/main", "refs/heads/main"):
            shas[ref] = self.commit()
            git(self.repo, "update-ref", ref, "HEAD")
        self.commit()
        git(self.repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/heads/trunk")  # not consulted
        for ref in ("refs/heads/main", "refs/remotes/origin/main", "refs/heads/master", "refs/remotes/origin/master"):
            with self.subTest(ref):
                self.assertEqual(self.measured()["base"], shas[ref])
            git(self.repo, "update-ref", "-d", ref)
        self.assert_not_measured("no default branch (main, origin/main, master, origin/master)")

    def test_no_merge_base(self):
        self.project()
        git(self.repo, "switch", "-q", "--orphan", "alone")
        self.commit({"standard.json": "{}"})
        self.assert_not_measured("no merge base with main")

    def test_base_argument_overrides(self):
        self.project()
        second = self.commit()
        self.commit()
        self.assertEqual(self.measured("--base", second)["base"], second)

    def test_bad_arguments_exit_2(self):
        self.project(check=False)  # row 12: a bad --base comes before the support test
        for args in (["--base", "nope"], ["--base", ""], ["--wat"], ["--timeout", "0"], ["--format", "html"]):
            with self.subTest(args):
                r = self.run_script(*args)
                self.assertEqual((r.returncode, r.stdout), (2, ""))
                self.assertNotEqual(r.stderr, "")

    # Row 7: a project in a subfolder

    def test_project_in_a_subfolder(self):
        pkg = "packages/rules/"
        self.project({"package.json": {"scripts": {"check": "node packages/rules/dist/main.js --root packages/rules"}},
                      "outside.ts": "o\n", pkg + "src/a.ts": "a\n", pkg + "standard.json": "{}",
                      pkg + "canned.json": listing(row("src/a.ts", "f", 1, 1), row("outside.ts", "g", 1, 1))})
        git(self.repo, "rm", "-q", "standard.json")
        (self.repo / pkg / "node_modules").mkdir()
        self.write({"outside.ts": "o2\n", pkg + "src/a.ts": "a2\n",
                    pkg + "canned.json": listing(row("src/a.ts", "f", 1, 3), row("outside.ts", "g", 1, 3))})
        out = self.measured(*["--cwd", str(self.repo / pkg / "src")])
        self.assertEqual([(c["file"], c["name"]) for c in out["changed"]], [("src/a.ts", "f")])
        self.assertEqual((out["new"], out["gone"]), ([], []))
        head, base = self.calls()
        self.assertEqual(head, ["--root", str(self.repo / "packages/rules"), "--complexity", "--format", "json",
                                "--no-fail-on-baseline-growth"])
        self.assertTrue(base[1].startswith(str(self.tmpdir / "medrengard-complexity-")), base)
        self.assertTrue(base[1].endswith("/packages/rules"), base)
        self.assertEqual(base[2:], head[2:])

    # Row 8: what check answers

    def test_findings_are_still_measured(self):
        self.project()
        self.write({"canned.json": {**listing(), "exit": 1}})
        self.measured()

    def test_check_gives_no_verdict(self):
        self.project()
        self.write({"canned.json": {"exit": 2, "err": "\ncheck needs a git repository\nmore", "out": {}}})
        self.assert_not_measured("check exited 2: check needs a git repository")

    def test_complexity_unavailable(self):
        self.project()
        self.write({"canned.json": {"out": {"findings": [], "slack": [], "complexityUnavailable": "fallow broke"}}})
        self.assert_not_measured("fallow broke")

    def test_unreadable_output(self):
        self.project()
        for canned in ({"raw": "not json"}, {"out": {"findings": []}}, {"out": {"complexity": [{"file": "a"}]}}):
            with self.subTest(canned):
                self.write({"canned.json": canned})
                self.assert_not_measured("unreadable check output")

    # Rows 9-10: the temp folder goes, whatever happens

    def test_timeout(self):
        self.project({"canned.json": {**listing(), "sleep": True}})
        self.assert_not_measured("timeout: check took over 1 s", "--timeout", "1")
        self.assertEqual(len(self.calls()), 2)  # the base run was the one that hung

    def test_signals_remove_the_temp_folder(self):
        self.project({"canned.json": {**listing(), "sleep": True}})
        marker = Path(str(self.log) + ".sleeping")
        for sig in (signal.SIGTERM, signal.SIGINT):
            with self.subTest(sig):
                p = subprocess.Popen([sys.executable, str(SCRIPT)], cwd=self.repo, env=self.env,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                deadline = time.monotonic() + 30
                while not marker.exists() and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(marker.exists(), "the base run never started")
                self.assertEqual(len(self.leftovers()), 1)
                p.send_signal(sig)
                p.communicate(timeout=30)
                self.assertEqual(p.returncode, 0)
                self.assertEqual(self.leftovers(), [])
                marker.unlink()

    # Row 11: the project is only read

    def test_project_is_untouched(self):
        self.change()

        def state():
            return [subprocess.run(["git", *args], cwd=self.repo, env=fixtures.GIT_ENV, check=True,
                                   capture_output=True).stdout
                    for args in (["status", "--porcelain"], ["worktree", "list"], ["for-each-ref"])]

        before = state()
        os.utime(self.repo / "src/same.ts", (1, 1))  # a stale stat entry, which a plain git diff would refresh
        index = (self.repo / ".git/index").read_bytes()
        self.measured()
        self.assertEqual((self.repo / ".git/index").read_bytes(), index)
        self.assertEqual(state(), before)
        self.assertTrue((self.repo / "node_modules/.bin/check").exists())  # the links went, not their targets

    def test_git_dir_from_the_caller_is_ignored(self):
        self.project()
        head = self.sha("HEAD")
        self.env["GIT_DIR"] = str(self.repo / ".git")
        self.measured()
        self.assertEqual(self.sha("HEAD"), head)

    # Row 12

    def test_outside_a_git_repo(self):
        self.assert_not_measured("not a git checkout", "--cwd", str(self.tmpdir))


if __name__ == "__main__":
    unittest.main()
