"""Run a read-only Codex acceptance probe once, or at random 5–15 minute intervals."""
import argparse
from collections import deque
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import re
import shutil
import subprocess
import time

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stass_patrol import exclusive

PROMPT = ("Discover the MCP tool patrol_check via tool search and call it once on stass-patrol. "
          "Return status and requestId only. Allow tool discovery.")


def probe(folder):
    start = datetime.now(timezone.utc)
    process = subprocess.run([shutil.which("codex.exe") or "codex.exe", "exec", "-p", "stass-patrol",
                              "--ephemeral", "--skip-git-repo-check", "-s", "read-only",
                              "-c", 'approval_policy="never"', PROMPT],
                             cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=180)
    if process.returncode:
        raise SystemExit("Codex exec failed")
    with (folder / "audit.jsonl").open(encoding="utf-8") as stream:
        last = deque(stream, maxlen=1).pop()
    record = json.loads(last)
    if (record["tool"] != "patrol_check" or record["result"] != "OK"
            or datetime.fromisoformat(record["time"]) < start
            or not re.fullmatch("[a-f0-9]{32}", record["requestId"])
            or record["requestId"].encode() not in process.stdout):
        raise SystemExit("No matching successful patrol_check receipt")
    print(last.strip(), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    with exclusive(root / "probe.lock"):
        while True:
            probe(root)
            if not args.repeat:
                break
            time.sleep(random.randint(300, 900))
