"""Schlussredaktion: liest alle Artikel eines Dossiers noch einmal und berichtigt, was auf der Seite steht.

    python -m newsite.brief.final --packages output --briefs data/brief --date 2026-12-27 --out state/final/out/2026-12-27 --state state/final

Der Prüfschritt fragt: Trägt die genannte Quelle den Satz? Hier geht es umgekehrt.
1. `ask` macht aus der Seite neutrale Fragen.
2. `read` beantwortet sie aus allen Artikeln, ohne die Seite zu kennen.
3. `compare` geht die Seite Stück für Stück durch und hält jede Behauptung gegen die Antworten. Sprecher, Tag, Zeitraum und
   Gewissheit stehen für Seite und Artikel getrennt da, und Python lässt kein "stimmt" durch, wenn sie auseinandergehen.
   Überschrift, Text und Streitpunkte vergleicht das große Modell, die Positionen das kleine.
4. `verify` und danach `second`, zwei verschiedene Modelle, prüfen jede Änderung. Sie sehen, was die Artikel zu den gestrichenen
   Worten und zum ganzen Satz sagen. Nur was beide gelten lassen, kommt auf die Seite.
Den Vergleich macht das kleine Modell danach noch einmal für sich. Was nur einer der beiden Durchgänge findet, geht trotzdem an die Prüfer.
Danach gehen geänderte Sätze noch durch den gewöhnlichen Prüfschritt. Fehlende Stimmen prüft nur `check.check_names`.
"""
import argparse
import asyncio
import copy
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

from . import check, llm, material
from .counts import SPLIT
from .llm import dump
from .numbers import in_material, numbers
from .write import SIZE, caption, holds, is_paper

TOTAL = 400_000  # Zeichen aller Artikel in einem Aufruf
LIMIT = {"headline": SIZE["headline"] + 4, "label": SIZE["label"], "summary_sentence": 280, "fact": SIZE["statement"], "stated_by": SIZE["held_by"], "question": SIZE["question"],
         "answer": SIZE["answer"], "held_by": SIZE["held_by"], "position_name": SIZE["position"]}
AGAIN = """# SECOND ROUND

You have gone through the page once. `check` now lists only the pieces with something left open, `earlier` holds your entries for them, and `problems` says what is wrong with each. \
Give complete new entries for these pieces and for no others. Change what the problems name and nothing else."""
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
NARROW = re.compile(r"\b(only|outside|except|excluding|other than|rather than|instead of|part of|not (?:all|the|in|by|about))\b", re.I)
# "Not deliberate", solange noch ermittelt wird: Die Belege lassen offen, was die Seite als entschieden darstellt.
OPEN = re.compile(r"\b(investigat\w+|still (?:being|under|open|unclear)|not (?:yet|ruled out)|has not ruled|no (?:evidence|indication|reason) (?:so far|yet|at present)|currently|at present|for now|so far|unclear|under review|undecided|pending)\b", re.I)
CLOCK = re.compile(r"\b(before|after|since|until|during|yesterday|today|tomorrow|earlier|later|" + "|".join(d + "s?" for d in DAYS) + r")\b", re.I)
NAME = re.compile(r"(?<!^)\b[A-Z][\w'’-]{2,}")
ASKED = 12  # Fragen je Aufruf
SEARCH = 25  # Behauptungen je Vergleich, nach denen noch einmal gesucht wird
CHUNK = 10  # Stücke aus Positionen je Vergleich, damit keines untergeht
FINE = ("match", "not_covered")
OFFICE = re.compile(r"\b(chief|head|leader|president|minister|commander|secretary|director|chairman|governor|ambassador|envoy|king|prince)\b", re.I)
LESSER = "former|ex|acting|interim|deputy|vice|assistant|outgoing|incoming|designated|late"


def pieces(b, m):
    """Alles, was die Seite über das Dossier behauptet: [{key, kind, text, …}]"""
    out = [{"key": "h", "kind": "headline", "text": b["headline"]}]
    out += [{"key": f"s{i}", "kind": "summary_sentence", "text": s["text"]} for i, s in enumerate(b["summary"], 1)]
    for i, f in enumerate(b["facts"], 1):
        out.append({"key": f"f{i}", "kind": "fact", "text": f["statement"]})
        if f["stated_by"]:
            out.append({"key": f"f{i}.by", "kind": "stated_by", "text": f["stated_by"]})
    for i, d in enumerate(b["disputes"], 1):
        out.append({"key": f"d{i}", "kind": "question", "text": d["question"]})
        for j, a in enumerate(d["answers"], 1):
            out += [{"key": f"d{i}a{j}", "kind": "answer", "text": a["answer"]}, {"key": f"d{i}a{j}.by", "kind": "held_by", "text": a["held_by"]}]
            if not a["answer"].startswith(a["label"]):  # Auf der Seite steht das Etikett groß da, nicht die Antwort.
                out.append({"key": f"d{i}a{j}.label", "kind": "label", "text": a["label"]})
    for i, p in enumerate(b["position_names"], 1):
        if not p.get("hidden"):
            out.append({"key": f"p{i}", "kind": "position_name", "text": p["short_name"]})
    return out


def articles(b, m):
    """Alle gelesenen Artikel, die zitierten zuerst. Von den übrigen Quellen die Zusammenfassung und die festgehaltenen Aussagen."""
    cited = {x for box in (b["summary"], b["facts"], *(d["answers"] for d in b["disputes"])) for y in box for x in y["source_ids"]}
    ev = sorted(m.evidence(set(m.outlet)), key=lambda e: (not e["text"], e["source_id"] not in cited))
    size = sum(len(e["text"] or "") for e in ev)
    cut = max(2_000, int(20_000 * TOTAL / size)) if size > TOTAL else None
    return [{**{k: e[k] for k in ("source_id", "outlet", "language", "date", "title")}, "text": (e["text"][:cut] if cut else e["text"]) if e["text"] else e["summary"],
             "read": m.read[e["source_id"]], "statements": [] if m.read[e["source_id"]] and e["text"] else e["statements"]} for e in ev]


def proven(passages, m):
    return [p for p in passages if p["source_id"] in m.outlet and m.contains(p["source_id"], p["passage"])]


def read_rules(want, m):
    def rules(x):
        got = [a["id"] for a in x["answers"]]
        out = [f"{i}: no answer" for i in want if i not in got] + [f"{i}: unknown id" for i in got if i not in want]
        for a in x["answers"]:
            if a["found"] != "nothing" and not proven(a["passages"], m):
                out.append(f"{a['id']}: needs at least one passage copied character by character from the article it names")
        return out
    return rules


def fault(e, by, m):
    """Warum eine Änderung nicht gelten kann, oder None."""
    p = by.get(e["key"])
    if p is None:
        return "unknown key"
    ok, new = proven(e["passages"], m), (e["after"] or "").strip()
    if not ok and e.get("unfounded"):
        if new and len(marks(new) - marks(p["text"])) > 1:
            return "without a passage an edit may only leave out or weaken what no article bears out, not say something new"
    elif not ok:
        return "needs a passage copied character by character from `answers`"
    if not new and p["kind"] == "position_name" and e.get("unfounded"):
        return None  # Eine Position, die kein Artikel hergibt, steht nicht auf der Seite.
    if not new:
        return "this piece can be corrected, not removed" if p["kind"] in ("headline", "stated_by", "held_by", "label", "position_name") else None
    if new == p["text"]:
        return "after is the same as the text"
    if len(new) > LIMIT[p["kind"]]:
        return f"{len(new)} characters, at most {LIMIT[p['kind']]} allowed"
    if p["kind"] == "position_name" and (x := [w for w in CLOCK.findall(new) if w.lower() not in p["text"].lower()]):
        return f"the name of a position gives no point in time ({', '.join(x)}): name the view itself"
    if p["kind"] in ("stated_by", "held_by") and is_paper(new, m):
        return "an outlet is not a party"
    if p["kind"] == "question" and not new.endswith("?"):
        return "a question ends with a question mark"
    hay = "\n".join([p["text"], *(m.haystack(x["source_id"]) for x in ok)])
    if lost := [f"{v:g}" for v in dict.fromkeys(numbers(new)) if not in_material(v, hay)]:
        return f"figures {lost} are not in the sources of the passages"
    return None


def marks(t):
    """Wortanfänge und Kennungen mit Ziffern: "crashing" und "crashed" sind gleich, "Il-20" zählt mit."""
    return {w[:5] for w in re.findall(r"[^\W\d_]{4,}", t.lower())} | {re.sub(r"\W", "", w) for w in re.findall(r"\w+(?:[-.,]\w+)*", t.lower()) if re.search(r"\d", w)}


def lines(m):
    """Alles, was die Quellen sagen, Satz für Satz: [(Quelle, Text, Wortmerkmale)]"""
    out = []
    for s in m.sources:
        said = [f"{x['actor']}{', ' + x['role'] if x['role'] else ''}: {x['position']}" for x in m.statements(s["id"])]
        for t in [*said, *SPLIT.split("\n".join(x for x in (s.get("title"), s.get("summary"), m.text.get(s["id"])) if x))]:
            out.append((s["id"], " ".join(t.split())[:400], marks(t)))
    return out


def offices(ps, rows):
    """Wo die Seite ein Amt nennt und die Quellen zur selben Sache ein kleineres: "chief" statt "chief of staff". -> {Kennung: [Hinweis]}"""
    out = {}
    for p in ps:
        have = marks(p["text"])
        for w in dict.fromkeys(x.lower() for x in OFFICE.findall(p["text"])):
            lesser = re.compile(rf"\b(?:{LESSER})[ -](?:\w+ )?{w}\b|\b{w} of (?:the )?(?:general )?staff\b", re.I)
            if lesser.search(p["text"]):
                continue
            near = have - marks(w)
            hits = sorted(((len(near & got), sid, x[0], t) for sid, t, got in rows if (x := lesser.search(t)) and len(near & got) > 1), key=lambda x: -x[0])
            for _, sid, term, t in hits[:2]:
                out.setdefault(p["key"], []).append(f'"{w}" on the page, "{term}" in {sid}: {t[:240]}')
    return out


def trace(before, after, rows, m):
    """-> (was die Quellen zu den gestrichenen Worten sagen, was sie zum ganzen Satz sagen).

    Der Gegenprüfer sieht so, ob Belegtes verloren geht und ob die Seite ein anderes Ereignis meint als der Beleg der Änderung.
    """
    old = marks(before)
    gone = old - marks(after or "")

    def best(score, n):
        top = {}
        for sid, t, w in rows:
            if (x := score(w)) and x > top.get(sid, (0,))[0]:
                top[sid] = (x, t)
        return [{"source_id": i, "outlet": m.outlet[i], "text": t} for i, (_, t) in sorted(top.items(), key=lambda x: -x[1][0])[:n]]

    lost = best(lambda w: 3 * len(w & gone) + len(w & old) if w & gone and (len(w & old) > 1 or len(old) == 1) else 0, 6) if gone else []
    seen = {x["text"] for x in lost}
    return lost, [x for x in best(lambda w: len(w & old) if len(w & old) >= min(3, len(old)) else 0, 8) if x["text"] not in seen]


def apply(b, edits, m):
    """-> (Kurzfassung, Kennungen der Sätze, die noch einmal geprüft werden). `edits` sind gültig."""
    b, sent, gone = copy.deepcopy(b), [], {"s": set(), "f": set(), "d": set(), "a": set()}
    for e in sorted(edits, key=lambda e: e["key"].endswith(".label")):  # Eine neue Antwort setzt ihr Etikett neu, das eigene geht vor.
        k, new = e["key"], (e["after"] or "").strip()
        src = list(dict.fromkeys(p["source_id"] for p in proven(e["passages"], m)))
        head, _, part = k.partition(".")
        i = int(re.match(r"\D(\d*)", head)[1] or 0) - 1
        if head == "h":
            b["headline"] = new.rstrip(".")
            sent.append("h")
        elif head[0] in "sf":
            box = b["summary" if head[0] == "s" else "facts"][i]
            if not new:
                gone[head[0]].add(i)
                continue
            box["stated_by" if part else "text" if head[0] == "s" else "statement"] = new
            box["source_ids"] = list(dict.fromkeys(src + box["source_ids"]))[:12]
            sent.append(head)
        elif head[0] == "d" and "a" not in head:
            if new:
                b["disputes"][i]["question"] = new
            else:
                gone["d"].add(i)
        elif head[0] == "d":
            j = int(head.split("a")[1]) - 1
            a = b["disputes"][i]["answers"][j]
            if not new:
                gone["a"].add((i, j))
            elif part:
                a["label" if part == "label" else "held_by"] = new
            else:
                a["answer"], a["label"] = new, caption(new)
                if a["value"] is not None and not any(abs(v - a["value"]) < 1e-9 for v in numbers(new)):
                    a["value"] = a["unit"] = None
            a["source_ids"] = list(dict.fromkeys(src + a["source_ids"]))[:12]
        elif new:
            b["position_names"][i]["short_name"] = new.rstrip(".")
        else:
            b["position_names"][i]["hidden"] = True
    # Gestrichen wird erst am Ende, damit die Kennungen aller Änderungen bis hierher gelten.
    for i, d in enumerate(b["disputes"]):
        d["answers"] = [a for j, a in enumerate(d["answers"]) if (i, j) not in gone["a"]]
        if d["kind"] == "figure" and sum(a["value"] is not None for a in d["answers"]) < 2:
            d["kind"] = "account"
    b["disputes"] = [d for i, d in enumerate(b["disputes"]) if i not in gone["d"] and len(d["answers"]) >= 2]
    renamed = {}
    for letter, field in (("s", "summary"), ("f", "facts")):
        keep = [i for i in range(len(b[field])) if i not in gone[letter]]
        renamed |= {f"{letter}{i + 1}": f"{letter}{n}" for n, i in enumerate(keep, 1)}
        b[field] = [b[field][i] for i in keep]
    return b, list(dict.fromkeys(renamed.get(k, k) for k in sent if k == "h" or k in renamed))


async def read(call, b, m, ps):
    """Fragen stellen und aus den Artikeln beantworten lassen. -> [{id, keys, question, answer, when, differs, found, passages}]"""
    by = {p["key"] for p in ps}
    asked, _ = await call.ask("final_ask", {"pieces": ps}, lambda x: [f"unknown key {k}" for q in x["questions"] for k in q["keys"] if k not in by], tag=m.id)
    qs = [{"id": f"q{i}", **q} for i, q in enumerate(asked["questions"], 1)]
    said = {a["id"]: a for a in await reading(call, b, m, [{"id": q["id"], "question": q["question"]} for q in qs])}
    said = {k: a for k, a in said.items() if a["passages"] or a["found"] == "nothing"}  # Ohne Beleg gilt keine Antwort.
    return [{**q, **{k: v for k, v in said[q["id"]].items() if k != "id"}} for q in qs if q["id"] in said]


async def reading(call, b, m, qs):
    """Antworten auf [{id, question}] aus allen Artikeln, in der Reihenfolge der Fragen. Es bleiben nur Belege, die wörtlich dastehen."""
    if len(qs) > ASKED:  # Viele Fragen auf einmal: Das kleine Modell denkt dann bis an die Ausgabegrenze und antwortet gar nicht.
        half = (len(qs) + 1) // 2
        return [a for part in await asyncio.gather(reading(call, b, m, qs[:half]), reading(call, b, m, qs[half:])) for a in part]
    got, _ = await call.ask("final_read", {"questions": qs, "articles": articles(b, m), "counts": m.counts()},
                            read_rules([q["id"] for q in qs], m), tag=m.id)
    dates = {s["id"]: s.get("estimated_date") for s in m.sources}
    said = {a["id"]: {**a, "passages": [{**p, "outlet": m.outlet[p["source_id"]], "date": dates[p["source_id"]]} for p in proven(a["passages"], m)]} for a in got["answers"]}
    return [said.get(q["id"]) or {"id": q["id"], "passages": [], "answer": "No answer.", "when": None, "differs": None, "found": "partly"} for q in qs]


def groups(ps):
    """Je Vergleich eine Liste von Kennungen: Text und Streitpunkte zusammen, Positionen in kleinen Gruppen."""
    head, pos = [p["key"] for p in ps if p["key"][0] != "p"], [p["key"] for p in ps if p["key"][0] == "p"]
    return [head, *(pos[i:i + CHUNK] for i in range(0, len(pos), CHUNK))]


def when(t, day):
    """Tage, die ein Text nennt. Ein Wochentag meint den letzten vor dem Tag des Dossiers."""
    t, out = (t or "").lower(), set()
    for i, w in enumerate(DAYS):
        if w in t:
            out.add(day - dt.timedelta((day.weekday() - i) % 7))
    mon = "(" + "|".join(MONTHS) + r")[a-z]*\.?"
    # "26 to 27 December" und "December 25-26": jeder Tag der Spanne zählt.
    both = r"(\d{1,2})(?:st|nd|rd|th)?\s*(?:and|to|or|[-–—])\s*(\d{1,2})(?:st|nd|rd|th)?"
    span = lambda a, b, w: " ".join(f"{d} {w}," for d in range(int(a), int(b) + 1)) if int(a) < int(b) <= 31 else f"{a} {w}, {b} {w},"
    t = re.sub(both + " " + mon, lambda x: span(x[1], x[2], x[3]), t)
    t = re.sub(r"\b" + mon + " " + both + r"\b(?!:)", lambda x: span(x[2], x[3], x[1]), t)
    for d, w in [(x[1], x[2]) for x in re.finditer(r"\b(\d{1,2})(?:st|nd|rd|th)? (?:of )?" + mon, t)] + [(x[2], x[1]) for x in re.finditer(r"\b" + mon + r" (\d{1,2})\b(?!:)", t)]:
        try:
            out.add(min((dt.date(y, MONTHS.index(w) + 1, int(d)) for y in (day.year - 1, day.year, day.year + 1)), key=lambda x: abs(x - day)))
        except ValueError:
            pass
    return out


def gaps(c, day=None):
    """Worin Seite und Artikel auseinandergehen, auch wenn das Urteil "stimmt" heißt."""
    out, a, b = list(c["differs"]), c["page"], c["passages"]
    if b is None:
        return []
    if (a["status"] == "fact" and b["status"] != "fact") or (a["status"] == "denied" and b["status"] == "no_comment"):
        out.append("status")
    if b["span"] and not a["span"] and numbers(c["claim"]):
        out.append("span")
    if day and (x := when(a["day"], day)) and (y := when(b["day"], day)) and not x & y:
        out.append("day")
    return list(dict.fromkeys(out))


def undated(claims):
    """Zwei Sprecher in einem Satz, die an verschiedenen Tagen gesprochen haben, ohne dass die Seite es sagt."""
    said = [c for c in claims if c["passages"] and c["passages"]["speaker"] and c["passages"]["day"]]
    pairs = [(a, b) for i, a in enumerate(said) for b in said[i + 1:] if a["passages"]["speaker"] != b["passages"]["speaker"] and a["passages"]["day"] != b["passages"]["day"]]
    return next((f"{a['passages']['speaker']} ({a['passages']['day']}) and {b['passages']['speaker']} ({b['passages']['day']})" for a, b in pairs if not a["page"]["day"] and not b["page"]["day"]), None)


def apart(done, day):
    """Streitfragen, deren Antworten von verschiedenen Tagen stammen, ohne dass die Seite es sagt. -> {Kennung der Frage: Hinweis}"""
    out, seen = {}, {}
    for k, p in done.items():
        if x := re.fullmatch(r"(d\d+)a\d+", k):
            days = set().union(*(when(c["passages"]["day"], day) for c in p["claims"] if c["passages"]))
            told = any(when(c["page"]["day"], day) for c in p["claims"])
            if days and not told:
                seen.setdefault(x[1], []).append((k, days))
    for d, rows in seen.items():
        for i, (a, x) in enumerate(rows):
            if d in done and (b := next(((b, y) for b, y in rows[i + 1:] if not x & y), None)):
                out[d] = (f"{a} is from {min(x):%d %B}, {b[0]} from {min(b[1]):%d %B}, and the page gives no day. If one is an interim state and the other the final one, or the later answer settles the matter, "
                          "it is other_time or no_dispute and needs an edit, for example the day in the question; otherwise keep your verdict")
                break
    return out


async def compare(call, ps, answers, todo, m, role="final_compare", titles=None, look=None):
    """-> (Behauptungen mit Urteil, gültige Änderungen, offene Verstöße) für die Stücke in `todo`.

    Zu Behauptungen, die keine Antwort berührt, sucht `look` nach der ersten Runde noch einmal gezielt in allen Artikeln.
    Erst wenn auch das nichts bringt, darf eine Behauptung als unbelegt fallen.
    """
    by, day, empty = {p["key"]: p for p in ps}, dt.date.fromisoformat(m.id[3:13]), set()
    change = lambda p: {"key": p["key"], **p["edit"], "unfounded": p["key"] in empty and set(wrong(p)) == {"unsupported"}}
    wrong = lambda p: [c["verdict"] for c in p["claims"] if c["verdict"] not in FINE]

    def faults(p, first=True):
        out = [f"\"{c['claim'][:60]}\" differs in {', '.join(g)}, so it cannot be {c['verdict']}. Give the verdict that fits and an edit, or correct page and passages if you filled them in wrongly"
               for c in p["claims"] if c["verdict"] in FINE and (g := gaps(c, day))]
        if first and p["key"][0] in "hs" and not p["edit"] and (d := undated(p["claims"])):
            out.append(f"{d} spoke on different days. If the sentence reads as if one answered the other, or in the wrong order, it is other_time and needs an edit; otherwise keep your verdict")
        if "unsupported" in wrong(p) and p["key"] not in empty:
            return out + ["unsupported is only for a claim that a search through all articles did not find. Until then it is not_covered, without an edit"]
        if first and not p["edit"]:
            out += [f"\"{c['claim'][:60]}\" is a match, but passages_say has \"{x[0]}\", which the page does not. Does a reader now believe more than the passages say? Then it is not a match and needs an edit; otherwise keep your verdict"
                    for c in p["claims"] if c["verdict"] == "match" and (x := NARROW.search(c["passages_say"] or "")) and x[1].lower() not in by.get(p["key"], {}).get("text", "").lower()]
            out += [f"\"{c['claim'][:60]}\" is a match, but passages_say has \"{x[0]}\": the matter is open. Does the page present it as settled, for instance as \"not\" where the passages say \"no reason to assume so at present\"? Then it is less_certain and needs an edit; otherwise keep your verdict"
                    for c in p["claims"] if c["verdict"] == "match" and (x := OPEN.search(c["passages_say"] or "")) and not OPEN.search(by.get(p["key"], {}).get("text", ""))]
        if first and p["key"] == "h" and p["edit"] and (gone := [w for w in NAME.findall(by["h"]["text"]) if w[:4].lower() not in (p["edit"]["after"] or "").lower() and w not in p["edit"]["problem"]]):
            out.append(f"the new headline no longer has {', '.join(gone)}. Keep it unless it is the error, and shorten something else")
        if wrong(p) and not p["edit"]:
            out.append(f"a claim is {wrong(p)[0]}, so the piece needs an edit")
        if p["edit"] and not wrong(p):
            out.append("an edit without a claim that is wrong")
        if p["edit"] and (f := fault(change(p), by, m)):
            out.append(f)
        return out

    # Die zweite Runde bekommt nur die Stücke, an denen etwas fehlt. Alles noch einmal schreiben zu lassen kostete das Doppelte.
    done, open_, ctx = {}, {}, {"check": todo, "pieces": ps, "answers": answers, "offices": {k: v for k, v in (titles or {}).items() if k in todo}}
    for first in (True, False):
        x, _ = await call.ask(role, ctx, tag=f"{m.id} {todo[0]}", addendum="" if first else AGAIN)
        done |= {p["key"]: p for p in x["pieces"] if p["key"] in todo}
        open_ = {k: faults(done[k], first) if k in done else ["no entry"] for k in todo}
        if first:
            for k, t in apart(done, day).items():
                if k in open_ and not done[k]["edit"]:
                    open_[k].append(t)
            unsure = [(k, c["claim"]) for k in todo if k in done for c in done[k]["claims"] if c["verdict"] in ("not_covered", "unsupported")][:SEARCH]
            for (k, claim), a in zip(unsure, await look(unsure) if look and unsure else []):
                if a["found"] != "nothing" and not a["passages"]:
                    continue  # Ohne Beleg gilt keine Antwort.
                answers = [*answers, a]
                empty.add(k)  # Gesucht ist gesucht: Auch ähnliche Stellen müssen die Behauptung nicht tragen.
                open_[k] = [x for x in open_[k] if not x.startswith("unsupported")]
                if a["found"] == "nothing":
                    open_[k].append(f"\"{claim[:80]}\": all articles were searched for this once more and none bears it out. If the claim is a detail of substance (who, what, how much, why), it is unsupported: cut or weaken it in an edit with empty passages. Keep not_covered if another answer bears it out in other words, or if it only sums up what the rest of the piece says")
                else:
                    open_[k].append(f"\"{claim[:80]}\": answer {a['id']} has now been found on this. Compare the claim with it and give the verdict that fits. If its passages are only about something similar, no article bears the claim out: then a detail of substance is unsupported, to be cut or weakened in an edit with empty passages")
            ctx["answers"] = answers
        open_ = {k: v for k, v in open_.items() if v}
        if not open_:
            break
        ctx = {**ctx, "check": list(open_), "earlier": [done[k] for k in open_ if k in done], "problems": open_}
    good = [change(p) for p in done.values() if p["edit"] and wrong(p)]
    return list(done.values()), [e for e in good if not fault(e, by, m)], [f"{k}: {v}" for k, vs in open_.items() for v in vs]


async def verify(call, ps, answers, edits, m, role):
    """Ein Modell nimmt jede Änderung an, bessert sie nach oder lehnt sie ab. -> (geltende Änderungen, Protokoll)"""
    by, want, rows = {p["key"]: p for p in ps}, {e["key"]: e for e in edits}, lines(m)
    todo = []
    for e in edits:
        old = by[e["key"]]
        lost, rest = trace(old["text"], e["after"], rows, m)
        todo.append({"key": e["key"], "kind": old["kind"], "before": old["text"], "after": e["after"], "problem": e["problem"], "passages": e["passages"], "unfounded": e.get("unfounded", False), "dropped": lost, "elsewhere": rest})
    ctx = {"edits": todo, "pieces": ps, "answers": [{k: a[k] for k in ("id", "question", "answer", "when", "differs", "found")} for a in answers]}

    def rules(x):
        got = {v["key"]: v for v in x["verdicts"]}
        out = [f"{k}: no verdict" for k in want if k not in got]
        for k, v in got.items():
            if k in want and v["verdict"] == "fix" and (f := "needs the corrected text" if not v["after"] else fault({**want[k], "after": v["after"]}, by, m)):
                out.append(f"{k}: {f}")
        return out

    x, _ = await call.ask(role, ctx, rules, tag=m.id)
    got, keep, log = {v["key"]: v for v in x["verdicts"]}, [], []
    for k, e in want.items():
        v = got.get(k) or {"verdict": "reject", "reason": "no verdict", "after": None}
        new = {**e, "after": v["after"]} if v["verdict"] == "fix" else e
        ok = v["verdict"] == "accept" or v["verdict"] == "fix" and bool(v["after"]) and not fault(new, by, m)
        log.append({"key": k, "by": role, "verdict": v["verdict"], "reason": v["reason"], "after": new["after"], "ok": ok})
        if ok:
            keep.append(new)
    return keep, log


async def edit(call, b, m, answers=None, log=None):
    """-> (Kurzfassung, Protokoll). Trägt der berichtigte Kurztext nicht, bleibt der alte stehen, und das Protokoll sagt es.

    `answers` aus einem früheren Lauf sparen Fragen und Lesen. `log` füllt sich Schritt für Schritt: Bricht der Lauf ab, steht darin, was schon bezahlt ist.
    """
    log = {} if log is None else log
    ps = pieces(b, m)
    by = {p["key"]: p["text"] for p in ps}
    answers = answers or await read(call, b, m, ps)
    answers = [a for a in answers if any(k[0] != "m" for k in a["keys"])]
    log |= {"id": m.id, "answers": answers}
    titles, more, used = offices(ps, lines(m)), [], []

    async def look(claims):
        qs = [{"id": f"n{len(used) + i}", "keys": [k], "question": f'What do the articles say on this point, and who says it: "{c}"'} for i, (k, c) in enumerate(claims, 1)]
        used.extend(qs)
        got = [{**q, **a} for q, a in zip(qs, await reading(call, b, m, [{"id": q["id"], "question": q["question"]} for q in qs]))]
        more.extend(got)
        return got

    async def once_more(g):
        try:
            return await compare(call, ps, answers, g[::-1], m, "final_again", titles)
        except (llm.Failed, llm.Budget) as e:  # Der erste Durchgang gilt auch allein.
            log.setdefault("again_failed", []).append(f"{e}"[:300])
            return [], [], []
    parts = await asyncio.gather(*(compare(call, ps, answers, g, m, "final_positions" if g[0][0] == "p" else "final_compare", titles, look) for g in groups(ps)), *map(once_more, groups(ps)))
    n = len(parts) // 2
    proposed = [e for _, es, _ in parts[:n] for e in es]
    first = {e["key"] for e in proposed}
    proposed += [{**e, "again": True} for _, es, _ in parts[n:] for e in es if e["key"] not in first]
    log["claims_again"] = [p for x, _, _ in parts[n:] for p in x if p["edit"]]
    parts = parts[:n]
    answers = [*answers, *(a for a in more if a["passages"] or a["found"] == "nothing")]
    log |= {"offices": titles, "searched": more, "claims": [p for x, _, _ in parts for p in x], "refused": [r for *_, left in parts for r in left], "proposed": proposed}
    edits, votes = proposed, []
    for role in ("final_verify", "final_second"):
        if edits:
            edits, rows = await verify(call, ps, answers, edits, m, role)
            votes += rows
            log["votes"] = votes
    done = {e["key"]: e["after"] for e in edits}
    for k in ("proposed", "votes"):
        log.pop(k, None)  # Steht gleich je Änderung unter `edits`.
    log |= {"edits": [{**e, "before": by[e["key"]], "proposed": e["after"], "after": done.get(e["key"]), "applied": e["key"] in done, "votes": [v for v in votes if v["key"] == e["key"]]} for e in proposed],
           "recheck": [], "too_long": [], "kept_old": False}
    if not edits:
        return b, log
    text = [e for e in edits if e["key"][0] in "hsf"]
    base, _ = apply(b, [e for e in edits if e not in text], m)  # Positionen und Streitpunkte gelten unabhängig vom Kurztext.
    text, log["too_long"] = fitting(base, text, m)
    new, again = apply(base, text, m)
    if again:
        us = [u for u in check.units(new, m) if u["unit_id"] in again]
        why = [{"before": by[e["key"]], "after": e["after"], "problem": e["problem"]} for e in edits]
        new, log["recheck"] = check.apply(new, us, await check.run_check(call, us, m, why), m)
    log["kept_old"] = new is None or not holds(new)
    if log["kept_old"]:
        new, text = base, []
    left = {e["key"] for e in text}
    for e in log["edits"]:
        e["applied"] = e["applied"] and (e["key"][0] not in "hsf" or e["key"] in left)
    return new, log


def fitting(b, text, m):
    """Wird der Kurztext zu lang oder zu kurz, fallen zuerst die unwichtigen Änderungen weg, die am meisten ausmachen. -> (gültige, weggelassene)"""
    size = {p["key"]: len(p["text"]) for p in pieces(b, m)}
    out = []
    while text and not holds(apply(b, text, m)[0]):
        x = max(text, key=lambda e: (e["severity"] == "minor", abs(len(e["after"] or "") - size[e["key"]])))
        text = [e for e in text if e is not x]
        out.append(x["key"])
    return text, out


def brief_of(folder, tp_id):
    f = folder / tp_id[3:13] / f"{tp_id}.json"
    return material.trim(json.loads(f.read_text("utf-8"))) if f.exists() else None


async def day_run(call, packages, briefs, day, out, state, only=None, answers=None):
    ids = [f.stem for f in sorted((briefs / day).glob("tp-*.json")) if f.name.count(".") == 1 and (not only or f.stem in only)]
    report = {"date": day, "backend": call.where, "dossiers": {}}

    async def one(i):
        t0, log = time.monotonic(), {}
        try:
            old = answers and answers / day / f"{i}.final.json"
            known = json.loads(old.read_text("utf-8"))["answers"] if old and old.exists() else None
            b0, m = brief_of(briefs, i), material.load(packages / day, i)
            if "perspectives" in b0:
                m.adopt(b0["perspectives"])
            b, log = await edit(call, b0, m, known, log)
        except Exception as e:  # noqa: BLE001 - ein Dossier darf die anderen nicht aufhalten
            if log:
                dump(state / day / f"{i}.final.json", log)
            return {"error": f"{type(e).__name__}: {e}"[:600]}
        dump(out / f"{i}.json", b)
        dump(state / day / f"{i}.final.json", log)
        return {"proposed": len(log["edits"]), "applied": sum(e["applied"] for e in log["edits"]), "severe": sum(e["applied"] and e["severity"] == "severe" for e in log["edits"]), "kept_old": log["kept_old"], "seconds": round(time.monotonic() - t0)}

    report["dossiers"] = dict(zip(ids, await asyncio.gather(*map(one, ids))))
    report["usd"], report["by_role"] = round(call.spent, 4), call.by_role
    return report


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("--packages", "--briefs", "--out", "--state"):
        a.add_argument(k, type=Path, required=True)
    a.add_argument("--date", required=True)
    a.add_argument("--only", nargs="*")
    a.add_argument("--answers", type=Path, help="Ordner eines früheren Laufs: dessen Antworten benutzen statt neu zu lesen")
    a.add_argument("--budget", type=float, default=1.0, help="Kostengrenze dieses Laufs in Dollar")
    o = a.parse_args(argv)
    if o.out.resolve() == (o.briefs / o.date).resolve() or o.packages.resolve() in o.out.resolve().parents:
        a.error("--out darf weder die Eingabe überschreiben noch im Ordner der Produktion liegen")
    call = llm.Caller(limit_usd=o.budget, log_file=o.state / o.date / "calls.jsonl")
    r = asyncio.run(day_run(call, o.packages, o.briefs, o.date, o.out, o.state, o.only, o.answers))
    dump(o.state / o.date / "final-report.json", r)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 1 if any("error" in d for d in r["dossiers"].values()) else 0


if __name__ == "__main__":
    sys.exit(main())
