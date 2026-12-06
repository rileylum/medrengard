#!/usr/bin/env python3
"""Stop hook for a slice session: run the slice's check command before the session may stop.

Usage in settings: python3 check-on-stop.py "<check command>" [<stuck file>]
On failure, blocks the stop once with the output tail; a second stop is let through
(stop_hook_active) so a stuck slice can still write its stuck file (default stuck.md) and end.
An unreadable payload lets the stop through with a note: blocking on it would loop.
"""
import json, subprocess, sys

cmd = sys.argv[1]
stuck = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else "stuck.md"

try:
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise ValueError(f"expected a JSON object, got {type(data).__name__}")
except Exception as e:
    print(f"check-on-stop: couldn't read the hook input ({e}); the check was not run.", file=sys.stderr)
    sys.exit(0)

if data.get("stop_hook_active"):
    sys.exit(0)
r = subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=data.get("cwd") or None)
if r.returncode == 0:
    sys.exit(0)
tail = (r.stdout + r.stderr)[-3000:]
print(f"Check failed: `{cmd}` exited {r.returncode}. Fix it, or write {stuck} if you can't.\n{tail}",
      file=sys.stderr)
sys.exit(2)
