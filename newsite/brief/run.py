"""Kurzfassungen eines Tages: schreiben, prüfen, mit `--final` die Schlussredaktion, übersetzen, Themen zuordnen.

    python -m newsite.brief.run --packages output --date 2026-12-27 --out data/brief --themes data/themes.json

Liest `--packages` nur. Schreibt nach `--out/<Datum>/`: <id>.json und <id>.de.json. Protokolle mit Zitaten aus Artikeln
und Kosten gehen nach `--state/<Datum>/` und gehören nicht ins Repo.
Fertige Dossiers werden übersprungen, `--force` erzwingt einen neuen Lauf.
"""
import argparse
import asyncio
import copy
import json
import sys
import time
from pathlib import Path

from . import check, file_themes, final, german, holders, llm, material, missing, write
from .llm import dump

SCHEMA = "brief-1"


def published(b):
    """Ohne die Arbeitsfelder, die nur Schreib- und Prüfschritt brauchen."""
    b = copy.deepcopy(b)
    b.pop("must_know", None)
    for d in b["disputes"]:
        d.pop("why_not_both", None)
        for a in d["answers"]:
            a.pop("statement_ids", None)
    return b


async def one(call, m):
    """-> (Kurzfassung oder None, Protokoll). Ein zweiter Text, wenn der erste nicht trägt."""
    log = {"id": m.id, "fulltext": m.texts_known, "rounds": []}
    findings = None
    for _ in (1, 2):
        b, left, repairs = await write.write(call, m, findings)
        step = {"rule_errors": left, "repairs": repairs}
        log["rounds"].append(step)
        if b is None:
            findings = [{"problem": x} for x in left + repairs]
            continue
        step["draft"] = b
        b, rows, n = await check.check(call, b, m)
        step.update(units=n, changes=rows)
        if b is not None:
            return {"schema": SCHEMA, "id": m.id, **b}, log
        findings = [{k: r[k] for k in ("kind", "before", "verdict", "problem")} for r in rows if not r["after"]]
    return None, log


async def dossier(call, day, out, state, tp_id, force=False, last=False, status=None):
    f, f_de, f_log = out / f"{tp_id}.json", out / f"{tp_id}.de.json", state / f"{tp_id}.log.json"
    t0, status = time.monotonic(), {} if status is None else status
    m = material.load(day, tp_id)
    if f.exists() and not force:
        b, status["brief"] = json.loads(f.read_text("utf-8")), "vorhanden"
    else:
        for old in (f, f_de):
            old.unlink(missing_ok=True)
        b, log = await one(call, m)
        dump(f_log, log)  # Schon hier, damit bei einem Abbruch der bezahlte Stand nicht verloren geht.
        if b and last:
            part = {}
            try:
                log["before_final"], (b, log["final"]) = b, await final.edit(call, b, m, log=part)
                status["final"] = sum(e["applied"] for e in log["final"]["edits"])
            except (llm.Failed, llm.Budget) as e:  # Ohne Schlussredaktion gilt der geprüfte Text.
                status["final"], log["final_open"] = f"ausgefallen: {e}"[:300], part
        if b:
            try:
                log["not_holders"] = await holders.check(call, b, m)
            except (llm.Failed, llm.Budget) as e:  # Ohne Prüfung steht niemand unter den Positionen.
                log["not_holders"], status["holders"] = [], f"ausgefallen: {e}"[:300]
                for r, p in zip(holders.table(b, m), b["position_names"]):
                    p["not_holders"] = [h["id"] for h in r["holders"]]
            try:
                log["not_missing"] = await missing.check(call, b, m)
            except (llm.Failed, llm.Budget) as e:
                status["missing"] = f"ausgefallen: {e}"[:300]
        dump(f_log, log)
        status["brief"] = "geschrieben" if b else "zurückgehalten"
        if b:
            b = published(b)
            dump(f, b)
    de = day / "de" / f"{tp_id}.de.json"
    if b and de.exists() and (force or not f_de.exists()):
        from scripts.publish_de import splice_de
        tp_de = splice_de(m.tp, json.loads(de.read_text("utf-8")).get("items", []))
        said = {}
        dump(f_de, await german.translate(call, b, m, tp_de, said))
        status["de"] = f"ohne Abgleich: {said['failed']}" if "failed" in said else "geschrieben"
        old = json.loads(f_log.read_text("utf-8")) if f_log.exists() else {}
        dump(f_log, {**old, "german": said})
    status["seconds"] = round(time.monotonic() - t0)
    return status


async def day_run(call, packages, date, out, state, themes=None, only=None, force=False, last=False):
    day = packages / date
    ids = [p.stem for p in sorted(day.glob("tp-*.json")) if p.name.count(".") == 1 and (not only or p.stem in only)]
    report = {"date": date, "backend": call.where, "dossiers": {}, "new_themes": []}

    async def safe(i):
        status = {}
        try:
            return await dossier(call, day, out / date, state / date, i, force, last, status)
        except Exception as e:  # noqa: BLE001 - ein Dossier darf die anderen nicht aufhalten
            return {**status, "error": f"{type(e).__name__}: {e}"[:600]}

    for i, r in zip(ids, await asyncio.gather(*map(safe, ids))):
        report["dossiers"][i] = r
    if themes and ids:
        try:
            data = json.loads(themes.read_text("utf-8"))
            heads = headlines(packages, out, {i for i in data["assignments"]})
            todo = []
            for i in ids:
                h, s = head(packages, out, i)
                todo.append({"id": i, "headline": h, "summary": s})
            report["new_themes"] = await file_themes.assign(call, data, todo, heads)
            file_themes.save(data, themes)
        except Exception as e:  # noqa: BLE001
            report["themes_error"] = f"{type(e).__name__}: {e}"[:600]
    report["usd"], report["by_role"] = round(call.spent, 4), call.by_role
    return report


def head(packages, out, tp_id):
    f = out / tp_id[3:13] / f"{tp_id}.json"
    if f.exists():
        b = json.loads(f.read_text("utf-8"))
        return b["headline"], " ".join(s["text"] for s in b["summary"])
    a = json.loads((packages / tp_id[3:13] / f"{tp_id}.json").read_text("utf-8")).get("article") or {}
    return a.get("headline") or "", a.get("summary") or ""


def headlines(packages, out, ids):
    got = {}
    for i in ids:
        try:
            got[i] = head(packages, out, i)[0]
        except (OSError, ValueError):
            pass
    return got


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--packages", type=Path, required=True)
    a.add_argument("--date", required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--state", type=Path, default=Path("state/brief"))
    a.add_argument("--themes", type=Path)
    a.add_argument("--only", nargs="*")
    a.add_argument("--force", action="store_true")
    a.add_argument("--final", action="store_true", help="Schlussredaktion vor der Übersetzung")
    a.add_argument("--budget", type=float, default=1.0, help="Kostengrenze dieses Laufs in Dollar")
    o = a.parse_args(argv)
    if o.out.resolve() == o.packages.resolve() or o.packages.resolve() in o.out.resolve().parents:
        a.error("--out darf nicht im Ordner der Produktion liegen")
    call = llm.Caller(limit_usd=o.budget, log_file=o.state / o.date / "calls.jsonl")
    r = asyncio.run(day_run(call, o.packages, o.date, o.out, o.state, o.themes, o.only, o.force, o.final))
    dump(o.state / o.date / "report.json", r)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    # Ein ausgefallener Prüfschritt hält die Seite nicht auf, aber der Lauf soll sich melden.
    weak = [i for i, d in r["dossiers"].items() if "error" in d or any(str(d.get(k, "")).startswith(("ausgefallen", "ohne Abgleich")) for k in ("final", "holders", "missing", "de"))]
    return 1 if r.get("themes_error") or weak else 0


if __name__ == "__main__":
    sys.exit(main())
