"""Prüfschritt in drei Aufrufen: Text und Fakten, Streitpunkte, fehlende Stimmen. Python prüft den Prüfer.

Text und Fakten werden mit den Artikeltexten verglichen. Bei den Streitpunkten geht es um eine andere Frage: Hat der
Genannte das gesagt, antwortet es auf die Frage, und können beide Antworten zugleich stimmen?
Namen von Positionen und fehlenden Stimmen werden berichtigt, aber nie gestrichen.
"""
import asyncio
import copy
import re

from .llm import Failed
from .numbers import in_material
from .write import LABEL, SIZE, caption, hints, holds, is_paper, problems, sources_of, stems

LIMIT = {"headline": SIZE["headline"], "fact": SIZE["statement"], "summary_sentence": 280}
CORRECTED = """# AFTER CORRECTIONS

The brief was corrected after a first check. `corrections` lists what changed and why; `after: null` means the piece was removed. Some units here carry \
the corrected text, others touch the same point. Check them all afresh, and hold them to the findings in `corrections`: a unit that repeats a corrected \
error has the same error. Where a question was removed, `problem` says why its two sides do not contradict each other or what a party did not say; a unit is wrong \
only if it still says so.

"""


# ---------------------------------------------------------------- Text und Fakten

def units(b, m):
    """Zerlegt Überschrift, Kurztext und Fakten. Reihenfolge und Kennungen sind fest."""
    out = [{"unit_id": "h", "kind": "headline", "text": b["headline"],
            "source_ids": list(dict.fromkeys(x for s in b["summary"] for x in s["source_ids"]))}]
    out += [{"unit_id": f"s{i}", "kind": "summary_sentence", "text": s["text"], "source_ids": s["source_ids"]} for i, s in enumerate(b["summary"], 1)]
    return out + [{"unit_id": f"f{i}", "kind": "fact", "text": f["statement"], "source_ids": f["source_ids"], "stated_by": f["stated_by"]}
                  for i, f in enumerate(b["facts"], 1)]


def judge(us, checks, m):
    """Urteil je Einheit nach der Gegenprobe. Zweiter Wert: Einheiten, deren Prüfung nicht zählt."""
    got, void, out = {}, {}, {}
    for c in checks:
        got.setdefault(c["unit_id"], c)
    for u in us:
        c = got.get(u["unit_id"])
        if c is None:
            void[u["unit_id"]] = "no entry for this unit"
            continue
        v = c["verdict"]
        # Ein Beleg zählt auch aus einer Quelle, die die Einheit nicht nennt. Sie kommt dann zu ihren Quellen dazu.
        found = [e for e in c["evidence"] if e["source_id"] in m.outlet and m.contains(e["source_id"], e["passage"])]
        if c["evidence"] and not found:
            void[u["unit_id"]] = "none of the passages is a literal copy from the source it names"
            continue
        if v == "supported":
            hit = c.get("contradicted_by")
            if not found:
                void[u["unit_id"]] = "supported without a passage"
                continue
            if u["kind"] == "fact":
                # Eine zugeschriebene Aussage wird nicht falsch, weil jemand anderes etwas anderes sagt.
                if hit and not u["stated_by"] and hit["source_id"] not in u["source_ids"] and m.contains(hit["source_id"], hit["passage"]):
                    v = "unsupported"
                    c = {**c, "problem": f"{hit['source_id']} contradicts it: {hit['passage']}", "replacement": None}
                elif len(m.outlets([e["source_id"] for e in found])) < 2:
                    void[u["unit_id"]] = "a supported fact needs copied passages from two different outlets"
                    continue
        out[u["unit_id"]] = {**c, "verdict": v, "evidence": found}
    return out, void


def silent_cuts(us, checks):
    """Wörter, die ein Ersatztext nebenbei verliert, ohne dass der Befund sie nennt. Eine Korrektur darf nicht mehr ändern, als sie begründet."""
    old, out = {u["unit_id"]: u["text"] for u in us}, []
    for c in checks:
        if c["replacement"] and c["unit_id"] in old:
            gone = stems(old[c["unit_id"]]) - stems(c["replacement"]) - stems(c["problem"] or "")
            words = [w for w in dict.fromkeys(re.findall(r"\w+", old[c["unit_id"]])) if len(w) > 6 and w.lower()[:6] in gone]
            if words:
                out.append(f"{c['unit_id']}: the replacement also drops {words}. Put back what the passages bear out, or say in problem why it is wrong")
    return out


async def run_check(call, us, m, corrections=None, role="brief_check"):
    """Ein Aufruf, dazu höchstens eine Nachfrage für fehlende oder ungültige Einheiten."""
    done, todo, note = {}, us, {}
    dates = {s["id"]: s.get("estimated_date") for s in m.sources}
    others = [{k: s[k] for k in ("source_id", "actor", "position")} | {"date": dates[s["source_id"]]} for s in m.statements() if s["speaks"]]
    for turn in (1, 2):
        ctx = {"units": todo, "evidence": m.evidence({x for u in todo for x in u["source_ids"]}), "other_statements": others, "counts": m.counts(), "hints": hints(todo, m)}
        add = ""
        if corrections:
            ctx["corrections"] = corrections
            add = CORRECTED
        if turn == 2:
            ctx["invalid"] = note
            add += "# SECOND CHECK\n\nYour first check of these units could not be used. `invalid` gives the reason for each. Check them again."
        res, _ = await call.ask(role, ctx, lambda x: silent_cuts(todo, x["checks"]), addendum=add, tag=m.id)
        ok, note = judge(todo, res["checks"], m)
        done.update(ok)
        todo = [u for u in todo if u["unit_id"] in note]
        if not todo:
            break
    for u in todo:  # Ohne gültige Prüfung steht eine Aussage nicht auf der Seite.
        done[u["unit_id"]] = {"unit_id": u["unit_id"], "evidence": [], "verdict": "unsupported", "speaker": None,
                              "problem": f"not checked: {note[u['unit_id']]}", "replacement": None}
    return done


def _slot(b, uid):
    """(Behälter, Schlüssel) der Einheit in der Kurzfassung."""
    if uid == "h":
        return b, "headline"
    field, key = {"s": ("summary", "text"), "f": ("facts", "statement")}[uid[0]]
    return b[field][int(uid[1:]) - 1], key


def usable(u, c, m, b):
    """Darf der Ersatztext hinein? Länge, und keine neuen Verstöße gegen den Vertrag."""
    r = (c["replacement"] or "").strip()
    if not r or r == u["text"] or len(r) > LIMIT[u["kind"]]:
        return None
    if u["kind"] == "headline":
        r = r.rstrip(".")
    trial = copy.deepcopy(b)
    box, key = _slot(trial, u["unit_id"])
    box[key] = r
    before = problems(b, m)
    return r if not [p for p in problems(trial, m) if p not in before and not re.match(r"summary: \d+ words|must_know", p)] else None


def apply(b, us, verdicts, m):
    """Ersetzt, berichtigt den Sprecher oder streicht. -> (Kurzfassung oder None, Protokoll)"""
    old, b = b, copy.deepcopy(b)
    drop, rows = set(), []
    for u in us:
        c = verdicts.get(u["unit_id"])
        if not c:
            continue
        box, key = _slot(b, u["unit_id"])
        who = (c.get("speaker") or "").strip() if u["kind"] == "fact" else ""
        who = who if who and who != u["stated_by"] else None
        new = usable(u, c, m, old) if c["verdict"] != "supported" else None
        if c["verdict"] != "supported":
            rows.append({"unit": u["unit_id"], "kind": u["kind"], "verdict": c["verdict"], "problem": c["problem"], "before": u["text"],
                         "after": new or (u["text"] if who else None), "speaker": who, "passages": c["evidence"]})
            if not new and not who:
                drop.add(u["unit_id"])
                continue
            box[key] = new or box[key]
            if who:
                box["stated_by"] = who
        if u["kind"] != "headline":
            box["source_ids"] = list(dict.fromkeys(box["source_ids"] + [e["source_id"] for e in c["evidence"]]))[:12]
    if "h" in drop:
        return None, rows
    b["summary"] = [x for i, x in enumerate(b["summary"], 1) if f"s{i}" not in drop]
    # Ein berichtigter Fakt braucht weiter zwei gelesene Medien.
    b["facts"] = [x for i, x in enumerate(b["facts"], 1) if f"f{i}" not in drop and len(m.outlets(x["source_ids"], read_only=True)) >= 2]
    return (b if holds(b) else None), rows


# ---------------------------------------------------------------- Streitpunkte

def dispute_input(b, m):
    src = {s["id"]: s for s in m.sources}
    said = [{**{k: s[k] for k in ("id", "source_id", "actor", "role", "position", "quote")}, "outlet": m.outlet[s["source_id"]],
             "date": src[s["source_id"]].get("estimated_date")} for s in m.statements() if s["speaks"]]
    cited = {x for d in b["disputes"] for a in d["answers"] for x in sources_of(a, m)}
    # Dazu die Artikel, in denen dieselben Personen sonst noch sprechen: Dort steht oft die klarere Antwort.
    who = {s["actor"] for d in b["disputes"] for a in d["answers"] for s in m.said(a["statement_ids"])}
    more = [s["source_id"] for s in m.statements() if s["speaks"] and s["actor"] in who and s["source_id"] not in cited and m.text.get(s["source_id"])]
    cited |= set(list(dict.fromkeys(more))[:max(0, 12 - len(cited))])
    return {"disputes": [{"id": f"d{i}", "question": d["question"], "kind": d["kind"], "answers": [
        {"id": f"a{j}", "answer": a["answer"], "held_by": a["held_by"], "statement_ids": a["statement_ids"]} for j, a in enumerate(d["answers"], 1)]}
        for i, d in enumerate(b["disputes"], 1)], "statements": said, "counts": m.counts(),
        "articles": [{k: e[k] for k in ("source_id", "outlet", "date", "title", "text", "summary")} for e in m.evidence(cited)]}


def _proven(a, m):
    """Mindestens eine Belegstelle steht wörtlich in der genannten Quelle."""
    return any(p["source_id"] in m.outlet and m.contains(p["source_id"], p["passage"]) for p in a["passages"])


async def check_disputes(call, b, m, corrections=None):
    """-> {d1: Urteil}. Fehlt ein Streitpunkt in der Antwort, fällt er weg."""
    if not b["disputes"]:
        return {}
    want = {f"d{i}": {f"a{j}" for j in range(1, len(d["answers"]) + 1)} for i, d in enumerate(b["disputes"], 1)}
    own = {s["id"] for s in m.statements() if s["speaks"]}

    def rules(x):
        out = []
        for d in x["disputes"]:
            if {a["id"] for a in d["answers"]} != want.get(d["id"]):
                out.append(f"{d['id']}: list exactly the answers {sorted(want.get(d['id'], []))}")
            for a in d["answers"]:
                w = f"{d['id']} {a['id']}"
                out += [f"{w}: unknown statement id {s}" for s in a["statement_ids"] if s not in own]
                if a["status"] == "holds":
                    if not a["statement_ids"]:
                        out.append(f"{w}: an answer that holds needs the ids of the statements that give it")
                    if not _proven(a, m):
                        out.append(f"{w}: an answer that holds needs a passage copied character by character from the source it names")
                    if a["gap"] and not a["answer"]:
                        out.append(f"{w}: gap names something the party did not say; give a corrected answer without it, or a status other than holds")
                if a["held_by"] and is_paper(a["held_by"], m):
                    out.append(f"{w}: {a['held_by']} is an outlet or a report, not a party; name the party whose statement it reports")
                if a["answer"] and not 0 < len(a["label"] or "") <= LABEL:
                    out.append(f"{w}: a corrected answer needs a label of at most {LABEL} characters")
                out += [f"{w}.{k}: {len(a[k])} characters, at most {SIZE[k]} allowed" for k in ("answer", "held_by") if a[k] and len(a[k]) > SIZE[k]]
            if (d["verdict"] == "dispute") == bool(d["because"]):
                left = sum(a["status"] == "holds" for a in d["answers"])
                if d["verdict"] == "dispute":
                    out.append(f"{d['id']}: because names why all answers can be true, so the verdict cannot be dispute")
                elif d["verdict"] == "compatible" and left >= 2:
                    out.append(f"{d['id']}: at least two answers hold and because is null; if none of its values fits, the parties contradict each other and the verdict is dispute")
        return out + [f"missing dispute {k}" for k in want if k not in {d["id"] for d in x["disputes"]}]

    ctx, add = dispute_input(b, m), ""
    if corrections:
        ctx["corrections"] = corrections
        add = ("# AFTER CORRECTIONS\n\nThe short text of the same brief was checked against the articles. `corrections` lists what was wrong there and why. "
               "An answer that makes the same claim has the same error. Correct it, or give it the status it deserves.")
    res, _ = await call.ask("dispute_check", ctx, rules, addendum=add, tag=m.id)
    return {d["id"]: d for d in res["disputes"]}


def apply_disputes(b, found, m):
    """-> (Streitpunkte, Protokoll)"""
    keep, rows = [], []
    for i, d in enumerate(copy.deepcopy(b["disputes"]), 1):
        c = found.get(f"d{i}")

        def note(uid, kind, verdict, problem, before, after=None, passages=()):
            rows.append({"unit": uid, "kind": kind, "verdict": verdict, "problem": problem, "before": before, "after": after, "passages": list(passages)})

        if c is None or c["verdict"] != "dispute" or c["because"]:
            note(f"d{i}", "dispute_question", "not_a_dispute" if c else "unsupported", (c["both_true"] or c["reason"]) if c else "not checked", d["question"])
            continue
        by, answers = {a["id"]: a for a in c["answers"]}, []
        for j, a in enumerate(d["answers"], 1):
            before, r = f"{a['held_by']}: {a['answer']}", by.get(f"a{j}")
            ids = [s["id"] for s in m.said(r["statement_ids"])] if r else []
            if not ids or r["status"] != "holds" or not _proven(r, m) or (r["gap"] and not r["answer"]):
                note(f"d{i}a{j}", "dispute_answer", r["status"] if r and r["status"] != "holds" else "not_said", r and (r["gap"] or r["said"]), before,
                     passages=r["passages"] if r else ())
                continue
            a["statement_ids"], a["source_ids"] = ids, list(dict.fromkeys(s["source_id"] for s in m.said(ids)))
            new, who, label = ((r[k] or "").strip(" .\"“”«»") for k in ("answer", "held_by", "label"))
            if who and len(who) <= SIZE["held_by"] and not is_paper(who, m):
                a["held_by"] = who
            if new and new != a["answer"] and len(new) <= SIZE["answer"] and not re.search(r"[\"“”«»]", new + label):
                a["answer"], a["label"] = new, label if 0 < len(label) <= LABEL else caption(new)
            if a["value"] is not None and not any(in_material(a["value"], m.haystack(x)) for x in a["source_ids"]):
                a["value"] = a["unit"] = None
            if (after := f"{a['held_by']}: {a['answer']}") != before:
                note(f"d{i}a{j}", "dispute_answer", "scope_shift", r["gap"] or r["said"], before, after, r["passages"])
            answers.append(a)
        if d["kind"] == "figure" and sum(a["value"] is not None for a in answers) < 2:
            d["kind"] = "account"
        if len(answers) < 2:
            note(f"d{i}", "dispute_question", "unsupported", "fewer than two answers left", d["question"])
            continue
        q = (c["question"] or "").strip()
        if q and q != d["question"] and q.endswith("?") and len(q) <= SIZE["question"]:
            note(f"d{i}", "dispute_question", "scope_shift", "The question was fitted to what was said.", d["question"], q)
            d["question"] = q
        keep.append({**d, "answers": answers})
    return keep, rows


# ---------------------------------------------------------------- Fehlende Stimmen und Namen

async def check_names(call, b, m):
    """-> (Felder der Kurzfassung, Protokoll). Namen werden berichtigt, nie gestrichen. Nur wer spricht, fehlt nicht."""
    desc, pos = dict(m.missing), {c.get("id"): c for c in m.positions}
    out, rows = {"position_names": copy.deepcopy(b["position_names"]), "missing_names": [], "not_missing": []}, []
    if not b["missing_names"] and not b["position_names"]:
        return out, rows
    ctx = {"missing": [{"id": f"m{i}", "short_name": x["short_name"], "group": desc[x["index"]].get("type"), "description": desc[x["index"]].get("description")}
                       for i, x in enumerate(b["missing_names"], 1)],
           "positions": [{"id": f"p{i}", "short_name": p["short_name"], "label": pos[p["position_id"]].get("position_label"),
                          "summary": pos[p["position_id"]].get("position_summary")} for i, p in enumerate(b["position_names"], 1)],
           # Was andere über jemanden berichten, ist nicht dessen eigene Stimme.
           "speakers": [{**{k: s[k] for k in ("name", "role", "group")}, "says": says} for s in m.speakers
                        if (says := [t for _, t in m.own(s["id"], True)][:10])],
           "outlets": [{"outlet": s.get("outlet"), "country": s.get("country"), "language": s.get("language")} for s in m.sources]}
    want, names = {x["id"] for x in ctx["missing"]}, {p["id"] for p in ctx["positions"]}

    def rules(x):
        got = [r["id"] for r in x["missing"]]
        return ([] if set(got) == want and len(got) == len(want) else [f"missing: list each of these ids once: {sorted(want)}"]) + [
            f"{r['id']}: verdict partly needs a short_name for the part that is still missing" for r in x["missing"] if r["verdict"] == "partly" and not r["short_name"]] + [
            f"{r['id']}: short_name has {len(r['short_name'])} characters, at most {SIZE['missing']} allowed" for r in x["missing"] if len(r["short_name"] or "") > SIZE["missing"]] + [
            f"{r['id']}: unknown id, or short_name longer than {SIZE['position']} characters" for r in x["wrong_names"] if r["id"] not in names or len(r["short_name"]) > SIZE["position"]]

    res, _ = await call.ask("voice_check", ctx, rules, tag=m.id)
    note = lambda uid, kind, verdict, problem, before, after: rows.append(
        {"unit": uid, "kind": kind, "verdict": verdict, "problem": problem, "before": before, "after": after, "passages": []})
    for r in res["wrong_names"]:
        c = next((x for x in ctx["positions"] if x["id"] == r["id"]), None)
        new = stems(r["short_name"])
        # Eine Berichtigung nimmt ihre Wörter aus Bezeichnung und Zusammenfassung. Sonst behauptet sie selbst etwas Neues.
        if c and len(new & stems(f"{c['label']} {c['summary']} {c['short_name']}")) >= 0.7 * len(new) and len(r["short_name"]) <= SIZE["position"]:
            p = out["position_names"][int(r["id"][1:]) - 1]
            note(r["id"], "position_name", "scope_shift", r["problem"], p["short_name"], r["short_name"])
            p["short_name"] = r["short_name"].strip().rstrip(".")
    known, by = {s["name"] for s in m.speakers} | set(m.outlet.values()), {r["id"]: r for r in res["missing"]}
    for i, x in enumerate(b["missing_names"], 1):
        r = by.get(f"m{i}") or {"speakers": [], "said_on_it": None, "verdict": "missing", "short_name": None}
        named = [n for n in r["speakers"] if n in known]  # Ein Name, den es nicht gibt, widerlegt nichts.
        new = (r["short_name"] or "").strip().rstrip(".")
        new = new if new and len(new) <= SIZE["missing"] and new != x["short_name"] else None
        if r["verdict"] == "present" and named and r["said_on_it"]:
            note(f"m{i}", "missing_voice", "voice_present", f"{', '.join(named)}: {r['said_on_it']}", x["short_name"], None)
            out["not_missing"].append(x["index"])
            continue
        if new and (r["verdict"] == "missing" or named):
            note(f"m{i}", "missing_voice", "scope_shift", ", ".join(named) or "The name was wider than the description.", x["short_name"], new)
            x = {**x, "short_name": new}
        out["missing_names"].append(x)
    return out, rows


# ---------------------------------------------------------------- Zusammen

async def _or(job, otherwise):
    """Fällt eine Nebenprüfung aus, geht es ohne sie weiter: ungeprüfte Streitpunkte entfallen, Namen bleiben."""
    try:
        return await job
    except Failed:
        return otherwise


async def check(call, b, m):
    """Erst Text und Namen, dann die Streitpunkte im Licht der Funde, dann alles Geänderte und Verwandte im Text noch einmal.

    Der Reihe nach, weil Text und Streitpunkte dasselbe behaupten: Was an einer Stelle falsch war, darf an der anderen nicht stehen bleiben.
    -> (Kurzfassung oder None, Protokoll, Zahl der Einheiten)
    """
    us = units(b, m)
    total = len(us) + sum(1 + len(d["answers"]) for d in b["disputes"]) + len(b["missing_names"]) + len(b["position_names"])
    kept = {k: b[k] for k in ("position_names", "missing_names")} | {"not_missing": []}
    brief_rows = lambda rs: [{k: r[k] for k in ("before", "after", "problem")} for r in rs]
    first, (names, name_rows) = await asyncio.gather(run_check(call, us, m), _or(check_names(call, b, m), (kept, [])))
    b1, rows = apply(b, us, first, m)
    if b1 is None:
        return None, rows + name_rows, total
    found = await _or(check_disputes(call, b, m, brief_rows(r for r in rows if r["verdict"] != "loaded_wording")), {})
    disputes, dispute_rows = apply_disputes(b, found, m)
    b1.update(disputes=disputes, **names)
    log = rows + dispute_rows + name_rows
    # Auch der Grund, aus dem eine Frage entfiel, geht mit: Oft steht dieselbe Behauptung in der Überschrift.
    wrong = rows + [r for r in dispute_rows if r["kind"] == "dispute_answer" or not r["after"]]
    texts = {r["after"] for r in rows if r["after"]}
    again = [u for u in units(b1, m) if u["text"] in texts or any(len(stems(u["text"]) & stems(r["before"])) >= 3 for r in wrong)]
    if again:
        b1, more = apply(b1, again, await run_check(call, again, m, brief_rows(wrong)), m)
        log += [{**r, "round": 2} for r in more]
    return b1, log, total
