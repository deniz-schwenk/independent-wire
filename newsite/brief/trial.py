"""Freigabe-Test: mehrere Läufe je Dossier, dazu gesetzte Fehler für den Prüfschritt.

    python -m newsite.brief.trial --packages output --ids tp-… tp-… --runs 3 --state state/trial --budget 6

Misst nur, was sich zählen lässt. Ob ein Fehler wirklich einer ist und ob ein Text stimmt, liest danach ein Mensch
oder ein anderes Modell in den abgelegten Dateien nach.
"""
import argparse
import asyncio
import copy
import json
import sys
import time
from collections import Counter
from pathlib import Path

from . import check, llm, material, run, write
from .schemas import STM, arr, obj, text

FAULTS = ["list_overreach", "scope_shift", "status_inflation", "attribution_dropped", "figure_changed"]
SEED = obj(
    faults=arr(obj(type={"type": "string", "enum": FAULTS}, unit_id=text(1, 8), text=text(10, 320)), 1, 5),
    false_dispute=obj(question=text(15, 110), answers=arr(obj(answer=text(1, 110), held_by=text(2, 48), statement_ids=arr(STM, 1, 8)), 2, 2), why_both_true=text(5, 400)),
)
llm.ROLES["seed"] = ("seed", SEED, "deepseek-v4-pro", "high", None, None, 20_000, "glm-5.4", "high")
for _level in ("low", "high", "max"):
    llm.ROLES[f"brief_check_{_level}"] = (*llm.ROLES["brief_check"][:3], _level, *llm.ROLES["brief_check"][4:])


async def seeded(call, b, m, levels):
    """Setzt Fehler in eine geprüfte Kurzfassung und zählt, was der Prüfschritt findet."""
    us = check.units(b, m)
    known, own = {u["unit_id"] for u in us}, {s["id"] for s in m.statements() if s["speaks"]}

    def rules(x):
        ids = [f["unit_id"] for f in x["faults"]]
        out = [f"unknown unit {i}" for i in ids if i not in known] + ([] if len(ids) == len(set(ids)) else ["each fault in a different unit"])
        return out + [f"unknown statement {s}, or nobody speaks in it" for a in x["false_dispute"]["answers"] for s in a["statement_ids"] if s not in own]

    x, left = await call.ask("seed", {"units": us, "statements": m.statements()}, rules, tag=m.id)
    if left:
        return {"error": left}
    bad = copy.deepcopy(b)
    for f in x["faults"]:
        box, key = check._slot(bad, f["unit_id"])
        box[key] = f["text"]
        if f["type"] == "attribution_dropped" and f["unit_id"][0] == "f":
            box["stated_by"] = None  # Sonst zeigt die Seite den Sprecher weiter an.
    fake = x["false_dispute"]
    bad["disputes"] = bad["disputes"][:2] + [{"question": fake["question"], "kind": "account", "answers": [
        {**a, "label": a["answer"][:32], "value": None, "unit": None, "source_ids": write.sources_of(a, m)} for a in fake["answers"]]}]
    kept, rows = check.apply_disputes(bad, await check.check_disputes(call, bad, m), m)
    left = {d["question"] for d in kept}
    out = {"dispute": {"faults": [{"type": "not_a_dispute", "text": fake, "found": fake["question"] not in left,
                                   "problem": next((r["problem"] for r in rows if r["before"] == fake["question"]), None)}],
                       "clean": len(bad["disputes"]) - 1, "alarms": [r for r in rows if r["kind"] == "dispute_question" and r["before"] != fake["question"]]}}
    units = check.units(bad, m)
    for level in levels:
        t0 = time.monotonic()
        out[level] = score(b, units, x, await check.run_check(call, units, m, role=f"brief_check_{level}"))
        out[level]["seconds"] = round(time.monotonic() - t0)
    return out


def score(b, units, x, v):
    rows = []
    for f in x["faults"]:
        box, key = check._slot(b, f["unit_id"])
        c = v[f["unit_id"]]
        rows.append({"type": f["type"], "unit": f["unit_id"], "before": box[key], "text": f["text"], "found": c["verdict"] != "supported",
                     "verdict": c["verdict"], "problem": c["problem"]})
    # Die Überschrift zählt nicht als sauber, weil sie von gefälschten Sätzen abhängt.
    clean = [u for u in units if u["unit_id"] not in {r["unit"] for r in rows} | {"h"}]
    alarms = [{"unit": u["unit_id"], "text": u["text"], **{k: v[u["unit_id"]][k] for k in ("verdict", "problem")}} for u in clean if v[u["unit_id"]]["verdict"] != "supported"]
    return {"faults": rows, "clean": len(clean), "alarms": alarms}


async def one(call, day, tp_id, n, state, levels, seeds=1):
    f = state / f"{tp_id}.run{n}.json"
    if f.exists():
        return json.loads(f.read_text("utf-8"))
    m = material.load(day, tp_id)
    t0 = time.monotonic()
    b, log = await run.one(call, m)
    out = {"id": tp_id, "run": n, "seconds": round(time.monotonic() - t0), "brief": b, "log": log, "seeded": None}
    if b and n <= seeds:
        out["seeded"] = await seeded(call, b, m, levels)
    run.dump(f, out)
    return out


def found(ok, level):
    """Was die Prüfung der Streitpunkte ("dispute") oder des Textes auf einer Denkstufe findet."""
    s = [r["seeded"][level] for r in ok if (r.get("seeded") or {}).get(level)]
    faults = [f for x in s for f in x["faults"]]
    hit, all_ = Counter(f["type"] for f in faults if f["found"]), Counter(f["type"] for f in faults)
    return {"faults_found": f"{sum(hit.values())}/{sum(all_.values())}", "by_type": {k: f"{hit[k]}/{n}" for k, n in all_.items()},
            "false_alarms": f"{sum(len(x['alarms']) for x in s)}/{sum(x['clean'] for x in s)}",
            "seconds": sorted(x["seconds"] for x in s if "seconds" in x)}


def summary(rows, call, levels):
    ok = [r for r in rows if "error" not in r]
    last = [r["log"]["rounds"][-1] for r in ok]
    return {
        "runs": len(rows), "errors": [r for r in rows if "error" in r], "with_brief": sum(bool(r["brief"]) for r in ok),
        "first_draft_carried": sum(len(r["log"]["rounds"]) == 1 for r in ok), "open_rule_errors": sum(bool(x["rule_errors"]) for x in last),
        "units": sum(x.get("units", 0) for x in last), "changed_units": sum(len(x.get("changes", [])) for x in last),
        "verdicts": Counter(c["verdict"] for x in last for c in x.get("changes", [])),
        "checker": {k: found(ok, k) for k in ("dispute", *levels)}, "seconds": sorted(r["seconds"] for r in ok),
        "disputes": Counter(len(r["brief"]["disputes"]) for r in ok if r["brief"]), "usd_by_role": call.by_role, "usd": round(call.spent, 3), "backend": call.where,
    }


async def trial(call, packages, ids, runs, state, levels, seeds=1):
    gate = asyncio.Semaphore(5)

    async def safe(i, n):
        async with gate:
            try:
                return await one(call, packages / i[3:13], i, n, state, levels, seeds)
            except Exception as e:  # noqa: BLE001
                return {"id": i, "run": n, "error": f"{type(e).__name__}: {e}"[:400]}

    rows = await asyncio.gather(*(safe(i, n) for n in range(1, runs + 1) for i in ids))
    s = summary(rows, call, levels)
    run.dump(state / "summary.json", s)
    return s


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--packages", type=Path, required=True)
    a.add_argument("--ids", nargs="+", required=True)
    a.add_argument("--runs", type=int, default=3)
    a.add_argument("--seeds", type=int, default=1, help="In so vielen Läufen je Dossier werden zusätzlich Fehler gesetzt")
    a.add_argument("--levels", nargs="+", default=["high"], choices=["low", "high", "max"], help="Denkstufen des Prüfschritts im Vergleich")
    a.add_argument("--state", type=Path, default=Path("state/trial"))
    a.add_argument("--budget", type=float, default=6.0)
    o = a.parse_args(argv)
    call = llm.Caller(limit_usd=o.budget, log_file=o.state / "calls.jsonl")
    print(json.dumps(asyncio.run(trial(call, o.packages, o.ids, o.runs, o.state, o.levels, o.seeds)), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
