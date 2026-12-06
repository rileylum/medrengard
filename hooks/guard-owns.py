#!/usr/bin/env python3
"""PreToolUse hook for a slice session: block file edits outside the slice's Owns list.

Usage in settings: python3 guard-owns.py <owns file> [<stuck file> [<checkout root>]]
The owns file has one glob per line, relative to the checkout root; blank lines and lines starting
with # are skipped. Globs use PurePath.full_match: * stays inside one folder, ** crosses folders,
no braces. A leading ./, a trailing / or [^ is refused (the standard's guard reads them otherwise).
The stuck file (default stuck.md) is named in every block message. The root defaults to the
payload's cwd; the launcher passes the git top level so a `cd` in the session can't shift the globs.
Edits under $MEDRENGARD_HOME (default ~/.medrengard: design.html ticks, rulings, stuck files)
are allowed, except the guard files in the owns file's folder: every *.owns and *.settings.json
there, so no slice can widen its own or a sibling's Owns. Any unexpected error blocks. Bash can
still write files: the guard keeps honest children on their slice, and deliberate tampering through
Bash is out of scope (the review council's gate-integrity lens looks for it).
"""
import json, os, sys
from pathlib import PurePosixPath

owns_file = sys.argv[1] if len(sys.argv) > 1 else ""
stuck = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else "stuck.md"
root_arg = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] else None
DESIGN_CHANGE = f"If the slice really needs it, stop and write {stuck}: changing what a slice owns is a design change."


def block(msg):
    print(msg, file=sys.stderr)
    sys.exit(2)


def bad_glob(g):
    if g.startswith("./"):
        return "drop the leading ./"
    if g.endswith("/"):
        return "drop the trailing / (use dir/** for a folder)"
    if "[^" in g:
        return "use [!…] instead of [^…]"
    return None


def main():
    try:
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            raise ValueError(f"expected a JSON object, got {type(data).__name__}")
    except Exception as e:
        block(f"Blocked: the hook couldn't read its input ({e}); stop and write {stuck}.")

    tool_input = data.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        tool_input = {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not path:
        sys.exit(0)

    root = os.path.realpath(root_arg or data.get("cwd") or os.getcwd())
    full = os.path.realpath(os.path.join(root, os.path.expanduser(path)))

    owns_real = os.path.realpath(owns_file)
    if os.path.dirname(full) == os.path.dirname(owns_real) and (
            full == owns_real or full.endswith((".owns", ".settings.json"))):
        block(f"Blocked: {full} is a slice guard file; a slice can't change what any slice owns or how it's guarded. "
              f"{DESIGN_CHANGE}")

    home = os.path.realpath(os.path.expanduser(os.environ.get("MEDRENGARD_HOME") or "~/.medrengard"))
    if full == home or full.startswith(home + os.sep):
        sys.exit(0)

    rel = os.path.relpath(full, root)
    if rel.split(os.sep)[0] == "..":
        block(f"Blocked: {full} is outside this checkout ({root}) and not under {home}. {DESIGN_CHANGE}")

    try:
        with open(owns_file, encoding="utf-8") as f:
            globs = [s for s in (line.strip() for line in f) if s and not s.startswith("#")]
    except (OSError, UnicodeDecodeError) as e:
        block(f"Blocked: the hook couldn't read the Owns list ({e}); stop and write {stuck}.")

    for g in globs:
        why = bad_glob(g)
        if why:
            block(f"Blocked: the Owns line {g!r} in {owns_file} isn't in the shared glob language: {why}. "
                  f"Stop and write {stuck} asking the lead to fix the Owns list.")

    rel_posix = PurePosixPath(rel.replace(os.sep, "/"))
    if any(rel_posix.full_match(g) for g in globs):
        sys.exit(0)
    block(f"Blocked: {rel} is not in this slice's Owns list ({owns_file}). {DESIGN_CHANGE}")


try:
    main()
except SystemExit:
    raise
except BaseException as e:
    block(f"Blocked: the hook failed ({type(e).__name__}: {e}); stop and write {stuck}.")
