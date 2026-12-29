"""Model access through the Claude Code command line in headless mode, so no API key is stored here."""
from __future__ import annotations

import json
import os
import re
import subprocess
import time


def ask(system: str, prompt: str, model: str = "haiku", retries: int = 3) -> tuple[str, dict]:
    cmd = ["claude", "-p", "--model", model, "--output-format", "json", "--system-prompt", system, "--tools", "", "--strict-mcp-config", "--no-session-persistence"]
    for k in range(retries):
        try:
            t0 = time.time()
            j = json.loads(subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=400, cwd="/tmp", env={**os.environ, "MAX_THINKING_TOKENS": "0"}).stdout)
            if not j.get("is_error"):
                u = j.get("usage", {})
                return j["result"], {"seconds": round(time.time() - t0, 1), "out": u.get("output_tokens", 0),
                                     "in": u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0)}
        except (subprocess.TimeoutExpired, json.JSONDecodeError, KeyError):
            pass
        time.sleep(4 * (k + 1))
    raise RuntimeError("model call failed")


def last_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON in the reply")
    return json.loads(m[0])
