#!/usr/bin/env python3
"""How the complexity of the functions a change touched moved since the base: advice, never a gate.

Usage: python3 complexity.py [--cwd DIR] [--base REF] [--format text|json] [--timeout SECONDS]
                             [--max-base-mb MB]
  --cwd          the checkout to measure (default "."); its git toplevel is used
  --base         the commit to compare with; default: the merge-base of HEAD and the first that resolves
                 of main, origin/main, master, origin/master (the order check's own --affected uses)
  --format       text (default) or json
  --timeout      seconds each run of check may take (default 300)
  --max-base-mb  the largest base to copy, as the sum of its files' sizes (default 500)

Runs the checkout's own node_modules/.bin/check --complexity on the working tree and on a copy of the
base, then prints the functions of the changed files that changed, are new or are gone, with paths from
the checkout's root. The copy is in a temp folder (medrengard-complexity-*) with a git repo of its own, so
the project's .git is only read; the folder is removed at the end, on a timeout and on SIGTERM, SIGINT,
SIGHUP and SIGQUIT too.

A before and an after function pair only when the file is the same (or renamed, by git's -M) and the name
isn't <arrow> or <anonymous> and occurs equally often in that file on each side; a repeated name pairs in
file order. The rest are new or gone. Text folds the functions that changed only in length into one line,
counts the unnamed ones of each file where the count moved, and lists the 10 worst new and the 10 worst
gone; --format json lists every one, and says how each changed pair was "paired": by "name" (it occurs
once) or by "order".

Where it can't measure, it prints one line, "complexity: not measured here (<reason>)", or with
--format json {"supported": false, "reason": "..."}. Exits 0 always, except 2 for bad arguments.
"""
import argparse, json, os, posixpath, re, shutil, signal, subprocess, sys, tempfile, time
from collections import Counter, defaultdict

METRICS = ("cognitive", "cyclomatic", "nesting", "lines", "params")
WITH_DELTA = ("cognitive", "cyclomatic")
UNNAMED = ("<arrow>", "<anonymous>")
DEFAULT_BRANCHES = ("main", "origin/main", "master", "origin/master")
NODE_MODULES_DEPTH = 3
MOST_LISTED = 10  # new rows, and gone rows, in text
SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGQUIT)
# A caller's GIT_DIR or GIT_INDEX_FILE would point the copy's git init and commit at the project's own .git.
ENV = {k: v for k, v in os.environ.items()
       if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_PREFIX", "GIT_NAMESPACE")}
ENV["GIT_OPTIONAL_LOCKS"] = "0"
# For the git runs that make the copy: the user's hooks don't run, and no file monitor starts in the folder.
PLAIN = ("-c", f"core.hooksPath={os.devnull}", "-c", "core.fsmonitor=false")


class NotMeasured(Exception):
    """Why the project can't be measured: the reason in the one quiet line."""


def first_line(text):
    return next((line.strip() for line in text.splitlines() if line.strip()), "")


def git(cwd, *args, stdin=None):
    """git's stdout, or None when it fails."""
    try:
        r = subprocess.run(["git", "-C", cwd, *args], input=stdin, capture_output=True, env=ENV)
    except OSError:
        return None
    return os.fsdecode(r.stdout) if r.returncode == 0 else None


def must_git(cwd, *args, env=ENV):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, env=env)
    if r.returncode != 0:
        raise OSError(first_line(os.fsdecode(r.stderr)) or f"git exited {r.returncode}")
    return os.fsdecode(r.stdout)


def commit_of(top, ref):
    out = git(top, "rev-parse", "--verify", "--quiet", "--end-of-options", ref + "^{commit}")
    return out.strip() if out else None


# What to measure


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


def changed_files(top, base):
    """The changed files' paths at the base, their paths now, and {old: new} for renames."""
    old, new, renames = set(), set(), {}
    # autoRefreshIndex off: a plain git diff may rewrite the project's index
    fields = iter(must_git(top, "-c", "diff.autoRefreshIndex=false", "diff", "--name-status", "-M", "-z",
                           base, "--").split("\0"))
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
    new.update(p for p in must_git(top, "ls-files", "--others", "--exclude-standard", "-z").split("\0") if p)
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


def larger_than(top, base, limit):
    """Whether the base's files add up to more than limit bytes; stops reading once they do."""
    with subprocess.Popen(["git", "-C", top, "ls-tree", "-r", "-l", base], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, env=ENV) as p:
        total = 0
        for line in p.stdout:  # mode, type, sha, size (- for a submodule), path
            size = line.split(None, 4)[3]
            total += int(size) if size != b"-" else 0
            if total > limit:
                p.kill()
                return True
    if p.returncode != 0:
        raise OSError(f"git ls-tree exited {p.returncode}")
    return False


def copy_base(top, base, tmp):
    """The base's files in tmp, as a git repo of one commit, with the checkout's node_modules linked in."""
    tree = os.path.join(tmp, "base")
    os.mkdir(tree)
    # Through an index of its own, not git archive, which leaves out export-ignore files
    env = {**ENV, "GIT_INDEX_FILE": os.path.join(tmp, "index")}
    must_git(top, *PLAIN, "read-tree", base, env=env)
    must_git(top, *PLAIN, "checkout-index", "-a", f"--prefix={tree}/", env=env)
    must_git(tree, *PLAIN, "init", "-q")
    must_git(tree, *PLAIN, "add", "-A", "-f")
    must_git(tree, *PLAIN, "-c", "user.name=complexity", "-c", "user.email=complexity@localhost",
             "-c", "commit.gpgSign=false", "commit", "-q", "--allow-empty", "-m", "base")
    inside = os.path.realpath(tree)
    for path in ignored_node_modules(top):
        link = os.path.join(tree, path)
        folder = os.path.realpath(os.path.dirname(link))  # the base may hold a symlink there, to anywhere
        if os.path.isdir(folder) and os.path.commonpath((folder, inside)) == inside and not os.path.lexists(link):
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
            and all(isinstance(row.get(k), int) for k in ("line", "col", *METRICS)))


def measure(binary, tree, rel, timeout):
    """check's complexity rows for the project at tree/rel, with each file's path from tree, not from rel."""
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
    return [{**r, "file": posixpath.normpath(posixpath.join(rel, r["file"]))} for r in rows]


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


def moved(before, after):
    for m in METRICS:
        if before[m] != after[m]:
            delta = f" ({after[m] - before[m]:+d})" if m in WITH_DELTA else ""
            yield f"{m} {before[m]}→{after[m]}{delta}"


def as_text(result, renames):
    def split(rows):
        return [r for r in rows if r["name"] not in UNNAMED], [r for r in rows if r["name"] in UNNAMED]

    def grew(c, metric):
        return c["after"][metric] - c["before"][metric]

    changed = result["changed"]
    listed = sorted((c for c in changed if any(grew(c, m) for m in METRICS if m != "lines")),
                    key=lambda c: (-grew(c, "cognitive"), -grew(c, "cyclomatic")))  # then as they were: by position
    (new, unnamed_after), (gone, unnamed_before) = split(result["new"]), split(result["gone"])
    before = Counter(renames.get(r["file"], r["file"]) for r in unnamed_before)
    after = Counter(r["file"] for r in unnamed_after)
    files = sorted(before.keys() | after.keys())
    lines = [f"complexity, {result['base'][:7]} → working tree ({len(changed)} changed, {len(new)} new, "
             f"{len(gone)} gone, {before.total() + after.total()} unnamed in {len(files)} files; "
             "unnamed functions can't be paired)"]
    for c in listed:
        lines.append("  ".join([f"  {c['file']}:{c['after']['line']} {c['name']}", *moved(c["before"], c["after"])]))
    if len(listed) < len(changed):
        lines.append(f"  {len(changed) - len(listed)} functions changed only in length")
    lines += [f"  unnamed  {f}: {before[f]} before, {after[f]} after" for f in files if before[f] != after[f]]
    for label, rows in (("new", new), ("gone", gone)):
        for r in rows[:MOST_LISTED]:
            lines.append("  ".join([f"  {label:4}  {r['file']}:{r['line']} {r['name']}",
                                    *(f"{m} {r[m]}" for m in METRICS)]))
        if len(rows) > MOST_LISTED:
            lines.append(f"  … {len(rows) - MOST_LISTED} more {label} (--format json)")
    return "\n".join(lines if len(lines) > 1 else [*lines, "  no changed functions"])


# The run


def stop(signum, frame):
    """End as a normal exit, so finally blocks run; a second signal can't interrupt the cleanup."""
    ignore_signals()
    sys.exit(0)


def ignore_signals():
    for s in SIGNALS:
        signal.signal(s, signal.SIG_IGN)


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
    old_files, new_files, renames = changed_files(top, base)
    tmp = None
    try:
        try:
            if larger_than(top, base, max_base):
                raise NotMeasured("base too large")
            # Blocked, so a signal can't land between creating the folder and knowing its name.
            signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
            try:
                tmp = tempfile.mkdtemp(prefix="medrengard-complexity-")
            finally:
                signal.pthread_sigmask(signal.SIG_UNBLOCK, SIGNALS)
            tree = copy_base(top, base, tmp)
        except OSError as e:
            raise NotMeasured(f"can't copy the base: {e}")
        after = measure(binary, top, rel, timeout)
        before = measure(binary, tree, rel, timeout)
    finally:
        ignore_signals()
        if tmp:
            remove(tmp)
    changed, new, gone = compare([r for r in before if r["file"] in old_files],
                                 [r for r in after if r["file"] in new_files], renames)
    return {"supported": True, "base": base, "head": "working tree", "changed": changed, "new": new,
            "gone": gone}, renames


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
    parser.add_argument("--timeout", type=at_least_1, default=300, help="seconds each run of check may take")
    parser.add_argument("--max-base-mb", type=at_least_1, default=500, help="the largest base to copy")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    for s in SIGNALS:
        signal.signal(s, stop)
    renames = {}
    try:
        top = git(args.cwd, "rev-parse", "--show-toplevel")
        if not top:
            raise NotMeasured("not a git checkout")
        top = top.rstrip("\n")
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
