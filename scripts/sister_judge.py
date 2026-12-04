"""Blind judge: production (OpenRouter) vs sister (Ollama) Topic Packages.

Read-only on production. For one date:

1. Pairs production ``output/{date}/tp-*.json`` with the sister's by topic slug.
2. Builds one anonymised packet per topic (A/B order from sha256(date#slug), the
   key kept apart in ``key.json``) with the judged sections of both versions and
   the source digest EACH version had (source ids are per-version).
3. Judges every packet with a headless Claude (``claude -p``, Opus, no tools,
   subscription — no API spend), twice with the A/B order swapped to cancel
   position bias. ``--no-llm`` skips this step.
4. Mechanical metrics from the sister call log and both stage logs: schema
   validity on first try, corrective retries, still-invalid outputs, fallbacks,
   cost, wall time, Topic-Package structural parity.
5. Writes ``~/iw-logs/sister-judge/{date}/REPORT.md`` + ``verdicts.json`` and
   appends one line to ``~/iw-logs/sister-judge/summary.jsonl``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import date as _date
from pathlib import Path

HOME = Path.home()
PROD = HOME / "iw" / "independent-wire"
SISTER = Path(__file__).resolve().parents[1]
LOGS = HOME / "iw-logs"
OUT_ROOT = LOGS / "sister-judge"
CLAUDE = HOME / ".local" / "bin" / "claude"

DIMENSIONS = [
    "factual_accuracy",      # every claim supported by that version's sources; no fabrication
    "completeness",          # key facts, actors, positions covered
    "perspective_quality",   # position clusters: distinct, fair, correctly attributed
    "missing_and_divergence",  # what_is_missing + divergences: real, specific, sourced
    "bias_analysis",         # bias/language findings + reader note: correct, useful
    "writing",               # clarity, neutrality, structure
]

JUDGE_INSTRUCTIONS = """You are a senior news editor auditing two machine-produced \
"Topic Packages" (multi-perspective news dossiers) on the SAME news topic, built \
from largely the same source material. They are labelled Version A and Version B; \
you do not know how either was made. Judge them strictly and independently.

For EACH version, score 1-5 (5 = excellent) on:
- factual_accuracy: every factual claim in the article, perspectives, divergences \
and bias notes is supported by THAT version's own source digest. Penalise any \
fabricated actor, quote, number, date or event hard (a single clear fabrication \
caps this at 2).
- completeness: the essential facts, actors and positions of the story are covered.
- perspective_quality: position clusters are distinct, fairly stated, correctly \
attributed to sources; missing positions are plausible.
- missing_and_divergence: "what is missing" and "divergences" are real, specific, \
correctly sourced and useful.
- bias_analysis: language/bias findings and the reader note are correct and useful \
(an empty finding list is fine if nothing warranted one).
- writing: clear, neutral, well structured, no repetition or degeneration.

Also list concrete problems per version (fabrications, numeric errors, wrong \
attributions, repetition, truncation, invented sources), each with a short quote.

Then give an overall preference: "A", "B" or "tie" (tie if the difference is \
not material for a reader), plus one sentence why.

Answer with ONE JSON object only, no prose, exactly this shape:
{"A": {"factual_accuracy": n, "completeness": n, "perspective_quality": n, \
"missing_and_divergence": n, "bias_analysis": n, "writing": n, \
"problems": ["..."]}, "B": {...same...}, "preference": "A"|"B"|"tie", \
"reason": "..."}
"""


def _load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _tps(root: Path, day: str) -> dict[str, dict]:
    out = {}
    for p in sorted((root / "output" / day).glob("tp-*.json")):
        try:
            tp = _load(p)
        except Exception:
            continue
        # Pair by Topic-Package id (tp-DATE-NNN): the slug derives from the
        # headline the writer produced, so it differs between the two arms.
        out[tp.get("id") or p.stem] = tp
    return out


def _source_digest(tp: dict, limit: int = 600) -> list[dict]:
    rows = []
    for s in tp.get("sources") or []:
        rows.append({
            "id": s.get("id"),
            "outlet": s.get("outlet"),
            "country": s.get("country"),
            "language": s.get("language"),
            "title": (s.get("title") or "")[:200],
            "summary": (s.get("summary") or "")[:limit],
            # quoted actors carry the attributed statements; without them the
            # judge flags real quotes as unsupported on BOTH arms (noise).
            "actors_quoted": [
                {k: (a.get(k) or "")[:300] for k in ("name", "role", "position", "verbatim_quote")
                 if a.get(k)}
                for a in (s.get("actors_quoted") or [])[:8]
            ],
        })
    return rows


def _judged_view(tp: dict) -> dict:
    ba = tp.get("bias_analysis") or {}
    tr = tp.get("transparency") or {}
    persp = tp.get("perspectives") or {}
    return {
        "article": tp.get("article"),
        "perspectives": {
            "position_clusters": [
                {k: c.get(k) for k in ("position_label", "position_summary", "source_ids")}
                for c in persp.get("position_clusters") or []
            ],
            "missing_positions": persp.get("missing_positions"),
        },
        "what_is_missing": tp.get("what_is_missing"),
        "divergences": tp.get("divergences"),
        "bias_analysis": {
            "language": ba.get("language"),
            "reader_note": ba.get("reader_note"),
        },
        "qa": {
            "problems_found": tr.get("qa_problems_found"),
            "corrections": tr.get("qa_corrections"),
        },
        "source_digest": _source_digest(tp),
    }


def _order(day: str, slug: str) -> bool:
    """True -> production is A."""
    h = hashlib.sha256(f"{day}#{slug}".encode()).digest()
    return h[0] % 2 == 0


def _packet(view_a: dict, view_b: dict) -> str:
    return (
        JUDGE_INSTRUCTIONS
        + "\n\n=== VERSION A ===\n" + json.dumps(view_a, ensure_ascii=False)
        + "\n\n=== VERSION B ===\n" + json.dumps(view_b, ensure_ascii=False)
        + "\n\nReturn the JSON object now."
    )


def _extract_json(text: str):
    text = text.strip()
    if text.startswith("```"):
        text = "\n".join(l for l in text.splitlines() if not l.strip().startswith("```"))
    try:
        return json.loads(text)
    except Exception:
        a, b = text.find("{"), text.rfind("}")
        if a >= 0 and b > a:
            try:
                return json.loads(text[a:b + 1])
            except Exception:
                return None
    return None


def _claude_judge(prompt: str, timeout: int = 900) -> dict | None:
    if not CLAUDE.exists():
        return None
    for _ in range(2):
        try:
            res = subprocess.run(
                [str(CLAUDE), "-p", "--model", "opus", "--output-format", "json",
                 "--tools", ""],
                input=prompt, capture_output=True, text=True, timeout=timeout,
                cwd=str(OUT_ROOT),
            )
        except subprocess.TimeoutExpired:
            continue
        if res.returncode != 0:
            continue
        try:
            outer = json.loads(res.stdout)
        except Exception:
            continue
        verdict = _extract_json(outer.get("result") or "")
        if isinstance(verdict, dict) and "A" in verdict and "B" in verdict:
            return verdict
    return None


def _unblind(verdict: dict, prod_is_a: bool) -> dict:
    a, b = verdict.get("A", {}), verdict.get("B", {})
    pref = verdict.get("preference")
    if prod_is_a:
        prod, sis = a, b
        win = {"A": "production", "B": "sister", "tie": "tie"}.get(pref, "invalid")
    else:
        prod, sis = b, a
        win = {"A": "sister", "B": "production", "tie": "tie"}.get(pref, "invalid")
    return {"production": prod, "sister": sis, "winner": win, "reason": verdict.get("reason", "")}


def _mean(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(sum(xs) / len(xs), 3) if xs else None


def _stage_log(path: Path) -> list[dict]:
    rows = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
    return rows


def mechanical(day: str) -> dict:
    calls = _stage_log(LOGS / f"sister-calls-{day}.jsonl")
    by_agent: dict[str, Counter] = defaultdict(Counter)
    cost = 0.0
    for c in calls:
        a = by_agent[c["agent"]]
        a["calls"] += 1
        a["first_try_valid"] += bool(c.get("first_try_valid"))
        a["retries"] += int(c.get("schema_retries") or 0)
        a["final_invalid"] += not c.get("final_valid", True)
        a["truncated"] += c.get("done_reason") == "length"
        cost += float(c.get("cost_usd") or 0)

    def stage_rows(root: Path, name: str) -> list[dict]:
        rows = []
        for d in (root / "output" / day).glob("_state/run-*"):
            rows += _stage_log(d / name)
        return rows

    sis_rows = stage_rows(SISTER, "run_stage_log.jsonl")
    prod_rows = stage_rows(PROD, "run_stage_log.jsonl")
    sis_fallbacks = sorted({
        f"{r['stage']}#{r.get('topic_index', '-')}:{k}"
        for r in sis_rows for k, v in r.items()
        if k.endswith("fallback_used") and v is True
    })
    degraded = sorted({
        f"{r['stage']}#{r.get('topic_index', '-')}" for r in sis_rows
        if r.get("status") in ("degraded", "failed")
    })
    prod_topic_cost = sum(
        float(r.get("cost_usd") or 0) for r in prod_rows
        if r.get("kind") == "topic"
    )
    return {
        "calls": len(calls),
        "sister_cost_usd": round(cost, 4),
        "prod_topic_stage_cost_usd": round(prod_topic_cost, 4),
        "first_try_valid_rate": round(
            sum(c["first_try_valid"] for c in by_agent.values())
            / max(1, sum(c["calls"] for c in by_agent.values() if c)), 3),
        "per_agent": {k: dict(v) for k, v in sorted(by_agent.items())},
        "sister_fallbacks": sis_fallbacks,
        "sister_degraded_or_failed": degraded,
    }


def structural(prod: dict, sis: dict) -> dict:
    def shape(tp):
        return {
            "sources": len(tp.get("sources") or []),
            "clusters": len(((tp.get("perspectives") or {}).get("position_clusters")) or []),
            "divergences": len(tp.get("divergences") or []),
            "voices_missing": len(((tp.get("what_is_missing") or {}).get("voices_missing")) or []),
            "body_chars": len(((tp.get("article") or {}).get("body")) or ""),
            "bias_findings": len(((tp.get("bias_analysis") or {}).get("language")) or []),
            "keys": sorted(tp.keys()),
        }
    p, s = shape(prod), shape(sis)
    return {"production": {k: v for k, v in p.items() if k != "keys"},
            "sister": {k: v for k, v in s.items() if k != "keys"},
            "same_top_level_keys": p["keys"] == s["keys"]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("date", nargs="?", default=_date.today().isoformat())
    ap.add_argument("--no-llm", action="store_true")
    args = ap.parse_args()
    day = args.date
    out = OUT_ROOT / day
    out.mkdir(parents=True, exist_ok=True)

    prod, sis = _tps(PROD, day), _tps(SISTER, day)
    pairs = [s for s in prod if s in sis]
    unmatched_prod = [s for s in prod if s not in sis]
    key, results = {}, {}
    for slug in pairs:
        prod_is_a = _order(day, slug)
        key[slug] = "production=A" if prod_is_a else "production=B"
        pv, sv = _judged_view(prod[slug]), _judged_view(sis[slug])
        a, b = (pv, sv) if prod_is_a else (sv, pv)
        packet = _packet(a, b)
        (out / f"packet-{slug}.txt").write_text(packet, encoding="utf-8")
        entry = {"structure": structural(prod[slug], sis[slug]), "verdicts": []}
        if not args.no_llm:
            for swap in (False, True):
                pa, pb = (a, b) if not swap else (b, a)
                v = _claude_judge(_packet(pa, pb))
                if v is None:
                    entry["verdicts"].append({"error": "judge failed"})
                    continue
                entry["verdicts"].append(_unblind(v, prod_is_a != swap))
        results[slug] = entry
    (out / "key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")

    mech = mechanical(day)
    # aggregate
    scores = {"production": defaultdict(list), "sister": defaultdict(list)}
    wins = Counter()
    problems = {"production": 0, "sister": 0}
    for entry in results.values():
        for v in entry["verdicts"]:
            if "error" in v:
                wins["judge_error"] += 1
                continue
            wins[v["winner"]] += 1
            for arm in ("production", "sister"):
                for d in DIMENSIONS:
                    scores[arm][d].append(v[arm].get(d))
                problems[arm] += len(v[arm].get("problems") or [])
    agg = {
        arm: {d: _mean(scores[arm][d]) for d in DIMENSIONS} for arm in scores
    }
    for arm in agg:
        agg[arm]["overall"] = _mean([x for d in DIMENSIONS for x in scores[arm][d]])
    summary = {
        "date": day,
        "topics_paired": len(pairs),
        "topics_missing_in_sister": unmatched_prod,
        "wins": dict(wins),
        "scores": agg,
        "problems_listed": problems,
        "mechanical": mech,
    }
    (out / "verdicts.json").write_text(
        json.dumps({"summary": summary, "per_topic": results}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    with (OUT_ROOT / "summary.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(summary, ensure_ascii=False) + "\n")

    lines = [f"# Sister judge — {day}", "",
             f"Paired topics: {len(pairs)}; missing in sister: {unmatched_prod or 'none'}", "",
             "| Dimension | Production (OpenRouter) | Sister (Ollama) |", "|---|---|---|"]
    for d in DIMENSIONS + ["overall"]:
        lines.append(f"| {d} | {agg['production'].get(d)} | {agg['sister'].get(d)} |")
    lines += ["", f"Preferences (2 blind judgements per topic, order swapped): {dict(wins)}",
              f"Problems listed by judges: {problems}", "",
              "## Mechanical", "```", json.dumps(mech, indent=1), "```", ""]
    for slug, entry in results.items():
        lines.append(f"## {slug}")
        lines.append("```\n" + json.dumps(entry["structure"], indent=1) + "\n```")
        for v in entry["verdicts"]:
            if "error" in v:
                lines.append("- judge error")
                continue
            lines.append(f"- winner: **{v['winner']}** — {v['reason']}")
            for arm in ("production", "sister"):
                for p in v[arm].get("problems") or []:
                    lines.append(f"  - {arm}: {p}")
        lines.append("")
    (out / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
