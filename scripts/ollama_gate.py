#!/usr/bin/env python3
"""Ollama gate for the daily runner — decides, right before step [4/6], whether
today's pipeline runs on Ollama Cloud or falls back to OpenRouter.

Called by scripts/daily_run.sh only when IW_LLM_BACKEND=ollama. Stdlib only,
read-only, spends nothing.

EXIT 0  = run on Ollama. A budget WARNING (soft limit reached) is printed and
          pinged, the run continues on Ollama.
EXIT 10 = do NOT use Ollama today: the key is missing, ollama.com is not
          reachable, or the cycle's spend estimate reached the hard limit. The
          reason is printed and pinged; daily_run.sh unsets IW_LLM_BACKEND and
          the run proceeds on the OpenRouter configuration, unchanged.
Any other exit is a crash of the gate; daily_run.sh treats it like 10 — a broken
gate must cost a fallback, never a morning.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src import ollama_ledger, ollama_models  # noqa: E402

EXIT_OLLAMA, EXIT_FALLBACK = 0, 10
NOTIFY_SH = REPO / "scripts" / "notify.sh"


def notify(text: str) -> None:
    try:
        subprocess.run(["zsh", str(NOTIFY_SH), "daily_run.sh", text],
                       env={**os.environ, "NOTIFY_KIND": "warn"}, timeout=20, check=False)
    except Exception:  # noqa: BLE001
        pass


def probe(url: str, key: str, timeout: float) -> str | None:
    """None when ollama.com answers with the key accepted, else a short reason."""
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return None if r.status < 400 else f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code}"
    except Exception as e:  # noqa: BLE001
        return type(e).__name__


def decide(env: dict, cfg: dict, status: dict, probe_fn=probe) -> tuple[int, str, bool]:
    """(exit code, message, ping?)."""
    if not env.get("OLLAMA_API_KEY"):
        return EXIT_FALLBACK, "OLLAMA_API_KEY is not set", True
    if status["level"] == ollama_ledger.OVER:
        return EXIT_FALLBACK, (
            f"Ollama budget reached: ~${status['spent']:.2f} of the ${status['hard']:.2f} hard "
            f"limit since {status['cycle_start']}"), True
    reason = probe_fn(cfg.get("ollama_probe_url", "https://ollama.com/api/tags"),
                      env["OLLAMA_API_KEY"], float(cfg.get("timeout_s", 4.0)) * 2)
    if reason:
        return EXIT_FALLBACK, f"ollama.com not usable ({reason})", True
    line = (f"Ollama spend estimate ~${status['spent']:.2f} since {status['cycle_start']} "
            f"(warn ${status['soft']:.2f}, limit ${status['hard']:.2f})")
    if status["level"] == ollama_ledger.WARN:
        return EXIT_OLLAMA, "WARN: " + line, True
    return EXIT_OLLAMA, line, False


def refresh_models(env: dict) -> None:
    """Resolve the newest dated DeepSeek builds for today (src/ollama_models.py).
    Best-effort: never changes the gate's decision, never raises."""
    try:
        if not env.get("OLLAMA_API_KEY"):
            return
        if not ollama_models.autoupdate_enabled(env):
            print("[ollama models] auto-update off (IW_OLLAMA_MODEL_AUTOUPDATE=0) — "
                  + ollama_models.summary(ollama_models.current_models()), flush=True)
            return
        models, notes = ollama_models.refresh(env["OLLAMA_API_KEY"])
        print("[ollama models] today: " + ollama_models.summary(models), flush=True)
        for n in notes:
            print("[ollama models] " + n, flush=True)
        if any(n.startswith("switched") for n in notes):
            notify("INFO: newer Ollama model build in use — "
                   + "; ".join(n for n in notes if n.startswith("switched")))
    except Exception as e:  # noqa: BLE001
        print(f"[ollama models] check failed ({type(e).__name__}) — keeping current models",
              flush=True)


def main() -> int:
    try:
        cfg = json.loads(Path(os.environ.get("IW_PREFLIGHT_CONFIG")
                              or REPO / "config" / "preflight.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        cfg = {}
    rc, msg, ping = decide(dict(os.environ), cfg, ollama_ledger.status())
    refresh_models(dict(os.environ))
    if rc == EXIT_FALLBACK:
        print(f"[ollama gate] FALLBACK to OpenRouter — {msg}", flush=True)
        notify(f"WARN: Ollama not used today — {msg}. The run falls back to OpenRouter.")
    else:
        print(f"[ollama gate] OK — {msg}", flush=True)
        if ping:
            notify(msg)
    return rc


if __name__ == "__main__":
    sys.exit(main())
