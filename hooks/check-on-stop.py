#!/usr/bin/env python3
"""Stop hook for a slice session: run the slice's check command before the session may stop.

Usage in settings: python3 check-on-stop.py "<check command>"
On failure, blocks the stop once with the output tail; a second stop is let through
(stop_hook_active) so a stuck slice can still write stuck.md and end.
"""
import json, subprocess, sys

cmd = sys.argv[1]
data = json.load(sys.stdin)
if data.get("stop_hook_active"):
    sys.exit(0)
r = subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=data.get("cwd"))
if r.returncode == 0:
    sys.exit(0)
tail = (r.stdout + r.stderr)[-3000:]
print(f"Check failed: `{cmd}` exited {r.returncode}. Fix it, or write stuck.md if you can't.\n{tail}", file=sys.stderr)
sys.exit(2)
