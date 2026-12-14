"""Account-wide Ollama spend ledger and budget status (stdlib only).

WHY THIS EXISTS. Ollama Pro includes $60 of usage credits per billing cycle and
reports no balance through any API: the only place to see consumption is the
account page. Since 2026-12 the whole pipeline (LLM stages, web search and the
German translation) draws from that one allowance, and the projected monthly
spend (~$55) leaves little headroom. This module keeps a local, append-only
estimate so the runner can warn before the allowance is gone and fall back to
OpenRouter instead of failing a morning run.

Every writer appends one JSON line ``{"ts", "kind", "usd", ...}`` to
``~/iw-logs/ollama-ledger.jsonl`` (``IW_OLLAMA_LEDGER`` overrides):

* ``llm``        — src/ollama_backend.py, one line per agent call
* ``web_search`` — src/tools/web_search.py, one line per Ollama search request
* ``translate``  — src/translate/transport.py, one line per translation call
* ``seed``       — written by hand (``--seed``) to carry spend that happened
                   before the ledger existed or outside this machine

Costs are list prices without the cached-input discount: an upper bound, never
an under-report. Floors and the billing-cycle start day live in
config/preflight.json. Recording must never break a run: every failure is
swallowed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = REPO / "config" / "preflight.json"

# ollama.com account page, 2026-12: 934 requests = $7.47.
WEB_SEARCH_USD_PER_REQUEST = 0.008

OK, WARN, OVER = "ok", "warn", "over"


def ledger_path() -> Path:
    override = os.environ.get("IW_OLLAMA_LEDGER")
    if override:
        return Path(override)
    return Path.home() / "iw-logs" / "ollama-ledger.jsonl"


def record(kind: str, usd: float, **extra) -> None:
    """Append one spend line. Never raises. Test runs only write when
    IW_OLLAMA_LEDGER points somewhere explicit."""
    if "PYTEST_CURRENT_TEST" in os.environ and not os.environ.get("IW_OLLAMA_LEDGER"):
        return
    try:
        p = ledger_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        line = {"ts": datetime.now(timezone.utc).isoformat(), "kind": kind,
                "usd": round(float(usd), 6), **extra}
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001 — bookkeeping must never kill a run
        pass


def cycle_start(today: date, start_day: int) -> date:
    """First day of the billing cycle that contains ``today``."""
    start_day = max(1, min(28, int(start_day)))
    if today.day >= start_day:
        return today.replace(day=start_day)
    year, month = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
    return date(year, month, start_day)


def spent_since(start: date, path: Path | None = None) -> dict:
    """Sum of the ledger from ``start`` (UTC date) on, total and per kind."""
    out = {"total": 0.0}
    p = path or ledger_path()
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            e = json.loads(line)
            if e["ts"][:10] < start.isoformat():
                continue
            usd = float(e["usd"])
        except Exception:  # noqa: BLE001 — a damaged line is skipped, not fatal
            continue
        out["total"] += usd
        out[e.get("kind", "?")] = out.get(e.get("kind", "?"), 0.0) + usd
    return out


def load_budget_config(path: Path | None = None) -> dict:
    try:
        cfg = json.loads((path or Path(os.environ.get("IW_PREFLIGHT_CONFIG") or DEFAULT_CONFIG))
                         .read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        cfg = {}
    return {
        "soft": float(cfg.get("ollama_budget_soft_usd", 45.0)),
        "hard": float(cfg.get("ollama_budget_hard_usd", 55.0)),
        "start_day": int(cfg.get("ollama_cycle_start_day", 1)),
    }


def status(today: date | None = None, cfg: dict | None = None, path: Path | None = None) -> dict:
    """{level, spent, soft, hard, cycle_start, by_kind} for the current cycle."""
    cfg = cfg or load_budget_config()
    today = today or datetime.now(timezone.utc).date()
    start = cycle_start(today, cfg["start_day"])
    spent = spent_since(start, path)
    total = spent.pop("total")
    level = OVER if total >= cfg["hard"] else WARN if total >= cfg["soft"] else OK
    return {"level": level, "spent": round(total, 2), "soft": cfg["soft"], "hard": cfg["hard"],
            "cycle_start": start.isoformat(), "by_kind": {k: round(v, 2) for k, v in spent.items()}}


def over_budget() -> bool:
    """True when the cycle estimate reached the hard limit. Errors read as False."""
    try:
        return status()["level"] == OVER
    except Exception:  # noqa: BLE001
        return False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Ollama spend ledger")
    ap.add_argument("--seed", type=float, default=None,
                    help="append a seed line with this USD amount (spend not yet in the ledger)")
    ap.add_argument("--note", default="")
    args = ap.parse_args(argv)
    if args.seed is not None:
        record("seed", args.seed, note=args.note)
    print(json.dumps(status(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
