"""Deutsche Fassung der Kurzfassung. Python prüft Schlüssel, Längen und jede Zahl."""
import copy
import re

from ..model import HOLDERS, _list, holding
from .numbers import numbers

MAX = {"headline": 90, "question": 130, "label": 44, "answer": 140, "held_by": 60, "unit": 24, "statement": 210, "text": 330, "position_name": 72, "actor_name": 90, "actor_role": 70, "missing_name": 48}
# Eine Schreibweise auf der ganzen Seite. Gilt vor dem Glossar des Dossiers.
HOUSE = {"Kyiv": "Kiew", "IRGC": "Revolutionsgarde", "POW": "Kriegsgefangene", "POWs": "Kriegsgefangene", "Zelensky": "Selenskyj", "Zelenskyy": "Selenskyj",
         "Global South": "Globaler Süden", "Hormuz": "Hormus"}


def items(b):
    """(Schlüssel, Art, Behälter, Feld) aller Texte, in fester Reihenfolge. Doppelte Texte einmal."""
    out = [("headline", "headline", b, "headline")]
    out += [(f"s{i}", "text", s, "text") for i, s in enumerate(b["summary"])]
    for i, f in enumerate(b["facts"]):
        out.append((f"f{i}", "statement", f, "statement"))
        if f["stated_by"]:
            out.append((f"f{i}.by", "held_by", f, "stated_by"))
    for i, d in enumerate(b["disputes"]):
        out.append((f"d{i}", "question", d, "question"))
        for j, a in enumerate(d["answers"]):
            out += [(f"d{i}.{j}", "answer", a, "answer"), (f"d{i}.{j}.label", "label" if len(a["label"]) <= 40 else "answer", a, "label"), (f"d{i}.{j}.by", "held_by", a, "held_by")]
            if a["unit"]:
                out.append((f"d{i}.{j}.unit", "unit", a, "unit"))
    out += [(f"p{i}", "position_name", p, "short_name") for i, p in enumerate(b["position_names"])]
    out += [(f"m{i}", "missing_name", x, "short_name") for i, x in enumerate(b["missing_names"])]
    return out


def number_drift(en, de):
    """Zahlen, die auf nur einer Seite stehen. Ausgeschriebene Zahlen und 12-Stunden-Zeiten zählen als gleich."""
    a, b = numbers(en), numbers(de, "de")
    aw, bw = numbers(en, "en", True), numbers(de, "de", True)
    if re.search(r"\d\s*p\.?m\b", en, re.I):
        aw += [x + 12 for x in a if x < 12]
        bw += [x - 12 for x in b if 12 < x < 24]
    near = lambda x, ys: any(abs(x - y) <= 1e-9 * max(1, abs(x)) for y in ys)
    return [x for x in a if not near(x, bw)] + [x for x in b if not near(x, aw)]


def _glossary(m, tp_de, text):
    from src.translate import core
    try:
        idx = core.build_entity_index(m.tp, *core.load_tables())
        pairs = core.glossary_for(text, idx)
    except Exception:  # noqa: BLE001 - ein Glossarfehler darf die Übersetzung nicht verhindern
        pairs = []
    house = [{"en": k, "de": v} for k, v in HOUSE.items() if re.search(rf"\b{k}\b", text)]
    pairs = house + [p for p in pairs if p["en"] not in HOUSE]
    have = {p["en"] for p in pairs}
    de = {a["id"]: a.get("name") for a in _list(tp_de.get("actors"))}
    pairs += [{"en": n, "de": de[i]} for i, n in m.names.items() if de.get(i) and de[i] != n and n in text and n not in have]
    return pairs


SHORT = ("headline", "question", "held_by", "label", "position_name", "missing_name")


def fault(kind, en, de):
    """Verstöße einer deutschen Zeile gegen Länge, Zahlen und Schreibregeln."""
    out = []
    if len(de) > MAX[kind]:
        out.append(f"{len(de)} characters, at most {MAX[kind]} allowed")
    if d := number_drift(en, de):
        out.append(f"figures differ from the English: {[f'{v:g}' for v in d]}")
    if kind == "headline" and re.search(r",\s+(?:\w*[Mm]inisterium|\w*[Mm]ilitär|\w*[Bb]ehörden?|\w*[Rr]egierung|Armee|Kreml|Polizei|Pentagon)$", de):
        out.append("an attribution at the end needs a verb or goes to the front (\"Ministerium: …\")")
    if re.search(r"\b(von von|in in|für für|mit mit|auf auf)\b", de):
        out.append("a word stands twice in a row")
    if re.search(r"[\[\]]|\s[–—]\s", de):
        out.append("no brackets and no dashes")
    if len(de) < 0.4 * len(en) and len(en) > 60:
        out.append("something is missing")
    return out


async def _ask(call, slots, m, tp_de, log=None):
    """[(Schlüssel, Art, Text, Hintergrund)] -> ({Schlüssel: Deutsch}, offene Verstöße). Ein zweites Modell hält danach jede Zeile gegen das Englische."""
    from . import llm
    src = {k: (kind, t) for k, kind, t, _ in slots}
    text = "\n".join(t for _, t in src.values())

    def rules(x):
        got = {i["key"]: i["de"] for i in x["items"]}
        return [f"missing key {k}" for k in src if k not in got] + [f"unknown key {k}" for k in got if k not in src] + [
            f"{k}: {f}" for k, de in got.items() if k in src for f in fault(*src[k], de)]

    ctx = {"items": [{"key": k, "kind": kind, "text": t, "max": MAX[kind], "note": note} for k, kind, t, note in slots], "glossary": _glossary(m, tp_de, text),
           "context": {"headline": (tp_de.get("article") or {}).get("headline")}}
    out, left = await call.ask("brief_de", ctx, rules, tag=m.id)
    clean = lambda t: t.strip().replace("Kyjiw", "Kiew")
    got = {i["key"]: clean(i["de"]) for i in out["items"] if i["key"] in src}
    log = {} if log is None else log
    good = lambda c: c["key"] in got and not fault(*src[c["key"]], c["de"])
    # Erst jede Zeile mit dem großen Modell, dann die kurzen noch einmal mit dem anderen: Dort stehen Sprecher und Verb ohne Umgebung.
    for role, keys in (("de_check", list(got)), ("de_again", [k for k in got if src[k][0] in SHORT])):
        if not keys:
            continue
        ctx = {"date": m.id[3:13], "items": [{"key": k, "kind": kind, "en": t, "de": got[k], "max": MAX[kind], "note": note} for k, kind, t, note in slots if k in keys]}
        try:
            x, _ = await call.ask(role, ctx, lambda x: [f"{c['key']}: " + ("unknown key" if c["key"] not in got else "; ".join(fault(*src[c["key"]], c["de"]))) for c in x["changes"] if not good(c)], tag=m.id)
        except (llm.Failed, llm.Budget) as e:  # Dann gilt, was da ist, und das Protokoll sagt es.
            log["failed"] = f"{role}: {e}"[:300]
            continue
        for c in x["changes"]:
            ok = good(c)
            log.setdefault("changes", []).append({**c, "by": role, "en": src.get(c["key"], ("", ""))[1], "before": got.get(c["key"]), "applied": ok})
            if ok:
                got[c["key"]] = clean(c["de"])
                left = [f for f in left if not f.startswith(c["key"] + ":")]
    return got, left


async def translate(call, b, m, tp_de, log=None):
    """-> deutsche Kurzfassung gleicher Form. Wirft Failed, wenn eine Zahl oder Länge nicht stimmt."""
    from .llm import Failed
    g = copy.deepcopy(b)
    slots = items(g)
    label = {c.get("id"): ". ".join(x.rstrip(".") for x in (c.get("position_label"), c.get("position_summary")) if x) for c in m.positions}
    who = dict(m.missing)
    note = {f"p{i}": label.get(p["position_id"]) for i, p in enumerate(b["position_names"])} | {f"m{i}": who.get(x["index"], {}).get("description") for i, x in enumerate(b["missing_names"])}
    got, left = await _ask(call, [(k, kind, box[f], note.get(k) or None) for k, kind, box, f in slots], m, tp_de, log)
    if hard := [x for x in left if "missing key" in x or "figures differ" in x]:
        raise Failed("brief_de: " + "; ".join(hard[:6]))
    for k, kind, box, f in slots:
        box[f] = got[k].rstrip(".") if kind in ("headline", "label", "position_name", "missing_name", "held_by") else got[k]
    g["holders"] = await holders(call, b, m, tp_de, log)
    return g


async def renamed(call, b, g, m, before):
    """Bringt die fehlenden Stimmen der deutschen Fassung `g` auf den Stand der englischen. `before`: {index: früherer englischer Name}. Übersetzt nur neue Namen."""
    old, desc = {x["index"]: x["short_name"] for x in g["missing_names"]}, dict(m.missing)
    todo = [x for x in b["missing_names"] if x["index"] not in old or before.get(x["index"]) != x["short_name"]]
    got = (await _ask(call, [(f"m{x['index']}", "missing_name", x["short_name"], desc[x["index"]].get("description")) for x in todo], m, {}))[0] if todo else {}
    g["missing_names"] = [{**x, "short_name": (got.get(f"m{x['index']}") or old.get(x["index"]) or x["short_name"]).rstrip(".")} for x in b["missing_names"]]
    g["not_missing"], g["missing_checked"] = b.get("not_missing", []), True


async def holders(call, b, m, tp_de, log=None):
    """{Akteur: {name, role}} auf Deutsch für alle, die unter einer Position stehen. Leer, wenn es nicht gelingt: Dann gilt der Name des Dossiers."""
    from . import llm
    clusters = {c.get("id"): c for c in m.positions}
    ids = [a for p in b["position_names"] if "not_holders" in p for a in holding(clusters.get(p["position_id"], {}), p["not_holders"], m.actors)[:HOLDERS]]
    slots = []
    for i, a in enumerate(dict.fromkeys(ids)):
        slots.append((f"{a}.name", "actor_name", (b.get("holders") or {}).get(a, {}).get("name") or m.names[a], m.actors[a].get("role") or None))
        if m.actors[a].get("role"):
            slots.append((f"{a}.role", "actor_role", m.actors[a]["role"][:200], m.names[a]))
    if not slots:
        return {}
    try:
        got, left = await _ask(call, slots, m, tp_de, log)
    except (llm.Failed, llm.Budget) as e:
        if log is not None:
            log["failed"] = f"Namen: {e}"[:300]
        return {a: {"name": h["name"], "role": ""} for a, h in (b.get("holders") or {}).items()}  # Nie ein Name in fremder Schrift.
    bad = {x.split(":")[0] for x in left}
    return {a: {"name": got.get(f"{a}.name") or m.names[a], "role": "" if f"{a}.role" in bad else got.get(f"{a}.role", "").rstrip(".")} for a in dict.fromkeys(ids)}
