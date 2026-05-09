#!/usr/bin/env python3
import json
import re
import sys
from pathlib import Path

payload = json.load(sys.stdin)

session_key = re.sub(r"[^A-Za-z0-9._-]", "_", payload["session_id"])
state_file = Path("/tmp") / f"codex-keep-going-{session_key}.json"

count = 0
if state_file.exists():
    try:
        count = json.loads(state_file.read_text()).get("count", 0)
    except Exception:
        count = 0

if count >= 1:
    print(json.dumps({"continue": True}))
    raise SystemExit(0)

state_file.write_text(json.dumps({"count": count + 1}))

print(json.dumps({
    "decision": "block",
    "reason": "Keep going. Do one more pass: run one validating command, tighten one thing, then stop if the result is solid.",
    "systemMessage": "Demo keep-going hook fired: continuing once."
}))
