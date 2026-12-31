"""Wer unter einer Position steht, muss sie auch vertreten.

Die Zuordnung kommt aus dem Dossier. Dort steht manchmal jemand bei einer Position, der nur zum selben Thema gesprochen hat.
Ein kleines Modell hält jeden Namen gegen dessen eigene Aussagen. Es streicht nur, es fügt niemanden hinzu.

    python -m newsite.brief.holders --packages output --briefs data/brief --date 2026-12-28 --state state/holders

holt diese Prüfung und die der fehlenden Stimmen für fertige Kurzfassungen nach und ergänzt sie in der englischen und der deutschen Datei.
"""
import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

from . import german, llm, material, missing
from .llm import dump
from ..model import TIERS, _list

OTHERS = re.compile(r"\b(others|among them|and more)\b", re.I)
LATIN, OTHER = re.compile("[A-Za-z]"), re.compile("[\u0370-\u1cff\u2e80-\uffef]")
SAYS = 14  # Aussagen je Sprecher, zuerst die aus den Quellen der Position
CHUNK = 4  # Positionen je Aufruf. In einem Zug denkt das kleine Modell bis an die Ausgabegrenze.


def table(b, m):
    """[{id, short_name, holders: [{id, name, role, says: [{id, date, text}]}]}] in der Reihenfolge der Kurzfassung."""
    pos, out, dates = {c.get("id"): c for c in m.positions}, [], {s["id"]: s.get("estimated_date") for s in m.sources}
    for i, p in enumerate(b["position_names"], 1):
        c = pos.get(p["position_id"], {})
        near = set(_list(c.get("source_ids")))
        mine = [s for s in m.statements() if s["id"] in set(c.get("statement_ids") or ())]  # Aussagen, auf denen die Zuordnung beruht

        def says(a):
            if mine:
                return [{"id": s["id"], "date": dates.get(s["source_id"]), "text": s["position"] + (f' ("{s["quote"]}")' if s["quote"] else "")} for s in mine if m.speaker(s) == a]
            own = dict.fromkeys(t for _, t in sorted(m.own(a), key=lambda x: x[0] not in near))  # Listen des Dossiers kennen keine Kennungen
            return [{"id": f"t{n}", "date": None, "text": t} for n, t in enumerate(list(own)[:SAYS], 1)]

        out.append({"id": f"p{i}", "short_name": p["short_name"],
                    "holders": [{"id": a, "name": m.names[a], "role": m.actors[a].get("role") or "", "says": says(a)}
                                for a in dict.fromkeys(x for t in TIERS for x in _list(c.get(t))) if a in m.names]})
    return out


async def check(call, b, m):
    """-> Protokoll. Schreibt in `b` je Position `not_holders`: Kennungen, die nicht unter ihr stehen sollen.

    Eine Zeile mit `line` nennt eine Aussage, die den Namen der Position nicht trägt, obwohl ihr Sprecher bleibt. Ihre Quelle zählt nicht.
    """
    rows, log = table(b, m), []
    todo = [{**r, "holders": [h for h in r["holders"] if h["says"]]} for r in rows if not b["position_names"][int(r["id"][1:]) - 1].get("hidden")]
    todo = [r for r in todo if r["holders"]]
    want = {r["id"]: {h["id"]: {s["id"] for s in h["says"]} for h in r["holders"]} for r in todo}

    def rules(g):
        def check(x):
            got = {p["id"]: [h["id"] for h in p["holders"]] for p in x["positions"]}
            bad = [f"{r['id']}: list each of its holders once" for r in g if sorted(got.get(r["id"], [])) != sorted(want[r["id"]])]
            for p in x["positions"]:
                for h in p["holders"]:
                    if lost := set(h["lines"]) - want.get(p["id"], {}).get(h["id"], set()):
                        bad.append(f"{p['id']} {h['id']}: {sorted(lost)} are not lines of this holder")
                    if h["holds"] != bool(h["lines"]):
                        bad.append(f"{p['id']} {h['id']}: holds is true exactly when lines is not empty")
            return bad
        return check

    out = {}
    if todo:
        parts = [todo[i:i + CHUNK] for i in range(0, len(todo), CHUNK)]
        for x, _ in await asyncio.gather(*(call.ask("holder_check", {"title": (m.tp.get("metadata") or {}).get("title") or "", "positions": g}, rules(g), tag=f"{m.id} {g[0]['id']}") for g in parts)):
            out |= {(p["id"], h["id"]): h for p in x["positions"] for h in p["holders"] if h["id"] in want.get(p["id"], ())}
    b["holders"] = {}
    for r, p in zip(rows, b["position_names"]):
        p["not_holders"] = []
        for h in r["holders"]:
            v = out.get((r["id"], h["id"]))
            lines = {s["id"] for s in h["says"]}
            kept = lines & set(v["lines"]) if v else set()
            holds = bool(v and v["holds"] and kept and (v["in_group"] or OTHERS.search(r["short_name"])))
            spelled = LATIN.search(h["name"]) or v and v["latin"] and LATIN.search(v["latin"]) and not OTHER.search(v["latin"])
            # "Brazil, China and others" schließt niemanden aus.
            if holds and spelled:
                log += [{"position": r["short_name"], "position_id": p["position_id"], "id": h["id"], "name": h["name"], "holds": True, "line": s["id"], "why": s["text"][:300]}
                        for s in h["says"] if s["id"] not in kept]
                if not LATIN.search(h["name"]):  # Die Seite nennt den Namen in lateinischer Schrift.
                    b["holders"][h["id"]] = {"name": v["latin"].strip(), "role": h["role"] if LATIN.search(h["role"]) else ""}
                continue
            p["not_holders"].append(h["id"])
            log.append({"position": r["short_name"], "position_id": p["position_id"], "id": h["id"], "name": h["name"], "holds": holds, "why": v["why"] if v else "no statement of their own in the material, or a name in another script without a known spelling"})
    return log


async def day_run(call, packages, briefs, date):
    out = {}
    for f in sorted((briefs / date).glob("tp-*.json")):
        if f.name.count(".") > 1:
            continue
        b = json.loads(f.read_text("utf-8"))
        m, before = material.load(packages / date, f.stem), {x["index"]: x["short_name"] for x in b["missing_names"]}
        if "perspectives" in b:
            m.adopt(b["perspectives"])
        out[f.stem] = {"holders": await check(call, b, m), "missing": await missing.check(call, b, m)}
        dump(f, b)
        g = f.with_suffix(".de.json")
        if g.exists():
            x = json.loads(g.read_text("utf-8"))
            for p, q in zip(x["position_names"], b["position_names"]):
                p["not_holders"] = q["not_holders"]
            x["holders"] = await german.holders(call, b, m, {})
            await german.renamed(call, b, x, m, before)
            dump(g, x)
    return out


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("--packages", "--briefs", "--state"):
        a.add_argument(k, type=Path, required=True)
    a.add_argument("--date", required=True)
    a.add_argument("--budget", type=float, default=0.2)
    o = a.parse_args(argv)
    if o.briefs.resolve() == o.packages.resolve() or o.packages.resolve() in o.briefs.resolve().parents:
        a.error("--briefs darf nicht im Ordner der Produktion liegen")
    call = llm.Caller(limit_usd=o.budget, log_file=o.state / o.date / "calls.jsonl")
    r = asyncio.run(day_run(call, o.packages, o.briefs, o.date))
    dump(o.state / o.date / "holders.json", {"usd": round(call.spent, 4), "dropped": r})
    print(json.dumps({"usd": round(call.spent, 4), "dropped": r}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
