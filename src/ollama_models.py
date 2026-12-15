"""Newest-build resolution for the dated DeepSeek models on Ollama Cloud.

Why this exists (checked 2026-12-15 against ollama.com/api/tags):
Ollama publishes each DeepSeek build as a dated tag (``deepseek-v4.1-flash:1017``,
``deepseek-v4.1-flash:1214``). The undated names do NOT follow the newest build:
bare ``deepseek-v4.1-flash`` on the cloud API was still the 2026-09-10 build, the
local-daemon alias ``deepseek-v4.1-flash:cloud`` still the 1017 build, and
``:latest`` is the local-weights download (not runnable on the Mac mini). A
hard-coded dated tag, on the other hand, silently stays on an old build.

So the newest build is resolved explicitly, ONCE per morning, by
``scripts/ollama_gate.py`` (step [4/6] of daily_run.sh, before any call):

1. GET https://ollama.com/api/tags (free, authenticated) and pick, per family,
   the dated tag ``<family>:<MMDD>`` with the newest ``modified_at``.
2. A tag that differs from the last known-good one is adopted only after a
   one-token probe call answers; otherwise the known-good tag stays.
3. The result is written to a small state file (``~/iw-logs/ollama-models.json``).

The pipeline (src/ollama_backend.py) and the German translation
(src/translate/transport.py) only READ that file — no network at import, the
same build all morning. Any problem (no file, broken file, unknown family)
degrades to the pinned tags below, never to a failed run. No ``ollama pull`` is
needed: cloud models are served by name, also through the local daemon
(``<family>:<MMDD>-cloud``).

Switch off: ``IW_OLLAMA_MODEL_AUTOUPDATE=0`` (the gate then keeps the state as
it is; delete the state file to fall back to the pins).
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

# Last-resort pins: used when no state file exists or it cannot be read.
PINNED: dict[str, str] = {
    "deepseek-v4.1-flash": "deepseek-v4.1-flash:1017",
    "deepseek-v4-pro": "deepseek-v4-pro:0813",
}
FAMILIES = tuple(PINNED)

TAGS_URL = "https://ollama.com/api/tags"
CHAT_URL = "https://ollama.com/api/chat"
_DATED = re.compile(r"^(?P<family>.+):(?P<mmdd>\d{4})$")


def state_path() -> Path:
    override = os.environ.get("IW_OLLAMA_MODELS_STATE")
    if override:
        return Path(override)
    return Path.home() / "iw-logs" / "ollama-models.json"


def autoupdate_enabled(env: dict | None = None) -> bool:
    env = os.environ if env is None else env
    return str(env.get("IW_OLLAMA_MODEL_AUTOUPDATE", "1")).strip().lower() not in {
        "0", "false", "no", "off"}


def _load_state() -> dict:
    try:
        data = json.loads(state_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def current_models() -> dict[str, str]:
    """Family -> cloud tag the pipeline uses now (state file, else the pins)."""
    models = dict(PINNED)
    stored = _load_state().get("models")
    if isinstance(stored, dict):
        for fam in FAMILIES:
            tag = stored.get(fam)
            if isinstance(tag, str) and tag.startswith(fam + ":"):
                models[fam] = tag
    return models


def tag(family: str) -> str:
    """Cloud-API tag for ``family`` (e.g. ``deepseek-v4.1-flash:1214``)."""
    return current_models()[family]


def local_cloud_tag(family: str) -> str:
    """The same build addressed through the local Ollama daemon (``…-cloud``)."""
    return tag(family) + "-cloud"


# --- resolution (run by the gate) ---------------------------------------------------

def newest_dated(models: list[dict], family: str) -> str | None:
    """Newest ``<family>:<MMDD>`` in an /api/tags listing, by modified_at."""
    best: tuple[str, str] | None = None
    for m in models:
        name = str(m.get("name") or m.get("model") or "")
        hit = _DATED.match(name)
        if not hit or hit.group("family") != family:
            continue
        stamp = str(m.get("modified_at") or "")
        try:
            key = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(
                timezone.utc).isoformat()
        except ValueError:
            key = ""
        if best is None or key > best[0]:
            best = (key, name)
    return best[1] if best else None


def fetch_tags(key: str, timeout: float = 10.0) -> list[dict]:
    req = urllib.request.Request(TAGS_URL, headers={"Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return list(json.loads(r.read().decode("utf-8")).get("models") or [])


def probe_model(name: str, key: str, timeout: float = 60.0) -> str | None:
    """None when a one-token chat call on ``name`` answers, else a short reason."""
    body = json.dumps({
        "model": name, "stream": False, "think": False,
        "options": {"num_predict": 8},
        "messages": [{"role": "user", "content": "Reply with: ok"}],
    }).encode("utf-8")
    req = urllib.request.Request(
        CHAT_URL, data=body, method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
        if data.get("done") and "message" in data:
            return None
        return "no answer"
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code}"
    except Exception as e:  # noqa: BLE001
        return type(e).__name__


def refresh(key: str, *, fetch_fn: Callable[[str], list[dict]] = fetch_tags,
            probe_fn: Callable[[str, str], str | None] = probe_model,
            now: datetime | None = None) -> tuple[dict[str, str], list[str]]:
    """Resolve the newest builds and persist them. Returns (models, change notes).

    Never raises: a failed listing keeps the current models and reports why."""
    current = current_models()
    notes: list[str] = []
    try:
        listing = fetch_fn(key)
    except Exception as e:  # noqa: BLE001
        return current, [f"model check skipped ({type(e).__name__}) — keeping "
                         + ", ".join(current.values())]
    models = dict(current)
    for fam in FAMILIES:
        newest = newest_dated(listing, fam)
        if not newest or newest == current[fam]:
            continue
        reason = probe_fn(newest, key)
        if reason:
            notes.append(f"{newest} is listed but did not answer ({reason}) — "
                         f"staying on {current[fam]}")
            continue
        models[fam] = newest
        notes.append(f"switched {current[fam]} -> {newest}")
    state = _load_state()
    history = list(state.get("history") or [])[-49:]
    stamp = (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    for n in notes:
        if n.startswith("switched"):
            history.append({"at": stamp, "change": n})
    out = {"_doc": "Written by scripts/ollama_gate.py via src/ollama_models.py; read by "
                   "the pipeline and the translation. Delete to fall back to the pins.",
           "checked_at": stamp, "models": models, "history": history}
    try:
        p = state_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
        tmp.replace(p)
    except OSError as e:
        notes.append(f"state not written ({e}) — today runs on {', '.join(current.values())}")
        return current, notes
    return models, notes


def summary(models: dict[str, Any]) -> str:
    return ", ".join(models[f] for f in FAMILIES)
