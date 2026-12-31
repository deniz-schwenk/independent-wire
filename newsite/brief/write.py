"""Kurzfassung schreiben lassen und alles prüfen, was sich zählen lässt."""
import json
import re
from pathlib import Path

from ..model import _shorten
from .counts import WHAT, higher, undated
from .material import norm
from .numbers import in_material, numbers

FOLLOWUP = Path(__file__).parent / "prompts" / "brief" / "FOLLOWUP.md"
LEXICON = Path(__file__).resolve().parents[2] / "config" / "bias_lexicon.json"
WORDS, WORDS_MAX = (50, 90), 100  # Ziel des Modells; darüber kürzt Python
# Was die Seite trägt. Die Prompts nennen für Namen kleinere Zielmaße, damit nicht jeder Entwurf wegen eines Namens zurückgeht.
SIZE = {"headline": 78, "statement": 180, "question": 120, "answer": 120, "label": 40, "held_by": 60, "position": 60, "missing": 48}
LABEL = 40  # Der Prompt nennt 32.
PERIOD = re.compile(r"first day|(?:24|48|\d+) hours|whole (?:truce|period)|entire|since |by (?:noon|midnight|\d)|during the (?:day|truce)|throughout|on (?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day", re.I)
TAIL = re.compile(r",\s+(?:[a-z]+|Kremlin|Pentagon)$")  # "…, ministry"
QUOTED = re.compile(r"[\"“«]([^\"”»]+)[\"”»]")


def is_paper(who, m):
    """Ist der Genannte ein Medium und keine Partei?"""
    w = who.strip().casefold()
    return w in m.papers or bool(re.match(r"(news |media |press )?(reports?|outlets?|media)\b", w))


def problems(b, m):
    """Verstöße gegen den Vertrag, auf Englisch, weil sie an das Modell zurückgehen."""
    out, known, pos = [], set(m.outlet), {c.get("id") for c in m.positions}

    def ids(where, xs):
        bad = [x for x in xs if x not in known]
        if bad:
            out.append(f"{where}: unknown source ids {bad}")

    for i, f in enumerate(b["facts"]):
        ids(f"facts[{i}]", f["source_ids"])
        if len(m.outlets(f["source_ids"], read_only=True)) < 2:
            out.append(f"facts[{i}]: needs two sources with read true from different outlets; otherwise remove the fact")
    own = {s["id"] for s in m.statements() if s["speaks"]}
    if sum(d["kind"] == "assessment" for d in b["disputes"]) > 1:
        out.append("disputes: at most one of kind assessment")
    for i, d in enumerate(b["disputes"]):
        units = {(a["unit"] or "").lower() for a in d["answers"] if a["value"] is not None}
        if d["kind"] == "figure" and (len(units) != 1 or sum(a["value"] is not None for a in d["answers"]) < 2):
            out.append(f"disputes[{i}]: kind figure needs a value in the same unit for at least two answers")
        for j, a in enumerate(d["answers"]):
            w = f"disputes[{i}].answers[{j}]"
            if "statement_ids" in a:
                lost = [x for x in a["statement_ids"] if x not in own]
                if lost:
                    out.append(f"{w}: {lost} are not statements in which someone speaks; cite the ids of statements in which held_by gives this answer")
            if is_paper(a["held_by"], m):
                out.append(f"{w}: {a['held_by']} is an outlet, not a party; name the party whose statement it reports, or remove the answer")
            if re.search(r"[\"“”«»]", a["answer"] + a["label"]):
                out.append(f"{w}: no quotation marks in answer or label")
            if (a["value"] is None) != (a["unit"] is None):
                out.append(f"{w}: value and unit are either both given or both null")
            if a["value"] is not None and (a["value"] < 0 or not any(x in known and in_material(a["value"], m.haystack(x)) for x in sources_of(a, m))):
                out.append(f"{w}: the value {a['value']} appears in none of the cited sources")
    for i, s in enumerate(b["summary"]):
        ids(f"summary[{i}]", s["source_ids"])
        for q in QUOTED.findall(s["text"]):
            if len(q.split()) > 8 or not any(m.contains(x, q) for x in s["source_ids"] if x in known):
                out.append(f"summary[{i}]: the quoted words {q!r} are not a verbatim quote of at most eight words from a cited source")
    if not m.outlets(b["summary"][0]["source_ids"], read_only=True):
        out.append("summary[0]: the first sentence needs a source with read true")
    for where, kind, t in _sized(b):
        if len(t) > SIZE[kind]:
            out.append(f"{where}: {len(t)} characters, at most {SIZE[kind]} allowed")
    n = sum(len(s["text"].split()) for s in b["summary"])
    if not WORDS[0] <= n <= WORDS[1]:
        out.append(f"summary: {n} words together; the short text needs 55 to 85")
    out += unsaid(b)
    if b["headline"].rstrip().endswith(("?", ".")):
        out.append("headline: no question and no full stop")
    if TAIL.search(b["headline"]):
        out.append("headline: an attribution at the end needs its verb (\"…, ministry says\"), or goes to the front")
    named = [p["position_id"] for p in b["position_names"]]
    if set(named) != pos or len(named) != len(set(named)):
        out.append(f"position_names: name exactly these ids, each once: {sorted(pos)}")
    want = {i for i, _ in m.missing}
    idx = [x["index"] for x in b["missing_names"]]
    if set(idx) != want or len(idx) != len(set(idx)):
        out.append(f"missing_names: name exactly these indexes, each once: {sorted(want)}")
    return out


def stems(t):
    return {w[:6] for w in re.findall(r"\w+", t.lower()) if len(w) > 3}


def unsaid(b):
    """Zeilen aus `must_know`, die weder im Text noch in den Fakten ankommen. Die vier am breitesten belegten sind Pflicht."""
    lines = b.get("must_know") or []
    place = {"h": b["headline"], **{f"s{i}": s["text"] for i, s in enumerate(b["summary"], 1)}, **{f"f{i}": f["statement"] for i, f in enumerate(b["facts"], 1)}}
    out = []
    for i in sorted(range(len(lines)), key=lambda i: -len(set(lines[i]["source_ids"])))[:4]:
        x = lines[i]
        if x["where"] is None:
            out.append(f"must_know[{i}]: it is among the four lines with the most sources, so it must appear in the short text or the facts: {x['line']}")
    for i, x in enumerate(lines):
        want = stems(x["line"])
        if x["where"] is not None and len(stems(place.get(x["where"], "")) & want) < max(2, 0.5 * len(want)):
            out.append(f"must_know[{i}]: {x['where']} does not say this, or only part of it: {x['line']}")
    return out


def _sized(b):
    yield "headline", "headline", b["headline"]
    for i, f in enumerate(b["facts"]):
        yield f"facts[{i}].statement", "statement", f["statement"]
    for i, d in enumerate(b["disputes"]):
        yield f"disputes[{i}].question", "question", d["question"]
        for j, a in enumerate(d["answers"]):
            for k in ("answer", "label", "held_by"):
                yield f"disputes[{i}].answers[{j}].{k}", k, a[k]
    for p in b["position_names"]:
        yield f"position_names {p['position_id']}", "position", p["short_name"]
    for x in b["missing_names"]:
        yield f"missing_names {x['index']}", "missing", x["short_name"]


def caption(t):
    """Kurze Beschriftung aus einer Antwort: der erste Satzteil. Nur wenn der zu lang ist, bricht sie mit Auslassungszeichen ab."""
    if len(t) <= LABEL:
        return t
    first = re.split(r"[:;,]", t)[0].strip()
    return first if len(first) <= LABEL else _shorten(t, LABEL)


def sources_of(a, m):
    """Quellen einer Antwort. Sie folgen aus den Aussagen, auf die sie sich stützt."""
    return list(dict.fromkeys(s["source_id"] for s in m.said(a["statement_ids"]))) if "statement_ids" in a else a["source_ids"]


def repair(b, m):
    """Was nach der Nachfrage noch verletzt ist, fällt weg. Gibt None zurück, wenn der Kurztext selbst nicht trägt."""
    b, known, log = json.loads(json.dumps(b)), set(m.outlet), []

    def clean(x):
        x["source_ids"] = [s for s in dict.fromkeys(x["source_ids"]) if s in known]
        return x["source_ids"]

    facts = []
    for f in b["facts"]:
        if clean(f) and len(m.outlets(f["source_ids"], read_only=True)) >= 2:
            facts.append(f)
        else:
            log.append(f"Fakt gestrichen: {f['statement']}")
    disputes = []
    for d in b["disputes"]:
        for a in d["answers"]:
            a["answer"], a["label"] = (re.sub(r"[\"“”«»]", "", a[k]).strip() for k in ("answer", "label"))
            a["label"] = caption(a["label"])
            a["source_ids"] = sources_of(a, m)
            clean(a)
            if a["value"] is not None and (a["value"] < 0 or not a["unit"] or not any(in_material(a["value"], m.haystack(x)) for x in a["source_ids"])):
                log.append(f"Zahl entfernt: {a['value']} {a['unit']} ({a['held_by']})")
                a["value"] = None
            if a["value"] is None:
                a["unit"] = None
        d["answers"] = [a for a in d["answers"] if a["source_ids"] and a["answer"] and a["label"] and not is_paper(a["held_by"], m)]
        if d["kind"] == "figure" and sum(a["value"] is not None for a in d["answers"]) < 2:
            d["kind"] = "account"  # Nur eine Seite nennt eine Zahl. Der Widerspruch bleibt.
        if len(d["answers"]) < 2 or (d["kind"] == "assessment" and any(x["kind"] == "assessment" for x in disputes)):
            log.append(f"Streitpunkt gestrichen: {d['question']}")
        else:
            disputes.append(d)
    b["facts"], b["disputes"] = facts, disputes
    b["summary"] = [s for s in b["summary"] if clean(s)]
    while len(b["summary"]) > 2 and sum(len(s["text"].split()) for s in b["summary"]) > WORDS_MAX:
        log.append(f"Letzter Satz gestrichen, Text zu lang: {b['summary'].pop()['text']}")
    pos, want = {c.get("id") for c in m.positions}, {i for i, _ in m.missing}
    b["position_names"] = list({p["position_id"]: p for p in b["position_names"] if p["position_id"] in pos}.values())
    b["missing_names"] = list({x["index"]: x for x in b["missing_names"] if x["index"] in want}.values())
    for p in b["position_names"]:
        if len(p["short_name"]) > SIZE["position"]:
            p["short_name"] = _shorten(p["short_name"], SIZE["position"])
    b["headline"] = b["headline"].strip().rstrip(".")
    return (b if holds(b) else None), log


def holds(b):
    """Trägt der Kurztext? Zwei Sätze, 40 bis 100 Wörter, eine Überschrift, die auf die Seite passt."""
    return 0 < len(b["headline"]) <= 90 and len(b["summary"]) >= 2 and 40 <= sum(len(s["text"].split()) for s in b["summary"]) <= WORDS_MAX


def _lexicon():
    try:
        d = json.loads(LEXICON.read_text("utf-8"))
    except (OSError, ValueError):
        return []
    flat, stack = [], [d]
    while stack:
        x = stack.pop()
        if isinstance(x, dict):
            t = x.get("term") or x.get("word")
            stack.extend(x.values() if not t else [])
            flat += [t] if t else []
        elif isinstance(x, list):
            flat += [y for y in x if isinstance(y, str)]
            stack.extend(y for y in x if not isinstance(y, str))
    return flat


def hints(units, m):
    """Stellen, die der Prüfschritt besonders ansehen soll. Kein Urteil."""
    out, words = [], [w.lower() for w in _lexicon()]
    for u in units:
        t = u["text"]
        if u["source_ids"]:
            hay = "\n".join(m.haystack(x) for x in u["source_ids"])
            for v in dict.fromkeys(numbers(t)):
                if not in_material(v, hay):
                    out.append({"unit_id": u["unit_id"], "note": f"the figure {v:g} was not found in the cited sources"})
            if not m.outlets(u["source_ids"], read_only=True):
                out.append({"unit_id": u["unit_id"], "note": "none of the cited sources was read in full; the text must say who says it"})
        for what, pat in WHAT.items():
            for v in dict.fromkeys(numbers(undated(t))) if pat.search(t) else ():
                if more := higher(v, what, m):
                    out.append({"unit_id": u["unit_id"], "note": f"counts[] has higher figures than {v:g} ({what}): " + ", ".join(f"{k:g} in {'/'.join(x[:3])}" for k, x in more.items())
                                + ". If they are later counts of the same thing, the unit is out of date."})
        if WHAT["violations"].search(t) and len(set(numbers(undated(t)))) > 1 and len(PERIOD.findall(t)) < 2:
            out.append({"unit_id": u["unit_id"], "note": "several figures next to each other: do they cover the same period? If not, the text names each period or gives the figures for the same one"})
        low = norm(QUOTED.sub("", t))
        out += [{"unit_id": u["unit_id"], "term": w} for w in words if re.search(rf"\b{re.escape(w)}\b", low)]
    return out


async def write(call, m, findings=None):
    """Eine Kurzfassung. `findings`: Befunde des Prüfschritts, wenn der erste Text nicht getragen hat."""
    ctx = m.brief_input()
    add = FOLLOWUP.read_text("utf-8") if m.previous_headline else ""
    if findings:
        ctx["findings"] = findings
        add += ("\n\n# EARLIER ATTEMPT\n\nAn earlier brief of this dossier failed the check. `findings` lists what the checker found "
                "unsupported and why. Write a new brief that avoids these errors.")
    b, left = await call.ask("brief", ctx, lambda x: problems(x, m), add, m.id)
    b, log = repair(b, m)
    return b, left, log
