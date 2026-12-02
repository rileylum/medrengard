#!/usr/bin/env python3
"""PreToolUse hook for a slice session: block file edits outside the slice's Owns list.

Usage in settings: python3 guard-owns.py <owns file>
The owns file has one glob per line, relative to the repo root (the session's cwd).
Edits under ~/.medrengard (design.html ticks, rulings, stuck.md) are always allowed.
Bash can still write files; the review council's gate-integrity lens covers that.
"""
import fnmatch, json, os, sys

owns_file = sys.argv[1]
data = json.load(sys.stdin)
path = (data.get("tool_input") or {}).get("file_path") or (data.get("tool_input") or {}).get("notebook_path")
if not path:
    sys.exit(0)
root = data.get("cwd") or os.getcwd()
full = os.path.realpath(os.path.join(root, path))
if full.startswith(os.path.realpath(os.path.expanduser("~/.medrengard")) + os.sep):
    sys.exit(0)
rel = os.path.relpath(full, os.path.realpath(root))
globs = [l.strip() for l in open(owns_file) if l.strip() and not l.startswith("#")]
if any(fnmatch.fnmatch(rel, g) for g in globs):
    sys.exit(0)
print(f"Blocked: {rel} is not in this slice's Owns list ({owns_file}). "
      "If the slice really needs it, stop and write stuck.md: changing what a slice owns is a design change.",
      file=sys.stderr)
sys.exit(2)
