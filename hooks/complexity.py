#!/usr/bin/env python3
"""How the complexity of the functions a change touched moved since the base: advice, never a gate.

Usage: python3 complexity.py [--cwd DIR] [--base REF] [--format text|json] [--timeout SECONDS]
                             [--max-base-mb MB]
  --cwd          the checkout to measure (default "."); its git toplevel is used
  --base         the commit to compare with; default: the merge-base of HEAD and the first that resolves
                 of main, origin/main, master, origin/master (the order check's own --affected uses)
  --format       text (default) or json
  --timeout      seconds each run of check may take, and git's part: copying the base and listing the changed
                 files (default 300)
  --max-base-mb  the largest base to copy, as the sum of its files' sizes (default 500); one of over 200,000
                 files and folders isn't copied either

Runs the checkout's own node_modules/.bin/check --complexity on the working tree and on a copy of the
base, then prints the functions of the changed files that changed, are new or are gone, with paths from
the checkout's root. The copy is in a temp folder (medrengard-complexity-*) with a git repo of its own, so
the project's .git is only read, and no filter (Git LFS's, say) or hook runs on it; this needs git 2.41.
Nothing is fetched: a partial clone that lacks part of the base isn't measured, and none is by a git before
2.45.1, which would fetch. The folder is removed at the end, on a timeout and on SIGTERM, SIGINT, SIGHUP and
SIGQUIT too; one that a SIGKILL left is removed by the first run an hour later.

A before and an after function pair only when the file is the same (or renamed, by git's -M) and the name
isn't <arrow> or <anonymous> and occurs equally often in that file on each side; a repeated name pairs in
file order. The rest are new or gone. Text folds the functions that changed only in length into one line,
counts the unnamed ones of each file where the count moved (where it didn't, one can grow unseen), and lists
the 10 worst new and the 10 worst gone; --format json lists every one, and says how each changed pair was
"paired": by "name" (it occurs once) or by "order".

A function that check couldn't give a cyclomatic number for shows "not measured" in that cell, and a line under
the header says why, when check does (--format json: null, and "oxlintUnavailable" with why on each side).

Where it can't measure, it prints one line, "complexity: not measured here (<reason>)", or with
--format json {"supported": false, "reason": "..."}. Exits 0 always, except 2 for bad arguments.
"""
import argparse, glob, json, os, posixpath, re, shutil, signal, stat, subprocess, sys, tempfile, threading, time
from collections import Counter, defaultdict

METRICS = ("cognitive", "cyclomatic", "nesting", "lines", "params")
NULLABLE = ("cyclomatic",)  # null in check's rows where oxlint gave no number
WITH_DELTA = ("cognitive", "cyclomatic")
UNNAMED = ("<arrow>", "<anonymous>")
DEFAULT_BRANCHES = ("main", "origin/main", "master", "origin/master")
NODE_MODULES_DEPTH = 3
MOST_LISTED = 10  # new rows, and gone rows, in text
MOST_ENTRIES = 200_000  # files, links and folders in a base to copy
TEMP_PREFIX = "medrengard-complexity-"
LEFT_BEHIND = 3600  # a temp folder this many seconds old is a killed run's
SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGQUIT)
# A caller's GIT_DIR or GIT_INDEX_FILE would point the copy's git init and commit at the project's own .git.
ENV = {k: v for k, v in os.environ.items()
       if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_PREFIX", "GIT_NAMESPACE")}
ENV["GIT_OPTIONAL_LOCKS"] = "0"
# In a partial clone git fetches what it lacks, into the project's .git, by a child that a timeout doesn't end.
ENV["GIT_NO_LAZY_FETCH"] = "1"
HEEDS_NO_LAZY_FETCH = (2, 45, 1)  # from here on every git does: 2.44.0 doesn't, nor 2.45.0 when it finds renames
# A user's file monitor can hang, and one started in the base copy outlives it; any run that reads an index starts it.
GIT = ("git", "-c", "core.fsmonitor=false")


class NotMeasured(Exception):
    """Why the project can't be measured: the reason in the one quiet line."""


def first_line(text):
    return next((line.strip() for line in text.splitlines() if line.strip()), "")


def git(cwd, *args, stdin=None):
    """git's stdout, or None when it fails."""
    try:
        r = subprocess.run([*GIT, "-C", cwd, *args], input=stdin, capture_output=True, env=ENV)
    except OSError:
        return None
    return os.fsdecode(r.stdout) if r.returncode == 0 else None


def left(until):
    """The seconds until then, on time.monotonic()'s clock; 0 once it has passed."""
    return max(until - time.monotonic(), 0)


def must_git(cwd, *args, env=ENV, until=None):
    """git's stdout; OSError when it fails, TimeoutExpired when it is still running at until."""
    r = subprocess.run([*GIT, "-C", cwd, *args], capture_output=True, env=env,
                       timeout=None if until is None else left(until))
    if r.returncode != 0:
        raise OSError(first_line(os.fsdecode(r.stderr)) or f"git exited {r.returncode}")
    return os.fsdecode(r.stdout)


def commit_of(top, ref):
    out = git(top, "rev-parse", "--verify", "--quiet", "--end-of-options", ref + "^{commit}")
    return out.strip() if out else None


# What to measure


def is_partial(top):
    """Whether top is a partial clone, which may lack objects that its remote has."""
    return bool(git(top, "config", "--get-regexp", r"^(remote\..*\.promisor|extensions\.partialclone)$"))


def refuse_to_fetch(top):
    """Raise for a partial clone whose git would fetch what it lacks, whatever GIT_NO_LAZY_FETCH says."""
    if is_partial(top):
        version = re.search(r"\d+(\.\d+)+", git(top, "version") or "")
        if not version or tuple(map(int, version[0].split("."))) < HEEDS_NO_LAZY_FETCH:
            raise NotMeasured("a partial clone needs git 2.45.1, as an older one would fetch")


def project_root(top):
    """The folder of the project's standard.json, relative to top: the toplevel, else the check script's --root."""
    def tracked(path):
        return bool(git(top, "--literal-pathspecs", "ls-files", "--", path))

    if tracked("standard.json"):
        return "."
    try:
        with open(os.path.join(top, "package.json"), encoding="utf-8") as f:
            script = json.load(f)["scripts"]["check"]
        named = re.search(r"--root[=\s]\s*[\"']?([^\s\"']+)", script)
    except (OSError, ValueError, KeyError, TypeError):
        named = None
    if named:
        rel = os.path.relpath(os.path.realpath(os.path.join(top, named[1])), top)  # it may be absolute
        if tracked(posixpath.join(rel, "standard.json")):  # never, for a root outside top
            return rel
    raise NotMeasured("no standard.json at the root or at the check script's --root")


def default_base(top):
    branch = next((b for b in DEFAULT_BRANCHES if commit_of(top, b)), None)
    if branch is None:
        raise NotMeasured(f"no default branch ({', '.join(DEFAULT_BRANCHES)})")
    base = git(top, "merge-base", branch, "HEAD")
    if not base:
        raise NotMeasured(f"no merge base with {branch}")
    return base.strip()


def changed_files(top, base, until):
    """The changed files' paths at the base, their paths now, and {old: new} for renames."""
    old, new, renames = set(), set(), {}
    # autoRefreshIndex off: a plain git diff may rewrite the project's index. It also runs git status in each submodule,
    # which fetches into one that is a partial clone; no function in a submodule is listed, so dirty ones are ignored.
    fields = iter(must_git(top, "-c", "diff.autoRefreshIndex=false", "diff", "--name-status", "-M", "-z",
                           "--ignore-submodules=dirty", base, "--", until=until).split("\0"))
    for status in fields:
        if not status:
            continue
        before = after = next(fields)
        if status[0] in "RC":
            after = next(fields)
        if status[0] == "R":
            renames[before] = after
        if status[0] not in "AC":
            old.add(before)
        if status[0] != "D":
            new.add(after)
    untracked = must_git(top, "ls-files", "--others", "--exclude-standard", "-z", until=until)
    new.update(p for p in untracked.split("\0") if p)
    return old, new, renames


# The base copy


def ignored_node_modules(top):
    """The node_modules folders git ignores, at most NODE_MODULES_DEPTH folders deep, relative to top."""
    found = []
    for folder, names, _ in os.walk(top):
        rel = os.path.relpath(folder, top)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        if "node_modules" in names:
            found.append(os.path.normpath(os.path.join(rel, "node_modules")))
        names[:] = [] if depth + 1 >= NODE_MODULES_DEPTH else [n for n in names if n not in ("node_modules", ".git")]
    if not found:
        return []
    out = git(top, "check-ignore", "-z", "--stdin", stdin=os.fsencode("\0".join(found) + "\0"))
    return [p for p in (out or "").split("\0") if p]


def too_large(top, base, most_bytes, until):
    """Whether the base has over MOST_ENTRIES entries, or over most_bytes in its files; reads no further than that."""
    # -t lists the folders too: nested ones, even empty, can be any number
    with subprocess.Popen([*GIT, "-C", top, "ls-tree", "-r", "-t", "--format=%(objectsize)", base],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=ENV) as p:
        alarm = threading.Timer(left(until), p.kill)
        alarm.start()
        try:
            total = 0
            for entries, size in enumerate(p.stdout, 1):
                total += int(size) if size != b"-\n" else 0  # - for a folder or a submodule
                if entries > MOST_ENTRIES or total > most_bytes:
                    return True
            p.wait()
        finally:
            p.kill()
            alarm.cancel()
            alarm.join()  # a signal the main thread blocks could reach this one
    if p.returncode != 0:
        if not left(until):
            raise subprocess.TimeoutExpired(p.args, 0)
        raise OSError("this partial clone lacks part of it" if is_partial(top)
                      else f"git ls-tree exited {p.returncode}")
    return False


def plain(repo):
    """Options for the git runs that make the copy: the base's attributes don't apply, and no filter, hook or
    maintenance runs."""
    empty = must_git(repo, "hash-object", "-t", "tree", os.devnull).strip()
    # The user's attributes and .git/info's still apply, and can name a filter: so every filter is set to nothing
    filters = git(repo, "config", "-z", "--name-only", "--get-regexp", r"^filter\.") or ""
    settings = [f"core.hooksPath={os.devnull}", "maintenance.auto=false", "core.autocrlf=false",
                *(f"{key}=" for key in filters.split("\0") if key)]
    return [f"--attr-source={empty}", *(arg for setting in settings for arg in ("-c", setting))]


def within(tree, path):
    """Where path in tree really is, from tree; None when a link leads out of it."""
    tree, real = os.path.realpath(tree), os.path.realpath(os.path.join(tree, path))
    return os.path.relpath(real, tree) if os.path.commonpath((tree, real)) == tree else None


def copy_base(top, base, tmp, until):
    """The base's files in tmp, as a git repo of one commit, with the checkout's node_modules linked in."""
    tree = os.path.join(tmp, "base")
    os.mkdir(tree)
    # Through an index of its own, not git archive, which leaves out export-ignore files
    env = {**ENV, "GIT_INDEX_FILE": os.path.join(tmp, "index")}
    options = plain(top)
    must_git(top, *options, "read-tree", base, env=env, until=until)
    must_git(top, *options, "checkout-index", "-a", f"--prefix={tree}/", env=env, until=until)
    must_git(tree, *options, "init", "-q", until=until)
    options = plain(tree)  # its empty tree may have another id: the user's git may make sha256 repos
    must_git(tree, *options, "add", "-A", "-f", until=until)
    must_git(tree, *options, "-c", "user.name=complexity", "-c", "user.email=complexity@localhost",
             "-c", "commit.gpgSign=false", "commit", "-q", "--allow-empty", "-m", "base", until=until)
    for path in ignored_node_modules(top):
        link = os.path.join(tree, path)
        folder = within(tree, os.path.dirname(path))  # the base may hold a link there, to anywhere
        if folder is not None and os.path.isdir(os.path.join(tree, folder)) and not os.path.lexists(link):
            os.symlink(os.path.join(top, path), link)
    return tree


# Running check


def run_check(binary, args, cwd, timeout):
    """check's exit code, stdout and stderr. It gets its own process group, so its children die with it."""
    try:
        p = subprocess.Popen([binary, *args], cwd=cwd, env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                             start_new_session=True)
    except OSError as e:
        raise NotMeasured(f"check couldn't run: {e.strerror}")
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        raise NotMeasured(f"timeout: check took over {timeout} s")
    finally:
        if p.returncode is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
    return p.returncode, out, err


def is_row(row):
    return (isinstance(row, dict) and all(isinstance(row.get(k), str) for k in ("file", "name"))
            and all(isinstance(row.get(k), int) or (k in NULLABLE and k in row and row[k] is None)
                    for k in ("line", "col", *METRICS)))


def measure(binary, tree, rel, timeout):
    """check's complexity rows for the project at tree/rel, with each file's path from tree, not from rel, and its
    reason for having no cyclomatic numbers, or None."""
    code, out, err = run_check(binary, ["--root", os.path.normpath(os.path.join(tree, rel)), "--complexity",
                                        "--format", "json", "--no-fail-on-baseline-growth"], tree, timeout)
    if code not in (0, 1):
        line = first_line(err)
        raise NotMeasured(f"check exited {code}" + (f": {line}" if line else ""))
    try:
        doc = json.loads(out)
    except ValueError:
        doc = None
    if isinstance(doc, dict) and "complexityUnavailable" in doc:
        raise NotMeasured(" ".join(str(doc["complexityUnavailable"]).split()))
    rows = doc.get("complexity") if isinstance(doc, dict) else None
    if not isinstance(rows, list) or not all(map(is_row, rows)):
        raise NotMeasured("unreadable check output")
    reason = doc.get("oxlintUnavailable")
    reason = " ".join(reason.split()) if isinstance(reason, str) else None
    return [{**r, "file": posixpath.normpath(posixpath.join(rel, r["file"]))} for r in rows], reason or None


# Comparing


def compare(before, after, renames):
    """(changed pairs, new rows, gone rows), each in the order --format json gives."""
    def position(row):
        return row["file"], row["line"], row["col"]

    def named(rows, names):
        groups = defaultdict(list)
        for r in sorted(rows, key=position):
            if r["name"] not in UNNAMED:
                groups[names.get(r["file"], r["file"]), r["name"]].append(r)
        return groups

    old, new = named(before, renames), named(after, {})
    changed, paired = [], set()
    for k in old.keys() & new.keys():
        if len(old[k]) != len(new[k]):
            continue
        how = "name" if len(new[k]) == 1 else "order"
        for b, a in zip(old[k], new[k]):
            paired.update((id(b), id(a)))
            if any(b[m] != a[m] for m in METRICS):
                changed.append({"file": a["file"], "name": a["name"], "paired": how, "before": b, "after": a})

    def worst_first(rows):
        return sorted((r for r in rows if id(r) not in paired), key=lambda r: (-r["cognitive"], *position(r)))

    changed.sort(key=lambda c: (c["before"]["cognitive"] - c["after"]["cognitive"], *position(c["after"])))
    return changed, worst_first(after), worst_first(before)


def cell(value):
    return "not measured" if value is None else str(value)


def moved(before, after):
    for m in METRICS:
        b, a = before[m], after[m]
        if b != a:
            delta = f" ({a - b:+d})" if m in WITH_DELTA and None not in (b, a) else ""
            yield f"{m} {cell(b)}→{cell(a)}{delta}"


def as_text(result, renames):
    def split(rows):
        return [r for r in rows if r["name"] not in UNNAMED], [r for r in rows if r["name"] in UNNAMED]

    def grew(c, metric):
        b, a = c["before"][metric], c["after"][metric]
        return 0 if None in (b, a) else a - b

    changed = result["changed"]
    listed = sorted((c for c in changed if any(c["before"][m] != c["after"][m] for m in METRICS if m != "lines")),
                    key=lambda c: (-grew(c, "cognitive"), -grew(c, "cyclomatic")))  # then as they were: by position
    (new, unnamed_after), (gone, unnamed_before) = split(result["new"]), split(result["gone"])
    before = Counter(renames.get(r["file"], r["file"]) for r in unnamed_before)
    after = Counter(r["file"] for r in unnamed_after)
    files = sorted(before.keys() | after.keys())
    header = [f"complexity, {result['base'][:7]} → working tree ({len(changed)} changed, {len(new)} new, "
              f"{len(gone)} gone, {before.total() + after.total()} unnamed in {len(files)} files; "
              "unnamed functions can't be paired)"]
    reasons = result.get("oxlintUnavailable", {})
    header += [f"  cyclomatic not measured ({side}): {reasons[key]}"
               for key, side in (("after", "working tree"), ("before", "base")) if reasons.get(key)]
    lines = []
    for c in listed:
        lines.append("  ".join([f"  {c['file']}:{c['after']['line']} {c['name']}", *moved(c["before"], c["after"])]))
    if len(listed) < len(changed):
        lines.append(f"  {len(changed) - len(listed)} functions changed only in length")
    lines += [f"  unnamed  {f}: {before[f]} before, {after[f]} after" for f in files if before[f] != after[f]]
    for label, rows in (("new", new), ("gone", gone)):
        for r in rows[:MOST_LISTED]:
            lines.append("  ".join([f"  {label:4}  {r['file']}:{r['line']} {r['name']}",
                                    *(f"{m} {cell(r[m])}" for m in METRICS)]))
        if len(rows) > MOST_LISTED:
            lines.append(f"  … {len(rows) - MOST_LISTED} more {label} (--format json)")
    return "\n".join([*header, *(lines or ["  no changed functions"])])


# The run


def stop(signum, frame):
    """End as a normal exit, so finally blocks run; a second signal can't interrupt the cleanup."""
    ignore_signals()
    sys.exit(0)


def ignore_signals():
    for s in SIGNALS:
        signal.signal(s, signal.SIG_IGN)


def remove_left_behind():
    """Remove this user's temp folders of over an hour ago: a killed run (SIGKILL) couldn't remove its own."""
    # Where tempfile makes them; asking it would make a file there, to try
    temp = next(filter(None, map(os.environ.get, ("TMPDIR", "TEMP", "TMP"))), "/tmp")
    for folder in glob.glob(os.path.join(glob.escape(temp), TEMP_PREFIX + "*")):
        try:
            found = os.lstat(folder)
        except OSError:
            continue
        if stat.S_ISDIR(found.st_mode) and found.st_uid == os.getuid() and time.time() - found.st_mtime > LEFT_BEHIND:
            shutil.rmtree(folder, ignore_errors=True)


def remove(folder):
    for _ in range(10):  # a killed check's children may still be writing for a moment
        shutil.rmtree(folder, ignore_errors=True)
        if not os.path.lexists(folder):
            return
        time.sleep(0.1)


def compare_with_base(top, base, timeout, max_base):
    """The result, as --format json prints it, and the renames {old path: new path}."""
    binary = os.path.join(top, "node_modules", ".bin", "check")
    if not os.path.isfile(binary):
        raise NotMeasured("no node_modules/.bin/check")
    _, out, err = run_check(binary, ["--help"], top, timeout)
    if "--complexity" not in out + err:
        raise NotMeasured("check has no --complexity")
    rel = project_root(top)
    base = base or default_base(top)
    until = time.monotonic() + timeout
    tmp = None
    try:
        try:
            if too_large(top, base, max_base, until):
                raise NotMeasured("base too large")
            # Blocked, so a signal can't land between creating the folder and knowing its name.
            signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
            try:
                tmp = tempfile.mkdtemp(prefix=TEMP_PREFIX)
            finally:
                signal.pthread_sigmask(signal.SIG_UNBLOCK, SIGNALS)
            tree = copy_base(top, base, tmp, until)
        except subprocess.TimeoutExpired:
            raise NotMeasured(f"timeout: copying the base took over {timeout} s")
        except OSError as e:
            raise NotMeasured(f"can't copy the base: {e}")
        base_rel = within(tree, rel)
        if base_rel is None:
            raise NotMeasured(f"at the base, {rel} leads out of the checkout")
        # Only now that the base is known not to be too large: git diff holds all of it in memory
        try:
            old_files, new_files, renames = changed_files(top, base, until)
        except subprocess.TimeoutExpired:
            raise NotMeasured(f"timeout: copying the base and listing the changed files took over {timeout} s")
        after, why_after = measure(binary, top, rel, timeout)
        before, why_before = measure(binary, tree, base_rel, timeout)
    finally:
        ignore_signals()
        if tmp:
            remove(tmp)
    changed, new, gone = compare([r for r in before if r["file"] in old_files],
                                 [r for r in after if r["file"] in new_files], renames)
    result = {"supported": True, "base": base, "head": "working tree", "changed": changed, "new": new, "gone": gone}
    if why_after or why_before:
        result["oxlintUnavailable"] = {"after": why_after, "before": why_before}
    return result, renames


def at_least_1(text):
    value = int(text)
    if value < 1:
        raise ValueError(text)
    return value


def main():
    parser = argparse.ArgumentParser(prog="complexity.py", allow_abbrev=False,
                                     description="Show how the changed functions' complexity moved since the base.")
    parser.add_argument("--cwd", default=".", help="the checkout to measure")
    parser.add_argument("--base", help="the commit to compare with (default: the merge-base with the default branch)")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--timeout", type=at_least_1, default=300,
                        help="seconds each run of check may take, and copying the base and listing the changed files")
    parser.add_argument("--max-base-mb", type=at_least_1, default=500, help="the largest base to copy")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    for s in SIGNALS:
        signal.signal(s, stop)
    remove_left_behind()
    renames = {}
    try:
        top = git(args.cwd, "rev-parse", "--show-toplevel")
        if not top:
            raise NotMeasured("not a git checkout")
        top = top.rstrip("\n")
        refuse_to_fetch(top)  # before --base: looking for a commit the clone lacks fetches too
        base = None
        if args.base is not None:
            base = commit_of(top, args.base)
            if base is None:
                parser.error(f"--base {args.base} isn't a commit")
        result, renames = compare_with_base(top, base, args.timeout, args.max_base_mb * 1_000_000)
    except (NotMeasured, OSError) as e:
        result = {"supported": False, "reason": str(e)}
    if args.format == "json":
        print(json.dumps(result, ensure_ascii=False))
    elif result["supported"]:
        print(as_text(result, renames))
    else:
        print(f"complexity: not measured here ({result['reason']})")


if __name__ == "__main__":
    main()
