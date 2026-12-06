#!/usr/bin/env python3
"""PreToolUse hook for a slice session: block file edits outside the slice's Owns list.

Usage in settings: python3 guard-owns.py <owns file> [<stuck file>]
The owns file has one glob per line, relative to the repo root (the session's cwd); blank lines
and lines starting with # are skipped. Globs use PurePath.full_match: * stays inside one folder,
** crosses folders, no braces. The stuck file (default stuck.md) is named in the block message.
Edits under $MEDRENGARD_HOME (default ~/.medrengard: design.html ticks, rulings, stuck files)
are always allowed. Bash can still write files; the review council's gate-integrity lens covers that.
"""
import json, os, sys
from pathlib import PurePosixPath

owns_file = sys.argv[1]
stuck = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else "stuck.md"


def block(msg):
    print(msg, file=sys.stderr)
    sys.exit(2)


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

root = os.path.realpath(data.get("cwd") or os.getcwd())
full = os.path.realpath(os.path.join(root, os.path.expanduser(path)))
home = os.path.realpath(os.path.expanduser(os.environ.get("MEDRENGARD_HOME") or "~/.medrengard"))
if full == home or full.startswith(home + os.sep):
    sys.exit(0)

rel = os.path.relpath(full, root)
if rel.split(os.sep)[0] == "..":
    block(f"Blocked: {full} is outside this checkout ({root}) and not under {home}. "
          f"If the slice really needs it, stop and write {stuck}: changing what a slice owns is a design change.")

try:
    with open(owns_file) as f:
        globs = [s for s in (line.strip() for line in f) if s and not s.startswith("#")]
except OSError as e:
    block(f"Blocked: the hook couldn't read the Owns list ({e}); stop and write {stuck}.")

rel_posix = PurePosixPath(rel.replace(os.sep, "/"))
if any(rel_posix.full_match(g) for g in globs):
    sys.exit(0)
block(f"Blocked: {rel} is not in this slice's Owns list ({owns_file}). "
      f"If the slice really needs it, stop and write {stuck}: changing what a slice owns is a design change.")
