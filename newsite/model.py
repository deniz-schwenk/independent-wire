"""Topic Package -> Dossier der neuen Seite. Hier wird gezählt, sonst nirgends."""
import re

from .texts import GROUPS, STATE_GROUPS, country, region

SCHEMA = "2.0"
LIMITS = {"headline": 90, "label": 32, "short_name": 40, "summary_words": 100}
TIERS = ("stated", "reported")
HOLDERS = 6  # Namen unter einer Position, der Rest als Zahl


class ContractError(ValueError):
    """Ein Feld verletzt den Datenvertrag; das Dossier erscheint dann ohne Kurzfassung."""

# Schalter für Positionen und fehlende Stimmen. Beide bleiben auf der Seite (Entscheidung vom 30.12.2026).
# False nimmt sie von der Seite, aus der Kurzfassung und aus allen Prüfschritten.
LISTS = True


def _list(x):
    return x if isinstance(x, list) else []


def _speaking(tp):
    """IDs der Akteure, die selbst sprechen oder deren Aussage berichtet wird.

    `evidence_type` steht an den Zitaten. Bei Funden der Recherche fehlt es: Eine Aussage ohne Stufe gilt wie in der
    Produktion als berichtet, sonst hieße eine Gruppe stumm, die im Dossier spricht. Fehlt die Stufe überall, zählen die Stufen der Positionen.
    """
    spoken, seen_tier = set(), False
    for a in _list(tp.get("actors")):
        quotes = [q for q in _list(a.get("quotes")) if isinstance(q, dict)]
        seen_tier = seen_tier or any(q.get("evidence_type") for q in quotes)
        if any(q["evidence_type"] in TIERS if q.get("evidence_type") else q.get("position") or q.get("verbatim") for q in quotes):
            spoken.add(a["id"])
    if seen_tier:
        return spoken
    only_mentioned, active = set(), set()
    for c in _list((tp.get("perspectives") or {}).get("position_clusters")):
        for t in TIERS:
            active.update(_list(c.get(t)))
        only_mentioned.update(_list(c.get("mentioned")))
    return {a["id"] for a in _list(tp.get("actors"))} - (only_mentioned - active)


def _shorten(text, limit=60):
    """Notbehelf, bis die Positionen-Stage Kurznamen liefert: erster Satzteil."""
    s = re.split(r"\s*(?:[,;:(–—]|\s(?:obwohl|sowie|deren|dessen|although|though|whose|who|which|beyond|despite)\b)", text.strip())[0].strip(" .")
    if len(s) < 4:
        s = text.strip(" .")
    if len(s) > limit:
        s = s[:limit].rsplit(" ", 1)[0].rstrip(" ,") + " …"
    return s


def refuted(entry, actors, speaking):
    """Widerlegt die eigene Akteursliste den Eintrag? Nur bei gleichem Typ und genanntem Land."""
    kind, text = entry.get("type"), entry.get("description", "")
    if kind not in GROUPS["en"]:
        return False
    named = {c for c in re.findall(r"[A-Z][\w'-]+(?: [A-Z][\w'-]+)*", text) if country(c)}
    if len(named) != 1:
        return False
    land = named.pop()
    return any(
        a["id"] in speaking and a.get("type") == kind
        and re.search(rf"\b{re.escape(land)}\b", f"{a.get('role', '')} {a.get('name', '')}")
        for a in actors
    )


def check_brief(brief, source_ids, position_ids):
    """Harte Prüfungen der Kurzfassung. Wirft ContractError mit allen Gründen."""
    bad = []

    def ids(where, xs):
        if not xs or any(x not in source_ids for x in xs):
            bad.append(f"{where}: Quellen fehlen oder sind unbekannt")

    head = brief.get("headline") or ""
    if not head or len(head) > LIMITS["headline"]:
        bad.append("headline: leer oder zu lang")
    summary = _list(brief.get("summary"))
    if not summary:
        bad.append("summary: leer")
    if sum(len(s.get("text", "").split()) for s in summary) > LIMITS["summary_words"]:
        bad.append("summary: zu lang")
    for i, s in enumerate(summary):
        ids(f"summary[{i}]", _list(s.get("source_ids")))
    for i, f in enumerate(_list(brief.get("facts"))):
        ids(f"facts[{i}]", _list(f.get("source_ids")))
    for i, d in enumerate(_list(brief.get("disputes"))):
        if d.get("kind") not in ("account", "figure", "assessment"):
            bad.append(f"disputes[{i}].kind")
        answers = _list(d.get("answers"))
        if len(answers) < 2:
            bad.append(f"disputes[{i}]: weniger als zwei Antworten")
        for j, a in enumerate(answers):
            ids(f"disputes[{i}].answers[{j}]", _list(a.get("source_ids")))
            if not a.get("held_by"):
                bad.append(f"disputes[{i}].answers[{j}].held_by")
            v = a.get("value")
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0):
                bad.append(f"disputes[{i}].answers[{j}].value")
    for p in _list(brief.get("position_names")):
        if p.get("position_id") not in position_ids:
            bad.append(f"position_names: {p.get('position_id')}")
    if bad:
        raise ContractError("; ".join(bad))


def holding(cluster, wrong, known):
    """Kennungen derer, die eine Position vertreten, in fester Reihenfolge."""
    return [a for a in dict.fromkeys(x for t in TIERS for x in _list(cluster.get(t))) if a in known and a not in wrong]


def build(tp, tp_lang, lang, brief=None, brief_lang=None, theme=None):
    """Ein Dossier in einer Sprache.

    `tp` ist immer das englische Topic Package: Daraus wird gezählt. `tp_lang` liefert nur Wörter.
    """
    src = _list(tp.get("sources"))
    src_l = {s["id"]: s for s in _list(tp_lang.get("sources"))}
    act = _list(tp.get("actors"))
    act_l = {a["id"]: a for a in _list(tp_lang.get("actors"))}
    persp, persp_l = tp.get("perspectives") or {}, tp_lang.get("perspectives") or {}
    if brief and "perspectives" in brief:  # Die Kurzfassung hat die Aussagen selbst sortiert. Dann gelten die Listen des Dossiers nicht.
        persp, persp_l = brief["perspectives"], {}
    clusters = _list(persp.get("position_clusters"))
    clusters_l = {c.get("id"): c for c in _list(persp_l.get("position_clusters"))}
    degraded = []

    if brief:
        try:
            check_brief(brief, {s["id"] for s in src}, {c.get("id") for c in clusters})
        except ContractError as e:
            degraded.append(f"brief: {e}")
            brief = None
    else:
        degraded.append("brief: fehlt")
    words = (brief_lang or brief) if brief else None

    outlet = {s["id"]: s.get("outlet") or "?" for s in src}
    outlets = lambda xs: list(dict.fromkeys(outlet[x] for x in xs if x in outlet))

    sources = []
    for s in src:
        c = country(s.get("country"))
        sources.append({
            "id": s["id"], "outlet": outlet[s["id"]], "country": c, "region": region(c) if c else None,
            "lang": s.get("language") or "", "url": s.get("url") or "",
            "title": (src_l.get(s["id"]) or s).get("title") or s.get("title") or "",
        })

    speaking = _speaking(tp)
    actors = [{
        "id": a["id"], "name": (act_l.get(a["id"]) or a).get("name") or a["name"], "type": a.get("type") or "",
        "role": (act_l.get(a["id"]) or a).get("role") or "", "speaks": a["id"] in speaking,
    } for a in act]
    if lang != "en":  # Eine Rolle, die niemand übersetzt hat, steht nicht englisch auf der deutschen Seite.
        plain = {a["id"]: a.get("role") for a in act}
        for a in actors:
            a["role"] = "" if a["role"] == plain[a["id"]] else a["role"]
    voices = [a for a in actors if a["speaks"]]
    groups = {g: sum(a["type"] == g for a in voices) for g in GROUPS["en"]}

    # Namen und Rollen übersetzt die Kurzfassung selbst. Eine Rolle ohne Übersetzung steht auf der deutschen Seite nicht.
    own = (words or {}).get("holders") or {}
    by_id = {a["id"]: own.get(a["id"]) or {"name": a["name"], "role": a["role"] if lang == "en" else ""} for a in actors}
    names = {p["position_id"]: p.get("short_name") for p in _list((words or {}).get("position_names"))}
    hidden = {p["position_id"] for p in _list((words or {}).get("position_names")) if p.get("hidden")}
    # Ohne geprüfte Zuordnung (`not_holders` fehlt) nennt die Seite niemanden.
    wrong = {p["position_id"]: p["not_holders"] for p in _list((words or {}).get("position_names")) if "not_holders" in p}
    positions = []
    for c in clusters:
        if c.get("id") in hidden:
            continue
        cl = clusters_l.get(c.get("id")) or c
        label = cl.get("position_label") or c.get("position_label") or ""
        short = cl.get("short_name") or names.get(c.get("id")) or label.rstrip(".")
        positions.append({
            "id": c.get("id"), "short_name": short,
            "sources": len(set(_list(c.get("source_ids")))),
            "holders": [by_id[a] for a in holding(c, wrong[c.get("id")], by_id)] if c.get("id") in wrong else [],
        })
    positions.sort(key=lambda p: -p["sources"])

    given = _list(persp.get("missing_positions"))
    given_l = _list(persp_l.get("missing_positions"))
    miss_names = {m.get("index"): m.get("short_name") for m in _list((words or {}).get("missing_names"))}
    missing = []
    for i, m in enumerate(given):
        if refuted(m, act, speaking) or i in _list((brief or {}).get("not_missing")):
            continue
        ml = given_l[i] if len(given_l) == len(given) else m
        kind = m.get("type") if m.get("type") in GROUPS["en"] else None
        missing.append({
            "group": kind, "short_name": ml.get("short_name") or miss_names.get(i) or _shorten(ml.get("description", "")),
            "state": "thin" if kind and groups[kind] else "absent",
        })

    facts = []
    for f in _list((words or {}).get("facts")):
        o = outlets(f["source_ids"])
        if len(o) < 2 and not f.get("stated_by"):
            degraded.append("fact: nur ein Medium, nicht gezeigt")
            continue
        facts.append({"statement": f["statement"], "stated_by": f.get("stated_by"), "outlets": o})

    disputes = []
    for d, d_en in zip(_list((words or {}).get("disputes")), _list((brief or {}).get("disputes"))):
        answers = [{
            "answer": a["answer"], "label": a.get("label") or a["answer"], "held_by": a["held_by"],
            "value": e.get("value"), "unit": e.get("unit"), "unit_word": a.get("unit"), "outlets": outlets(e["source_ids"]),
        } for a, e in zip(d["answers"], d_en["answers"])]
        disputes.append({
            "question": d["question"], "kind": d_en["kind"], "answers": answers,
            "sources": len({x for e in d_en["answers"] for x in e["source_ids"]}),
        })
    disputes.sort(key=lambda d: (d["kind"] == "assessment", -d["sources"]))
    if all(d["kind"] == "assessment" for d in disputes):
        disputes = disputes[:1]

    article = tp_lang.get("article") or {}
    summary = [{"text": s["text"], "outlets": outlets(s["source_ids"])} for s in _list((words or {}).get("summary"))]
    if not summary and article.get("summary"):
        summary = [{"text": article["summary"], "outlets": []}]

    theme = theme or {}
    return {
        "schema": SCHEMA, "id": tp["id"], "date": tp["id"][3:13], "lang": lang, "degraded": degraded, "has_brief": bool(words),
        "theme": theme.get("theme"), "also": theme.get("also"),
        "headline": (words or {}).get("headline") or (article.get("headline") or "").rstrip("."),
        "sub": "" if words else article.get("subheadline") or "",
        "summary": summary, "facts": facts, "disputes": disputes, "positions": positions if LISTS else [],
        "positions_checked": bool((brief or {}).get("positions_checked")),
        # Ungeprüft behauptet die Seite nicht, dass jemand fehlt.
        "missing": missing if LISTS and (brief or {}).get("missing_checked") else None,
        "sources": sources, "actors": actors,
        "counts": {
            "sources": len(sources), "outlets": len({s["outlet"] for s in sources}),
            "languages": len({s["lang"] for s in sources if s["lang"]}), "voices": len(voices), "actors": len(actors),
            "state": sum(groups[g] for g in STATE_GROUPS), "groups": groups,
        },
    }


def form(d):
    """Welche Grafik ein Streitpunkt bekommt. Feste Regel, kein Modell."""
    vals = [a for a in d["answers"] if a["value"] is not None]
    units = {(a["unit"] or "").lower() for a in vals}
    if len(vals) >= 2 and len(units) == 1:
        whole = all(float(a["value"]).is_integer() for a in vals)
        big = max(a["value"] for a in vals)
        if d["kind"] != "figure" and len(vals) == 2 and whole and 5 <= big and units != {"%"}:
            return "strokes"
        if big > 0:
            return "ladder"
    return "clash" if len(d["answers"]) == 2 else "patterns"
