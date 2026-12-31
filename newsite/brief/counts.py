"""Alle Zählungen aus den Artikeln: Tote, Verletzte, Verstöße, Festnahmen, Angriffe.

Zahlen wachsen im Lauf des Tages, und die Pipeline hält je Aussage nur einen Stand fest. Diese Liste stellt die Stände
nebeneinander, damit Schreiber und Prüfer sehen, welcher überholt ist und für welchen Zeitraum eine Zahl gilt.
"""
import re

from .numbers import numbers

WHAT = {
    "dead": r"kill(?:ed|ing|s)|dead\b|deaths?\b|died|death toll|fatalit|Tote\b|Toten\b|getötet|Todesopfer|starben|morts?\b|tuées?\b|tués|muert[oe]s?|fallecid|mort[oe]s\b|mortes\b"
            r"|погиб|убит|загину|вбит|öldü|ölü\b|قتل|قتيل|شهيد|شهداء|کشته|死|uci[șs]|mor[țt]i\b|मारे|मौत|নিহত|사망|숨지",
    "injured": r"injur|wounded|verletzt|Verletzte|bless[ée]|herid[oa]s?|ferid[oa]s?|ferit[oi]|ранен|пострада|поранен|yaral|جريح|جرح|أصيب|إصاب|زخمی|مجروح|伤|răni[țt]|घायल|আহত|부상",
    "violations": r"violat(?:ions?|ed|es)\b|breach(?:es|ed)|\b(?:broke|broken|breaks)\b|încălc|violazion|violaciones|उल्लंघन|লঙ্ঘন|위반|Verstöße|Verstoß|нарушен|порушен|انتهاك|خرق|نقض",
    "arrested": r"arrest|detain|festgenommen|Festnahmen|détenus|interpell|задержан|затриман|معتقل|اعتقال|بازداشت",
    "missing": r"\bmissing\b|vermisst|disparus?|desaparecid|пропал|зник|مفقود",
}
WHAT = {k: re.compile(v, re.I) for k, v in WHAT.items()}
WORDS = r"two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozens|hundreds|thousands|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|Dutzende|Hunderte|Tausende"
THOUSAND = r"হাজার|हज़ार|हजार"
FIGURE = re.compile(rf"\d+\s*(?:{THOUSAND})(?:\s*\d+)?|\d(?:[\d.,\u202f\u00a0]*\d)?|\b(?:{WORDS})\b", re.I)
SPLIT = re.compile(r"(?<=[.!?؟。।])\s+|\n+")
# Ganze Monatsnamen: Wortanfänge träfen auch "20 marines" oder "3 separate".
MONTH = (r"(?:Jan(?:uary|uar)?|Feb(?:ruary|ruar)?|Mar(?:ch|zo|ço)?|Apr(?:il|ile)?|May(?!\s+(?:have|be|also|not|yet))|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember|embre|iembre|embro)?|Dec(?:ember|embrie)?|Dez(?:ember|embro)?|Okt(?:ober)?|März|Mai|Juni|Juli"
         r"|janvier|février|mars|avril|juin|juillet|août|septembre|octobre|décembre|enero|febrero|abril|mayo|junio|julio|agosto|septiembre|octubre|diciembre|janeiro|fevereiro|maio|junho|julho|setembro|outubro"
         r"|gennaio|febbraio|maggio|giugno|luglio|settembre|ottobre|dicembre|ianuarie|februarie|martie|aprilie|iunie|iulie|septembrie|octombrie|noiembrie"
         r"|январ[ья]|феврал[ья]|марта?|апрел[ья]|мая|май|июн[ья]|июл[ья]|августа?|сентябр[ья]|октябр[ья]|ноябр[ья]|декабр[ья]|січня|лютого|березня|квітня|травня|червня|липня|серпня|вересня|жовтня|листопада|грудня"
         r"|Ocak|Şubat|Mart|Nisan|Mayıs|Haziran|Temmuz|Ağustos|Eylül|Ekim|Kasım|Aralık"
         r"|يناير|فبراير|مارس|أبريل|مايو|يونيو|يوليو|أغسطس|سبتمبر|أكتوبر|نوفمبر|ديسمبر|كانون|دی|آذر|دسامبر|ژانویه|दिसंबर|जनवरी|ডিসেম্বর|জানুয়ারি)(?!\w)\.?")
# Tag, Uhrzeit, Jahr, Alter und Dauer stehen oft neben "killed" und sind keine Zählung.
DATED = re.compile(rf"\b\d{{1,2}}(?:st|nd|rd|th|\.)?\s*(?:de\s+|of\s+)?{MONTH}(?:,?\s*(?:de\s+)?\d{{4}})?|\b{MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?\b(?!\s+(?:people|civilians|soldiers))(?:,?\s*\d{{4}})?"
                   r"|\d{1,2}\s*[月日일월]|\b\d{4}\s*[年년]|(?<=[A-Za-zА-Яа-я]-)\d+|\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b|\b\d{1,2}[:.h]\d{2}\b(?!\s*(?:million|Millionen))|\b\d{1,2}\s*(?:[ap]\.?m\b\.?|Uhr\b)|\b(?:19|20)\d{2}\b(?![.,]\d|\s+(?:people|civilians|soldiers|violations|dead|killed|injured|wounded|Menschen|Verstöße|Tote|Verletzte))"
                   r"|\b(?:aged?|im Alter von)\s+\d{1,3}\b|\b\d{1,3}(?:[- ]year[- ]old|[- ]?jährig\w*|\s+Jahre alt|\s+ans\b|\s+años\b|\s+anni\b|-летн\w+|-річн\w+)|(?<=,\s)\d{2}(?=,\s)"
                   r"|\b\d{1,3}[- ]?(?:hours?|days?|minutes?|weeks?|months?|years?|Stunden|Tagen?|Minuten|Wochen|Monaten?|Jahren?|heures|jours|horas|días|dias|ore|giorni|час(?:а|ов)?|годин[иу]?|дн(?:я|ей|і|ів)|день|суток)\b(?!\s+(?:dead|killed))", re.I)
NEAR, LONG, PER_SOURCE, PER_KIND = 60, 260, 5, 25


def value(s):
    """Zahlenwert einer Fundstelle. Punkt und Komma vor drei Ziffern trennen in jeder Sprache Tausender."""
    if m := re.fullmatch(rf"(\d+)\s*(?:{THOUSAND})\s*(\d+)?", s):
        return float(int(m[1]) * 1000 + int(m[2] or 0))
    if re.fullmatch(r"\d{1,3}(?:[.,\u202f\u00a0]\d{3})+", s):
        s = re.sub(r"\D", "", s)
    return next(iter(numbers(s, "en", True)), None)


def undated(t):
    """Text gleicher Länge ohne Daten, Uhrzeiten, Alters- und Zeitspannen."""
    return DATED.sub(lambda m: " " * len(m.group()), t)


def higher(than, what, m):
    """Größere Stände derselben Art, die noch zum selben Ereignis gehören können: bei Toten, Verletzten und Vermissten
    höchstens das Dreifache. Verstöße wachsen von Hunderten auf Tausende, dort gibt es keine Grenze."""
    out = {}
    for r in m.counts():
        if r["what"] == what and r["figure"] and than < r["figure"] and (what in ("violations", "arrested") or r["figure"] <= 3 * than):
            out.setdefault(r["figure"], []).append(r["source_id"])
    return dict(sorted(out.items()))


def counts(m):
    """[{source_id, outlet, date, what, text}], nach Art und Datum. Gleiche Zahl zur gleichen Sache steht höchstens dreimal da."""
    rows, seen = [], {}
    for s in m.sources:
        n, used = 0, set()
        for t in SPLIT.split(m.text.get(s["id"]) or "\n".join(x for x in (s.get("title"), s.get("summary")) if x)):
            plain = undated(t)
            for what, pat in WHAT.items():
                hits = [(f, w) for w in pat.finditer(t) for f in FIGURE.finditer(plain) if min(abs(f.start() - w.end()), abs(w.start() - f.end())) <= NEAR]
                if not hits or n >= PER_SOURCE:
                    continue
                f, w = min(hits, key=lambda h: min(abs(h[0].start() - h[1].end()), abs(h[1].start() - h[0].end())))
                key = (what, value(f.group()) or f.group().lower())
                if key in used or seen.get(key, 0) >= 3:
                    continue
                used.add(key)
                seen[key] = seen.get(key, 0) + 1
                a = max(0, min(f.start(), w.start()) - 90)
                rows.append({"source_id": s["id"], "outlet": m.outlet[s["id"]], "date": s.get("estimated_date"), "what": what, "figure": value(f.group()), "text": " ".join(t[a:a + LONG].split())})
                n += 1
    rows.sort(key=lambda r: (r["what"], r["date"] or ""))
    return [r for i, r in enumerate(rows) if sum(x["what"] == r["what"] for x in rows[:i]) < PER_KIND]
