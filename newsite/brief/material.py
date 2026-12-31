"""Liest ein fertiges Dossier und, wenn vorhanden, seinen Zwischenstand. Schreibt nichts.

Volltexte, Suchtreffer und das Merkmal "gelesen" stehen nur im Zwischenstand (`_state/<Lauf>/topic_buses*.json`).
"""
import json
import re
import unicodedata

from .. import model
from ..model import _list, _speaking, refuted

FULLTEXT_LIMIT = 20_000
# Wörter in Namen und Rollen, die niemanden unterscheiden
COMMON = {w[:5] for w in "government minister ministry president foreign state states spokesperson spokesman official officials office department defence defense prime leader chief former member party national international united".split()}


def norm(s):
    """Für den Vergleich von Textstellen: Unicode, Leerraum, Anführungszeichen, Striche, Groß und Klein."""
    s = unicodedata.normalize("NFKC", s or "")
    s = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff\u00ad]", "", s)
    s = re.sub(r"[\"'“”„‟‘’‚‛«»‹›「」『』`´]", "'", s)
    s = re.sub(r"[‐‑‒–—―−]", "-", s)
    return re.sub(r"\s+", " ", s).strip().casefold()


def size(t):
    """Länge in Buchstaben lateinischer Schrift: Ein chinesisches, japanisches oder koreanisches Zeichen sagt etwa so viel wie drei."""
    return len(t) + 2 * len(re.findall(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", t))


def _buses(run):
    """Themen-Zwischenstände eines Laufs, jüngste Datei zuerst. Eine Datei enthält ein Thema oder alle."""
    for f in sorted(run.glob("topic_buses*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = json.loads(f.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        yield from (b for b in (data if isinstance(data, list) else [data]) if isinstance(b, dict))


def fulltexts(day, tp):
    """{url: Text} der gelesenen Artikel aus dem Lauf, der zu diesem Dossier passt, oder None ohne Zwischenstand."""
    urls = {s.get("url") for s in _list(tp.get("sources"))} - {None, ""}
    best, hit = None, 0
    for run in sorted(p for p in day.glob("_state/*") if p.is_dir()):
        for b in _buses(run):
            if (b.get("editor_selected_topic") or {}).get("id") != tp["id"]:
                continue
            got = {r.get("url"): r.get("extracted_text") for r in _list(b.get("hydration_fetch_results"))
                   if isinstance(r, dict) and r.get("status") == "success" and r.get("extracted_text")}
            if n := len(urls & set(got)):
                if n > hit:
                    best, hit = got, n
                break  # Alle späteren Stände desselben Laufs tragen dieselben Texte.
    return best


ENTRY = re.compile(r"^\d+\. .*\n {3}(https?://\S+)[^\n]*\n {3}(?!https?://)([\s\S]*?)(?=\n+\d+\. [^\n]*\n {3}https?://|\nResults for:|\Z)", re.M)
SNIPPET_LIMIT = 6_000


def snippets(day, tp):
    """{url: Text} aus den Treffern der Websuche: der Artikelanfang von Quellen, die der Lauf nicht ganz gelesen hat."""
    urls, out = {s.get("url") for s in _list(tp.get("sources"))} - {None, ""}, {}
    for run in sorted(p for p in day.glob("_state/*") if p.is_dir()):
        for b in _buses(run):
            if (b.get("editor_selected_topic") or {}).get("id") != tp["id"]:
                continue
            got = [r["results"] for r in _list(b.get("researcher_search_results")) if isinstance(r, dict) and isinstance(r.get("results"), str)]
            for url, t in (x for r in got for x in ENTRY.findall(r)):
                if url in urls and len(t.strip()) > len(out.get(url, "")):
                    out[url] = t.strip()[:SNIPPET_LIMIT]
            if got:
                break  # Spätere Stände desselben Laufs tragen dieselben Treffer.
    return out


def trim(b):
    """Frühere Kurzfassungen ohne die abgeschalteten Listen."""
    return b if model.LISTS else {**b, "position_names": [], "missing_names": []}


class Material:
    """Alles, was Kurzfassung und Prüfschritt über ein Dossier wissen dürfen."""

    def __init__(self, tp, texts=None, previous_headline=None, found=None):
        self.tp, self.id = tp, tp["id"]
        self.texts_known = texts is not None
        texts = texts or {}
        self.sources = _list(tp.get("sources"))
        self.outlet = {s["id"]: s.get("outlet") or "?" for s in self.sources}
        self.text = {s["id"]: texts.get(s.get("url")) for s in self.sources}
        # Ohne Zwischenstand gilt eine Quelle als gelesen, wenn wörtliche Aussagen mit Belegstufe an ihr hängen.
        self.read = {s["id"]: bool(self.text[s["id"]]) if self.texts_known else
                     any(a.get("evidence_type") for a in _list(s.get("actors_quoted"))) for s in self.sources}
        persp = tp.get("perspectives") or {}
        # Erst nach "gelesen": Ein Suchtreffer ist oft nur der Anfang eines Artikels, aber mehr als die Zusammenfassung.
        for s in self.sources:
            if not self.text[s["id"]] and size(t := (found or {}).get(s.get("url")) or "") > size(s.get("summary") or ""):
                self.text[s["id"]] = t
        self.positions = _list(persp.get("position_clusters"))
        actors, speaking = _list(tp.get("actors")), _speaking(tp)
        self.names = {a["id"]: a["name"] for a in actors}
        self.actors = {a["id"]: a for a in actors}
        self.speakers = [{"id": a["id"], "name": a["name"], "role": a.get("role") or "", "group": a.get("type") or ""} for a in actors if a["id"] in speaking]
        self._refuted = lambda x: refuted(x, actors, speaking)
        self.missing, self._who = [], None
        self.adopt(persp if model.LISTS else {})
        self.previous_headline = previous_headline
        self._hay, self._stm, self._counts = {}, None, None
        # Medien, die nicht selbst als Sprecher auftreten. Human Rights Watch etwa ist beides.
        own = {s["actor"].casefold() for s in self.statements() if s["speaks"]} | {s["name"].casefold() for s in self.speakers}
        self.papers = {o.casefold() for o in self.outlet.values()} - own

    def adopt(self, persp):
        """Diese Positionen und fehlenden Stimmen gelten. Was die Akteursliste widerlegt, zählt nicht als fehlend."""
        self.positions = _list(persp.get("position_clusters"))
        self.missing = [(i, x) for i, x in enumerate(_list(persp.get("missing_positions"))) if not self._refuted(x)]

    def speaker(self, s):
        """Kennung des Akteurs, von dem eine Aussage stammt, oder None. Dieselbe Person steht in den Artikeln unter vielen Namen.

        Eine gemeinsame Erklärung steht bei jedem Unterzeichner mit demselben Wortlaut. Dann entscheidet der Name, danach
        gemeinsame Wörter in Name und Rolle. Bleiben mehrere gleich gut, gilt keiner: lieber ohne Namen als unter einem falschen.
        """
        if self._who is None:
            self._who, self._names = {}, {n.casefold(): i for i, n in self.names.items()}
            for a in self.actors.values():
                for q in _list(a.get("quotes")):
                    if q.get("position"):
                        self._who.setdefault((q.get("source_id"), q["position"]), {})[a["id"]] = a
        same, name = self._who.get((s["source_id"], s["position"]), {}), self._names.get(s["actor"].casefold())
        if name and (name in same or not same):
            return name
        if len(same) < 2:
            return next(iter(same), None)
        stem = lambda *t: {w[:5] for w in re.findall(r"\w+", " ".join(x or "" for x in t).casefold()) if len(w) > 3} - COMMON
        for want, have in ((stem(s["actor"]), lambda a: stem(a["name"])), (stem(s["actor"], s["role"]), lambda a: stem(a["name"], a.get("role")))):
            score = {k: len(want & have(a)) for k, a in same.items()}
            best = [k for k, n in score.items() if n and n == max(score.values())]
            if len(best) == 1:
                return best[0]
        return name

    def statements(self, sid=None):
        """Alle Aussagen mit fester Kennung (q1, q2, …), oder die einer Quelle."""
        if self._stm is None:
            self._stm = self._all_statements()
        return [s for s in self._stm if sid in (None, s["source_id"])]

    def own(self, actor_id, own_words=False):
        """[(Quelle, Aussage)] eines Akteurs, unter allen Namen, die das Dossier ihm zuordnet. `own_words`: ohne das, was nur andere berichten."""
        a = self.actors[actor_id]
        got = [(q.get("source_id"), q["position"]) for q in _list(a.get("quotes"))
               if q.get("position") and q.get("evidence_type") != "mentioned" and not (own_words and q.get("evidence_type") == "reported" and not q.get("verbatim"))]
        # Ältere Pakete führen die Aussagen nur an der Quelle, unter dem Hauptnamen.
        return list(dict.fromkeys(got or [(x["source_id"], x["position"]) for x in self.statements()
                                          if x["speaks"] and x["position"] and x["actor"].casefold() == a["name"].casefold() and (x["own_words"] or not own_words)]))

    def said(self, ids):
        """Die eigenen Aussagen unter diesen Kennungen. Wer nur erwähnt wird, sagt nichts."""
        return [s for s in self.statements() if s["id"] in ids and s["speaks"]]

    def _all_statements(self):
        out = []
        for s in self.sources:
            for a in _list(s.get("actors_quoted")):
                out.append({"id": f"q{len(out) + 1}", "source_id": s["id"], "actor": a.get("name") or "", "role": a.get("role") or "", "type": a.get("type") or "",
                            "speaks": a.get("evidence_type") != "mentioned", "own_words": a.get("evidence_type") != "reported" or bool(a.get("verbatim_quote")), "position": a.get("position") or "", "quote": a.get("verbatim_quote")})
        return out

    def counts(self):
        if self._counts is None:
            from .counts import counts
            self._counts = counts(self)
        return self._counts

    def haystack(self, sid):
        """Alles, was wir aus einer Quelle haben, als ein Suchtext."""
        if sid not in self._hay:
            s = next((x for x in self.sources if x["id"] == sid), {})
            parts = [self.text.get(sid), s.get("title"), s.get("summary")]
            for a in self.statements(sid):
                parts += [a["position"], a["quote"], a["actor"], a["role"]]
            self._hay[sid] = "\n".join(p for p in parts if p)
        return self._hay[sid]

    def contains(self, sid, passage):
        p = norm(passage).strip(" .,;:…'")
        return len(p) >= 6 and p in norm(self.haystack(sid))

    def outlets(self, sids, read_only=False):
        return {self.outlet[x] for x in sids if x in self.outlet and (self.read[x] or not read_only)}

    def brief_input(self):
        m = self.tp.get("metadata") or {}
        ctx = {
            "title": m.get("title") or "", "selection_reason": m.get("selection_reason") or "",
            "sources": [{"id": s["id"], "outlet": self.outlet[s["id"]], "country": s.get("country"), "language": s.get("language"),
                         "date": s.get("estimated_date"), "read": self.read[s["id"]], "title": s.get("title"), "summary": s.get("summary")} for s in self.sources],
            "statements": [{k: v for k, v in s.items() if k not in ("type", "own_words") and v not in (None, "")} for s in self.statements()],
            "counts": self.counts(),
            "positions": [{"id": c.get("id"), "label": c.get("position_label"), "summary": c.get("position_summary"),
                           "actors": [self.names[a] for t in ("stated", "reported") for a in _list(c.get(t)) if a in self.names],
                           "source_ids": _list(c.get("source_ids"))} for c in sorted(self.positions, key=lambda c: -len(set(_list(c.get("source_ids")))))],
            "missing": [{"index": i, "description": x.get("description")} for i, x in self.missing],
        }
        if self.previous_headline:
            ctx["follow_up"] = {"previous_headline": self.previous_headline}
        return ctx

    def evidence(self, sids):
        out = []
        for s in self.sources:
            if s["id"] in sids:
                t = self.text.get(s["id"])
                out.append({"source_id": s["id"], "outlet": self.outlet[s["id"]], "language": s.get("language"), "date": s.get("estimated_date"), "title": s.get("title"),
                            "text": t[:FULLTEXT_LIMIT] if t else None, "summary": s.get("summary"),
                            "statements": [{k: a[k] for k in ("actor", "role", "position", "quote")} for a in self.statements(s["id"])]})
        return out


def load(day, tp_id):
    tp = json.loads((day / f"{tp_id}.json").read_text("utf-8"))
    prev, fu = None, (tp.get("metadata") or {}).get("follow_up") or {}
    pid = fu.get("previous_tp_id") or ""
    if fu.get("previous_headline"):
        prev = fu["previous_headline"]
    elif re.fullmatch(r"tp-\d{4}-\d\d-\d\d-\d{3}", pid):
        f = day.parent / pid[3:13] / f"{pid}.json"
        if f.exists():
            prev = (json.loads(f.read_text("utf-8")).get("article") or {}).get("headline")
    return Material(tp, fulltexts(day, tp), prev, snippets(day, tp))
