"""Positionen und fehlende Stimmen aus den Notizen, die beim Lesen der Artikel entstanden sind.

Jede Aussage hat eine Kennung, einen Sprecher und eine Quelle. Das kleine Modell sortiert nur Kennungen, danach sucht es übersehene. Wer unter einer Position steht
und wie viele Quellen sie hat, folgt daraus und wird nicht geschrieben. Das ersetzt die Stufe `perspective` der Produktion und die
Prüfungen, die deren Listen nachbesserten. Danach prüfen `holders` jede Zuordnung und `missing` jede fehlende Stimme.

    python -m newsite.brief.notes --packages output --date 2026-12-31 --out state/listen --budget 0.3

schreibt nur die beiden Listen, ohne Text und Übersetzung, zum Prüfen nach `--out/<Datum>/`.
"""
import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

from . import holders, llm, material, missing
from .llm import Budget, Failed, dump
from .write import SIZE, _shorten

MOST = {"positions": 12, "missing": 6}
TWO = re.compile(r",(?!\d{3})|;|\band\b(?=[^:]*:)", re.I)  # Zwei Aussagen in einem Namen oder zwei Parteien vor dem Doppelpunkt


def speakers(m):
    """[{name, role, group, statements}]: alle Aussagen, nach Sprecher geordnet, wer am meisten sagt zuerst."""
    out, dates = {}, {s["id"]: s.get("estimated_date") for s in m.sources}
    for s in m.statements():
        if s["speaks"] and (s["position"] or s["quote"]):
            a = m.actors.get(m.speaker(s))
            who = {"name": a["name"], "role": a.get("role") or "", "group": a.get("type") or ""} if a else {"name": s["actor"], "role": s["role"], "group": s["type"]}
            row = out.setdefault(a["id"] if a else s["actor"].casefold(), {**who, "statements": []})
            row["statements"].append({"id": s["id"], "date": dates[s["source_id"]], "says": s["position"], **({"quote": s["quote"]} if s["quote"] else {})})
    return sorted(out.values(), key=lambda r: -len(r["statements"]))


async def sort(call, m):
    """-> (perspectives, Namen, Protokoll). `perspectives` hat die Form des Dossiers, damit Seite, Prüfung und Übersetzung nichts Neues lernen müssen."""
    meta, said = m.tp.get("metadata") or {}, {s["id"]: s for s in m.statements() if s["speaks"]}
    ctx = {"title": meta.get("title") or "", "selection_reason": meta.get("selection_reason") or "", "speakers": speakers(m),
           "outlets": [{"outlet": s.get("outlet"), "country": s.get("country"), "language": s.get("language")} for s in m.sources]}

    def rules(x):
        out = [] if x["positions"] or not said else ["positions: there are statements, so there is at least one position"]
        for i, p in enumerate(x["positions"]):
            if lost := [s for s in p["statement_ids"] if s not in said]:
                out.append(f"positions[{i}]: {lost} are not ids of statements")
            if TWO.search(p["short_name"]):
                out.append(f"positions[{i}].short_name: one claim and at most one party before the colon, no comma. Split it, or keep the claim that all its statements carry")
            if len(p["short_name"]) > SIZE["position"]:
                out.append(f"positions[{i}].short_name: {len(p['short_name'])} characters, at most {SIZE['position']} allowed")
        out += [f"missing[{i}].short_name: {len(r['short_name'])} characters, at most {SIZE['missing']} allowed" for i, r in enumerate(x["missing"]) if len(r["short_name"]) > SIZE["missing"]]
        return out + [f"{k}: {len(x[k])} entries, at most {n} allowed" for k, n in MOST.items() if len(x[k]) > n]

    x, left = await call.ask("notes", ctx, rules, tag=m.id)
    clusters, names, log = [], [], {"rule_errors": left, "left_out": []}
    for p in x["positions"][:MOST["positions"]]:
        ids = [s for s in dict.fromkeys(p["statement_ids"]) if s in said and m.speaker(said[s])]
        if not ids:
            log["left_out"].append(p["short_name"])
            continue
        short = p["short_name"].strip().rstrip(".")
        k = f"pc-{len(clusters) + 1:03d}"
        who = list(dict.fromkeys(a for s in ids if (a := m.speaker(said[s]))))
        clusters.append({"id": k, "position_label": p["claim"], "statement_ids": ids, "source_ids": list(dict.fromkeys(said[s]["source_id"] for s in ids)), "stated": who})
        names.append({"position_id": k, "short_name": short if len(short) <= SIZE["position"] else _shorten(short, SIZE["position"])})
    log["swept"] = await sweep(call, m, ctx["speakers"], clusters, names, said)
    gone = [r for r in x["missing"][:MOST["missing"]] if len(r["short_name"]) <= SIZE["missing"]]
    persp = {"position_clusters": clusters, "missing_positions": [{"type": r["group"], "description": f"{r['short_name'].rstrip('.')}. {r['why']}"} for r in gone]}
    log["unassigned"] = len(set(said) - {s for c in clusters for s in c["statement_ids"]})
    return persp, {"position_names": names, "missing_names": [{"index": i, "short_name": r["short_name"].strip().rstrip(".")} for i, r in enumerate(gone)]}, log


async def sweep(call, m, rows, clusters, names, said):
    """Zweiter Blick auf alle Aussagen: Welche tragen eine der Positionen noch? Ergänzt `clusters`, gibt die Funde zurück. Ohne ihn zählt die Seite nur zu wenig."""
    if not clusters:
        return {}
    ctx = {"positions": [{"id": c["id"], "short_name": n["short_name"], "claim": c["position_label"], "found": c["statement_ids"]} for c, n in zip(clusters, names)], "speakers": rows}
    want = [c["id"] for c in clusters]

    def rules(x):
        out = [] if sorted(p["id"] for p in x["positions"]) == want else [f"positions: each of {want} once"]
        return out + [f"{p['id']}: {lost} are not ids of statements" for p in x["positions"] if (lost := [s for s in p["statement_ids"] if s not in said])]
    try:
        x, _ = await call.ask("sweep", ctx, rules, tag=m.id)
    except (Failed, Budget) as e:
        return {"failed": str(e)[:300]}
    found = {}
    for p in x["positions"]:
        c = next((c for c in clusters if c["id"] == p["id"]), None)
        new = [s for s in dict.fromkeys(p["statement_ids"]) if c and s in said and s not in c["statement_ids"] and m.speaker(said[s])]
        if new:
            found[p["id"]] = new
            c["statement_ids"] = ids = c["statement_ids"] + new
            c["source_ids"], c["stated"] = list(dict.fromkeys(said[s]["source_id"] for s in ids)), list(dict.fromkeys(m.speaker(said[s]) for s in ids))
    return found


def adopt(b, m, persp, names=None):
    """Die sortierten Listen gelten für Kurzfassung und Material. Was die eigene Akteursliste widerlegt, fällt gleich weg."""
    m.adopt(persp)
    b["perspectives"] = persp
    if names:
        b["position_names"] = [dict(p) for p in names["position_names"]]
        alive = {i for i, _ in m.missing}
        b["missing_names"] = [dict(x) for x in names["missing_names"] if x["index"] in alive]
    return b


def settle(b, m, dropped):
    """Nach der Prüfung zählt eine Position nur noch Quellen mit einer Aussage, die sie ganz trägt. Bleibt keine, fällt sie weg."""
    said = {s["id"]: s for s in m.statements()}
    out, lines = {}, {(r["position_id"], r["line"]) for r in dropped if r.get("line")}
    for r in dropped:
        if not r.get("line"):
            out.setdefault(r["position_id"], set()).add(r["id"])
    for c in b["perspectives"]["position_clusters"]:
        ids = [s for s in c.get("statement_ids") or [] if m.speaker(said[s]) not in out.get(c["id"], ()) and (c["id"], s) not in lines]
        c["statement_ids"], c["source_ids"] = ids, list(dict.fromkeys(said[s]["source_id"] for s in ids))
        if not ids:
            for p in b["position_names"]:
                if p["position_id"] == c["id"]:
                    p["hidden"] = True
    b["positions_checked"] = True


async def lists(call, m):
    """Sortieren, nachsuchen, prüfen. -> Was auf der Seite stünde und das Protokoll dazu."""
    b = {"position_names": [], "missing_names": []}
    persp, names, log = await sort(call, m)
    adopt(b, m, persp, names)
    log["not_holders"] = await holders.check(call, b, m)
    settle(b, m, log["not_holders"])
    log["not_missing"] = await missing.check(call, b, m)
    said, pos = {s["id"]: s for s in m.statements()}, {c["id"]: c for c in b["perspectives"]["position_clusters"]}
    shown = [{"short_name": p["short_name"], "sources": len(c["source_ids"]), "holders": [m.names[a] for a in c["stated"] if a not in p["not_holders"]],
              "statements": [{k: said[s][k] for k in ("id", "source_id", "actor", "position", "quote")} for s in c["statement_ids"]]}
             for p in b["position_names"] if not p.get("hidden") for c in [pos[p["position_id"]]]]
    return {"id": m.id, "positions": sorted(shown, key=lambda p: -p["sources"]), "hidden": [p["short_name"] for p in b["position_names"] if p.get("hidden")],
            "missing": [x["short_name"] for x in b["missing_names"]], "log": log}


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("--packages", "--out"):
        a.add_argument(k, type=Path, required=True)
    a.add_argument("--date", required=True)
    a.add_argument("--budget", type=float, default=0.3)
    o = a.parse_args(argv)
    if o.out.resolve() == o.packages.resolve() or o.packages.resolve() in o.out.resolve().parents:
        a.error("--out darf nicht im Ordner der Produktion liegen")
    day, call = o.packages / o.date, llm.Caller(limit_usd=o.budget, log_file=o.out / o.date / "calls.jsonl")

    async def all_():
        ids = [p.stem for p in sorted(day.glob("tp-*.json")) if p.name.count(".") == 1]
        return ids, await asyncio.gather(*(lists(call, material.load(day, i)) for i in ids), return_exceptions=True)
    ids, got = asyncio.run(all_())
    for i, x in zip(ids, got):
        dump(o.out / o.date / f"{i}.json", {"id": i, "error": repr(x)[:600]} if isinstance(x, BaseException) else x)
    print(json.dumps({"usd": round(call.spent, 4), "by_role": call.by_role, "failed": [i for i, x in zip(ids, got) if isinstance(x, BaseException)]}, ensure_ascii=False, indent=1))
    return int(any(isinstance(x, BaseException) for x in got))


if __name__ == "__main__":
    sys.exit(main())
