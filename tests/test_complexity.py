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
import json, os, subprocess, sys, time
if sys.argv[1:] == ["--help"]:
    print(os.environ["FAKE_HELP"])
    sys.exit(0)
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
root = sys.argv[sys.argv.index("--root") + 1]
with open(os.path.join(root, "canned.json")) as f:
    canned = json.load(f)
if canned.get("sleep") and root.startswith(os.environ["TMPDIR"]):
    subprocess.Popen(["sleep", "60"])  # as check runs fallow
    with open(os.environ["FAKE_LOG"] + ".pid", "w") as f:
        f.write(str(os.getpid()))
    os.rename(f.name, os.environ["FAKE_LOG"] + ".sleeping")
    time.sleep(60)
if canned.get("only_existing"):
    canned["out"]["complexity"] = [r for r in canned["out"]["complexity"] if os.path.exists(os.path.join(root, r["file"]))]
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
            self.install_check()
        return base

    def install_check(self):
        fake = self.repo / "node_modules" / ".bin" / "check"
        fake.parent.mkdir(parents=True)
        fake.write_text(FAKE)
        fake.chmod(0o755)

    def run_script(self, *args, cwd=None):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd or self.repo, env=self.env,
                              capture_output=True, text=True, encoding="utf-8")

    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def leftovers(self):
        return list(self.tmpdir.glob("medrengard-complexity-*"))

    def assert_check_is_gone(self):
        """The hung check's process group, the fake and its sleep, ends (a killed process may linger a moment)."""
        marker = Path(str(self.log) + ".sleeping")
        group = int(marker.read_text())
        marker.unlink()
        deadline = time.monotonic() + 10
        try:
            while time.monotonic() < deadline:
                os.killpg(group, 0)
                time.sleep(0.02)
            os.killpg(group, signal.SIGKILL)
        except ProcessLookupError:
            return
        self.fail("check's process group is still there")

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

        self.edit([at(30, 5), at(4, 2)], [at(4, 3), at(30, 5)])  # each side lists them in another order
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

    # Review round 1: what counts as changed, and the noise (text only)

    def test_any_one_metric_makes_a_change(self):
        base = self.edit([row("src/a.ts", name, n, 2, 2, 2, 9, 2) for n, name in enumerate("abcde", 1)],
                         [row("src/a.ts", "a", 1, 3, 2, 2, 9, 2), row("src/a.ts", "b", 2, 2, 3, 2, 9, 2),
                          row("src/a.ts", "c", 3, 2, 2, 3, 9, 2), row("src/a.ts", "d", 4, 2, 2, 2, 9, 3),
                          row("src/a.ts", "e", 5, 2, 2, 2, 10, 2)])
        self.assertEqual([c["name"] for c in self.measured()["changed"]], list("abcde"))
        self.assertEqual(self.run_script().stdout.splitlines(), [
            f"complexity, {base[:7]} → working tree (5 changed, 0 new, 0 gone, 0 unnamed in 0 files; "
            "unnamed functions can't be paired)",
            "  src/a.ts:1 a  cognitive 2→3 (+1)",
            "  src/a.ts:2 b  cyclomatic 2→3 (+1)",
            "  src/a.ts:3 c  nesting 2→3",
            "  src/a.ts:4 d  params 2→3",
            "  1 functions changed only in length"])

    def test_text_sorts_by_cognitive_then_cyclomatic_and_folds_length(self):
        before = [row("src/a.ts", name, n, 5, 5) for n, name in enumerate(("long1", "less", "same", "more", "top"), 1)]
        self.edit([*before, row("src/a.ts", "long2", 6)],
                  [row("src/a.ts", "long1", 1, 5, 5, lines=4), row("src/a.ts", "less", 2, 5, 4),
                   row("src/a.ts", "same", 3, 5, 5, 1), row("src/a.ts", "more", 4, 5, 8),
                   row("src/a.ts", "top", 5, 6, 4), row("src/a.ts", "long2", 6, lines=2)])
        header, *lines = self.run_script().stdout.splitlines()
        self.assertIn("(6 changed, ", header)
        self.assertEqual(lines, [
            "  src/a.ts:5 top  cognitive 5→6 (+1)  cyclomatic 5→4 (-1)",
            "  src/a.ts:4 more  cyclomatic 5→8 (+3)",
            "  src/a.ts:3 same  nesting 0→1",
            "  src/a.ts:2 less  cyclomatic 5→4 (-1)",
            "  2 functions changed only in length"])
        # JSON keeps its own order, and the functions that only changed in length
        self.assertEqual([c["name"] for c in self.measured()["changed"]],
                         ["top", "long1", "less", "same", "more", "long2"])

    def test_equal_unnamed_counts_get_no_line(self):
        base = self.edit([row("src/a.ts", "<arrow>", 1)], [row("src/a.ts", "<arrow>", 2)])
        self.assertEqual(self.run_script().stdout.splitlines(), [
            f"complexity, {base[:7]} → working tree (0 changed, 0 new, 0 gone, 2 unnamed in 1 files; "
            "unnamed functions can't be paired)",
            "  no changed functions"])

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
        for args in (["--base", "nope"], ["--base", ""], ["--wat"], ["--timeout", "0"], ["--max-base-mb", "0"],
                     ["--format", "html"]):
            with self.subTest(args):
                r = self.run_script(*args)
                self.assertEqual((r.returncode, r.stdout), (2, ""))
                self.assertNotEqual(r.stderr, "")

    # Row 7: a project in a subfolder

    def test_project_in_a_subfolder(self):
        pkg = "packages/rules/"
        self.project({"package.json": {"scripts": {"check": "node packages/rules/dist/main.js --root packages/rules"}},
                      "outside.ts": "o\n", pkg + "src/a.ts": "a\n", pkg + "standard.json": "{}",
                      pkg + "canned.json": listing(row("src/a.ts", "f", 1, 1), row("src/a.ts", "h", 5),
                                                   row("outside.ts", "g", 1, 1))})
        git(self.repo, "rm", "-q", "standard.json")
        (self.repo / pkg / "node_modules").mkdir()
        self.write({"outside.ts": "o2\n", pkg + "src/a.ts": "a2\n",
                    pkg + "canned.json": listing(row("src/a.ts", "f", 1, 3), row("src/a.ts", "i", 5),
                                                 row("src/a.ts", "<arrow>", 9), row("outside.ts", "g", 1, 3))})
        out = self.measured(*["--cwd", str(self.repo / pkg / "src")])
        head, base = self.calls()
        # Paths start at the checkout's root, not at check's --root
        self.assertEqual(out["changed"], [
            {"file": pkg + "src/a.ts", "name": "f", "paired": "name", "before": row(pkg + "src/a.ts", "f", 1, 1),
             "after": row(pkg + "src/a.ts", "f", 1, 3)}])
        self.assertEqual(out["new"], [row(pkg + "src/a.ts", "i", 5), row(pkg + "src/a.ts", "<arrow>", 9)])
        self.assertEqual(out["gone"], [row(pkg + "src/a.ts", "h", 5)])
        self.assertEqual([line.split("  cognitive")[0] for line in self.run_script().stdout.splitlines()[1:]], [
            "  packages/rules/src/a.ts:1 f",
            "  unnamed  packages/rules/src/a.ts: 0 before, 1 after",
            "  new   packages/rules/src/a.ts:5 i",
            "  gone  packages/rules/src/a.ts:5 h"])
        self.assertEqual(head, ["--root", str(self.repo / "packages/rules"), "--complexity", "--format", "json",
                                "--no-fail-on-baseline-growth"])
        self.assertTrue(base[1].startswith(str(self.tmpdir / "medrengard-complexity-")), base)
        self.assertTrue(base[1].endswith("/packages/rules"), base)
        self.assertEqual(base[2:], head[2:])

    def test_absolute_root_in_the_check_script(self):
        pkg = "packages/rules/"
        self.project({pkg + "standard.json": "{}", pkg + "src/a.ts": "a\n",
                      pkg + "canned.json": listing(row("src/a.ts", "f", 1, 1))})
        git(self.repo, "rm", "-q", "standard.json")
        self.write({"package.json": {"scripts": {"check": f"check --root {self.repo}/packages/rules"}},
                    pkg + "src/a.ts": "a2\n", pkg + "canned.json": listing(row("src/a.ts", "f", 1, 3))})
        self.assertEqual([c["file"] for c in self.measured()["changed"]], [pkg + "src/a.ts"])
        head, base = self.calls()
        self.assertEqual(head[1], str(self.repo / "packages/rules"))
        self.assertTrue(base[1].startswith(str(self.tmpdir)), base)

    def test_root_outside_the_checkout(self):
        other = self.repo.parent / "other"
        fixtures.make_repo(other)
        (other / "standard.json").write_text("{}")
        git(other, "add", "-A")
        self.project()
        git(self.repo, "rm", "-q", "standard.json")
        for root in (str(other), "../other"):
            with self.subTest(root):
                self.write({"package.json": {"scripts": {"check": f"check --root {root}"}}})
                self.assert_not_measured("no standard.json at the root or at the check script's --root")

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

    # Review round 1: the base copy, and a git that fails

    def test_export_ignored_files_are_in_the_base(self):
        """git archive would leave them out: the edited one's functions all new, the deleted one's not gone."""
        rows = [row("src/a.ts", "f", 1, 1), row("src/a.ts", "same", 9), row("src/b.ts", "g", 1)]
        self.project({".gitattributes": "src/** export-ignore\n", "src/a.ts": "a\n", "src/b.ts": "b\n",
                      "canned.json": {**listing(*rows), "only_existing": True}})
        git(self.repo, "rm", "-q", "src/b.ts")
        self.write({"src/a.ts": "a2\n", "canned.json": {
            **listing(row("src/a.ts", "f", 1, 4), row("src/a.ts", "same", 9)), "only_existing": True}})
        out = self.measured()
        self.assertEqual([c["name"] for c in out["changed"]], ["f"])
        self.assertEqual((out["new"], [r["name"] for r in out["gone"]]), ([], ["g"]))

    def test_a_symlinked_folder_in_the_base_gets_no_node_modules(self):
        victim = self.repo.parent / "victim"
        victim.mkdir()
        self.project(check=False)
        (self.repo / "web").symlink_to(victim)
        base = self.commit()
        (self.repo / "web").unlink()
        self.commit({"web/a.ts": "a\n"})
        self.install_check()
        (self.repo / "web/node_modules").mkdir()
        self.measured("--base", base)
        self.assertEqual(list(victim.iterdir()), [])

    def test_no_file_monitor_in_the_base_copy(self):
        """A user's core.fsmonitor would start one there, which outlives the folder."""
        monitor, log = self.repo.parent / "monitor", self.repo.parent / "monitored"
        monitor.write_text(f"#!/bin/sh\npwd >> '{log}'\nprintf '1\\0/\\0'\n")
        monitor.chmod(0o755)
        self.project()
        self.env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.fsmonitor", GIT_CONFIG_VALUE_0=str(monitor))
        self.measured()
        self.assertEqual(set(log.read_text().split()), {str(self.repo)})  # git diff, in the project itself

    def test_base_too_large(self):
        base = self.project({"big.bin": "x" * 1_000_001})
        git(self.repo, "rm", "-q", "big.bin")
        self.commit()
        before = self.tmpdir.stat().st_mtime_ns
        self.assert_not_measured("base too large", "--max-base-mb", "1")
        self.assertEqual(self.tmpdir.stat().st_mtime_ns, before)  # nothing was made there
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.measured("--max-base-mb", "2")["base"], base)

    def test_git_failure_is_the_quiet_line(self):
        self.project()
        tree = self.sha("main^{tree}")
        self.commit({"src/a.ts": "a\n"})
        (self.repo / ".git/objects" / tree[:2] / tree[2:]).unlink()  # git diff can't read the base
        r = self.run_script()
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertRegex(r.stdout, r"\Acomplexity: not measured here \(\S.*\)\n\Z")

    # Rows 9-10: the temp folder goes, whatever happens

    def test_timeout(self):
        self.project({"canned.json": {**listing(), "sleep": True}})
        self.assert_not_measured("timeout: check took over 1 s", "--timeout", "1")
        self.assertEqual(len(self.calls()), 2)  # the base run was the one that hung
        self.assert_check_is_gone()

    def test_signals_remove_the_temp_folder(self):
        self.project({"canned.json": {**listing(), "sleep": True}})
        marker = Path(str(self.log) + ".sleeping")
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGQUIT):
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
                self.assert_check_is_gone()

    # Row 11: the project is only read

    def test_project_is_untouched(self):
        self.change()

        def state():
            return [subprocess.run(["git", *args], cwd=self.repo, env=fixtures.GIT_ENV, check=True,
                                   capture_output=True).stdout
                    for args in (["status", "--porcelain"], ["worktree", "list"], ["for-each-ref"])]

        before = state()
        # Settings that could make writing the temporary index touch the project
        git(self.repo, "config", "core.splitIndex", "true")
        hook = self.repo / ".git/hooks/post-index-change"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text(f'#!/bin/sh\necho ran >> "{self.log}.hook"\n')
        hook.chmod(0o755)
        inside = sorted((self.repo / ".git").rglob("*"))
        os.utime(self.repo / "src/same.ts", (1, 1))  # a stale stat entry, which a plain git diff would refresh
        index = (self.repo / ".git/index").read_bytes()
        self.measured()
        self.assertEqual((self.repo / ".git/index").read_bytes(), index)
        self.assertEqual(sorted((self.repo / ".git").rglob("*")), inside)
        self.assertFalse(Path(str(self.log) + ".hook").exists(), "the project's hook ran")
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
