"""Alle festen Texte der Seite in beiden Sprachen."""
import json
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MONTHS = {
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(),
    "en": "January February March April May June July August September October November December".split(),
}
WEEKDAYS = {"de": "Mo Di Mi Do Fr Sa So".split(), "en": "Mon Tue Wed Thu Fri Sat Sun".split()}

GROUPS = {  # Akteurstyp -> (Einzelzeile, "kommt nicht zu Wort"-Form)
    "de": {
        "government": "Regierung", "military": "Militär", "legislature": "Parlament", "judiciary": "Justiz",
        "international_org": "Internationale Organisationen", "industry": "Wirtschaft",
        "civil_society": "Zivilgesellschaft", "academia": "Wissenschaft", "media": "Medien",
        "affected_community": "Betroffene",
    },
    "en": {
        "government": "Government", "military": "Military", "legislature": "Parliament", "judiciary": "Judiciary",
        "international_org": "International organisations", "industry": "Business",
        "civil_society": "Civil society", "academia": "Academia", "media": "Media",
        "affected_community": "People affected",
    },
}
STATE_GROUPS = ("government", "military", "legislature")

REGIONS = {
    "de": {
        "europe_central_asia": "Europa und Zentralasien", "middle_east_north_africa": "Naher Osten und Nordafrika",
        "east_asia_pacific": "Ostasien und Pazifik", "south_asia": "Südasien",
        "latin_america_caribbean": "Lateinamerika", "north_america": "Nordamerika",
        "sub_saharan_africa": "Subsahara-Afrika",
    },
    "en": {
        "europe_central_asia": "Europe and Central Asia", "middle_east_north_africa": "Middle East and North Africa",
        "east_asia_pacific": "East Asia and Pacific", "south_asia": "South Asia",
        "latin_america_caribbean": "Latin America", "north_america": "North America",
        "sub_saharan_africa": "Sub-Saharan Africa",
    },
}

T = {
    "de": {
        "start": "Start", "archive": "Archiv", "menu": "Hauptmenü", "beta": "Vorschau",
        "beta_note": "Diese Seite ist eine Vorschau.", "beta_link": "Zur bisherigen Ausgabe",
        "lead": "Ein Dossier zeigt, {k}was die Quellen berichten, {r}wo sie sich widersprechen und {o}wer gar nicht vorkommt.",
        "sources": ("Quelle", "Quellen"), "languages": ("Sprache", "Sprachen"), "dossiers": ("Dossier", "Dossiers"),
        "to_dossier": "Zum Dossier", "yesterday": "Gestern", "earlier": "Zuletzt", "week": "Die Woche davor",
        "since": "{n} seit {month}", "search_archive": "Im Archiv suchen",
        "running": "Was weiterläuft: {n} in 14 Tagen",
        "running_cap": "Jedes gefüllte Feld ist ein Tag mit Dossier. Eine Zahl heißt: mehrere an einem Tag.",
        "single": "Einzelne Themen", "running_aria": "{name}: {n} vom {a} bis {b}",
        "month_h": "Wer in den letzten 30 Tagen zu Wort kam",
        "month_state": "{p} % der Stimmen sind Regierung, Militär oder Parlament",
        "month_aff": "{p} % sind Menschen, die es betrifft",
        "month_afr": "{a} von {b} Quellen kommen aus Subsahara-Afrika",
        "month_cap": "Ausgezählt über {n} bis {b}.",
        "squares": "{n} Felder, {k} davon gefüllt",
        "what": "Was passiert ist", "sections": "Abschnitte",
        "reported": "Berichtet", "disputed": "Umstritten", "missing": "Fehlt",
        "reported_h": "Das berichten mehrere Quellen übereinstimmend",
        "reported_none": "Für dieses Dossier liegt noch keine geprüfte Faktenliste vor.",
        "said_by": "Angabe: {x}", "read_by": "berichtet in {n}", "media": ("Medium", "Medien"),
        "disputed_h": "Hier widersprechen sich die Quellen", "assess_h": "Worüber gestritten wird",
        "disputed_none": "Kein Widerspruch zur Sache gefunden",
        "per1": "Je Strich einer.", "perN": "Je Strich {n}.",
        "atleast": "Balken gleicher Maßstab, Zahlen wie berichtet.",
        "pos_h": ("Eine Position", "{n} Positionen, nach Zahl der Quellen"),
        "pos_cap": ("Viele Quellen heißt oft berichtet. Es heißt nicht: wahr.", "Gezählt sind Artikel mit einer Aussage, die die Position ganz trägt. Viele heißt oft berichtet, nicht wahr."), "pos_tap": "Antippen zeigt, wer die Position vertritt.",
        "held_by": "Vertreten von:",
        "pos_more": ("Eine weitere Position", "{n} weitere Positionen"),
        "voices_h": "Wer spricht: {k} von {n} Stimmen sind Regierung, Militär oder Parlament",
        "voices_aria": "{n} Felder, davon {k} gefüllt für Regierung, Militär und Parlament",
        "miss_h": "Wer fehlt: diese Stimmen kommen nicht vor", "and_more": "und {n} weitere", "miss_none": "Keine fehlende Stimme vermerkt.",
        "reg_note": "Jede Schicht ist eine Quelle. Viele Quellen heißt oft berichtet. Es heißt nicht: wahr.",
        "reg_h0": "Woher die Quellen kommen", "reg_h": ("Woher die Quellen kommen: eine Weltregion fehlt", "Woher die Quellen kommen: {n} Weltregionen fehlen"),
        "unknown_country": "Land unbekannt",
        "chain_h": "Wie es dazu kam", "chain_link": "Ganzer Verlauf: {name}",
        "deep_h": "Alles nachprüfen", "deep_src": "Alle Quellen", "deep_from": "{a} aus {b}", "from_media": ("einem Medium", "{n} Medien"), "deep_act": "Alle Akteure",
        "deep_old": "Ausführliche bisherige Fassung", "also": "Auch im Verlauf von {name}.",
        "theme_q": "Laufendes Thema", "theme_span": "Die letzten {n}, {a} bis {b}.", "theme_one": "Bisher ein Dossier, {a}.",
        "theme_all": "Alle {n} seit {month}", "theme_gap_all": "Nicht zu Wort gekommen: {g}, in keiner der letzten {n} Folgen",
        "theme_gap": "Oft nicht zu hören: {g}, in {k} von {n} Folgen",
        "theme_gap_few": "Nicht immer zu hören: {g}, in {k} von {n} Folgen fehlt die Gruppe",
        "theme_gap_none": "In jeder Folge kamen alle geprüften Gruppen zu Wort",
        "theme_gap_cap": "Ocker heißt: Aus dieser Gruppe spricht an dem Tag niemand.",
        "gap_in": "fehlt in {k} von {n}", "gap_yes": "fehlt", "gap_no": "spricht",
        "theme_hist": "Was bisher geschah, und wer dabei sprach",
        "theme_hist_cap": "Zehn Felder stehen für alle Stimmen. Gefüllt ist der Anteil von Regierung, Militär und Parlament. Die Landschaft zeigt, woher die Quellen kommen.",
        "state_share": "{p} % Regierung, Militär, Parlament", "main_theme": "Hauptthema: {name}",
        "search": "Suchen", "search_ph": "Ort, Person, Medium", "theme": "Thema", "month": "Monat", "from": "Mit Quellen aus",
        "all_themes": "Alle Themen", "all_months": "Alle Monate", "all_countries": "allen Ländern",
        "reset": "Alles zurücksetzen", "none": "Kein Dossier passt. Weniger Wörter oder Filter helfen.",
        "more": "{n} weitere zeigen", "nojs": "Die Suche braucht JavaScript. Alle Dossiers stehen in der bisherigen Übersicht.",
        "foot1": "Das Projekt behauptet nicht, neutral zu sein. Es macht sichtbar, wie Berichterstattung zustande kommt.",
        "foot2": "Die Kurztexte schreibt eine KI. Alle Mengen zählt ein Programm aus den Quellen.",
        "foot_tr": "Diese Seite wurde maschinell ins Deutsche übersetzt.",
        "more_pages": "Weitere Seiten", "about": "Über das Projekt", "imprint": "Impressum", "privacy": "Datenschutz", "other": "English",
        "open_quote": "„", "close_quote": "“",
    },
    "en": {
        "start": "Home", "archive": "Archive", "menu": "Main menu", "beta": "Preview",
        "beta_note": "This is a preview.", "beta_link": "Go to the current edition",
        "lead": "A dossier shows {k}what the sources report, {r}where they contradict each other and {o}who does not appear at all.",
        "sources": ("source", "sources"), "languages": ("language", "languages"), "dossiers": ("dossier", "dossiers"),
        "to_dossier": "Open dossier", "yesterday": "Yesterday", "earlier": "Latest", "week": "The days before",
        "since": "{n} since {month}", "search_archive": "Search the archive",
        "running": "Still developing: {n} in 14 days",
        "running_cap": "Each filled square is a day with a dossier. A number means several on one day.",
        "single": "Single topics", "running_aria": "{name}: {n} from {a} to {b}",
        "month_h": "Who was heard in the last 30 days",
        "month_state": "{p}% of voices are government, military or parliament",
        "month_aff": "{p}% are people affected",
        "month_afr": "{a} of {b} sources come from Sub-Saharan Africa",
        "month_cap": "Counted across {n} up to {b}.",
        "squares": "{n} squares, {k} of them filled",
        "what": "What happened", "sections": "Sections",
        "reported": "Reported", "disputed": "Disputed", "missing": "Missing",
        "reported_h": "Several sources report the same",
        "reported_none": "There is no checked list of facts for this dossier yet.",
        "said_by": "according to {x}", "read_by": "reported by {n}", "media": ("outlet", "outlets"),
        "disputed_h": "Here the sources contradict each other", "assess_h": "What people disagree about",
        "disputed_none": "No factual contradiction found",
        "per1": "One stroke each.", "perN": "One stroke for every {n}.",
        "atleast": "Bars to the same scale, figures as reported.",
        "pos_h": ("One position", "{n} positions, by number of sources"),
        "pos_cap": ("Many sources means often reported. It does not mean true.", "We count articles with a statement that carries the whole position. Many means often reported, not true."), "pos_tap": "Tap to see who holds the position.",
        "held_by": "Held by:",
        "pos_more": ("One more position", "{n} more positions"),
        "voices_h": "Who speaks: {k} of {n} voices are government, military or parliament",
        "voices_aria": "{n} squares, {k} of them filled for government, military and parliament",
        "miss_h": "Who is missing: these voices do not appear", "and_more": "and {n} more", "miss_none": "No missing voice recorded.",
        "reg_note": "Each layer is one source. Many sources means widely reported. It does not mean true.",
        "reg_h0": "Where the sources come from", "reg_h": ("Where the sources come from: one world region is missing", "Where the sources come from: {n} world regions are missing"),
        "unknown_country": "Country unknown",
        "chain_h": "How it came to this", "chain_link": "Full history: {name}",
        "deep_h": "Check everything", "deep_src": "All sources", "deep_from": "{a} from {b}", "from_media": ("one outlet", "{n} outlets"), "deep_act": "All actors",
        "deep_old": "Detailed current version", "also": "Also part of {name}.",
        "theme_q": "Running story", "theme_span": "The last {n}, {a} to {b}.", "theme_one": "One dossier so far, {a}.",
        "theme_all": "All {n} since {month}", "theme_gap_all": "Not heard: {g}, in none of the last {n} episodes",
        "theme_gap": "Often not heard: {g}, in {k} of {n} episodes",
        "theme_gap_few": "Not always heard: {g}, absent in {k} of {n} episodes",
        "theme_gap_none": "Every group we check was heard in every episode",
        "theme_gap_cap": "Ochre means nobody from this group speaks that day.",
        "gap_in": "missing in {k} of {n}", "gap_yes": "missing", "gap_no": "speaks",
        "theme_hist": "What happened so far, and who spoke",
        "theme_hist_cap": "Ten squares stand for all voices. Black is the share of government, military and parliament. The landscape shows where the sources come from.",
        "state_share": "{p}% government, military, parliament", "main_theme": "Main story: {name}",
        "search": "Search", "search_ph": "Place, person, outlet", "theme": "Story", "month": "Month", "from": "With sources from",
        "all_themes": "All stories", "all_months": "All months", "all_countries": "all countries",
        "reset": "Reset all", "none": "No dossier matches. Try fewer words or filters.",
        "more": "Show {n} more", "nojs": "Search needs JavaScript. All dossiers are listed in the current overview.",
        "foot1": "This project does not claim to be neutral. It shows how coverage comes about.",
        "foot2": "An AI writes the short texts. A program counts every quantity from the sources.",
        "foot_tr": "", "more_pages": "More pages", "about": "About", "imprint": "Imprint", "privacy": "Privacy", "other": "Deutsch",
        "open_quote": "“", "close_quote": "”",
    },
}

NUM = {
    "de": "null ein zwei drei vier fünf sechs sieben acht neun zehn elf zwölf".split(),
    "en": "no one two three four five six seven eight nine ten eleven twelve".split(),
}


def word(n, lang, cap=False):
    s = NUM[lang][n] if 1 < n < 13 else str(n)
    return s[:1].upper() + s[1:] if cap else s


def num(n, lang):
    return f"{n:,}".replace(",", "." if lang == "de" else ",")


def count(n, key, lang):
    one, many = T[lang][key]
    return f"{num(n, lang)} {one if n == 1 else many}"


def parts(date):
    y, m, d = date.split("-")
    return int(y), int(m), int(d)


def day(date, lang):
    _, m, d = parts(date)
    return f"{d}.{m}." if lang == "de" else f"{d} {MONTHS['en'][m - 1][:3]}"


def long_date(date, lang, year=True):
    y, m, d = parts(date)
    s = f"{d}. {MONTHS['de'][m - 1]}" if lang == "de" else f"{d} {MONTHS['en'][m - 1]}"
    return f"{s} {y}" if year else s


def month(date, lang):
    y, m, _ = parts(date + "-01" if len(date) == 7 else date)
    return f"{MONTHS[lang][m - 1]} {y}"


@lru_cache
def _places():
    raw = json.loads((ROOT / "config" / "de_places.json").read_text("utf-8"))
    return {k: v["de"] for k, v in raw.items() if isinstance(v, dict) and "de" in v}


@lru_cache
def _buckets():
    raw = json.loads((ROOT / "config" / "region_buckets.json").read_text("utf-8"))["buckets"]
    return {c: b for b, v in raw.items() for c in v["countries"]}


ALIASES = {
    "UK": "United Kingdom", "GB": "United Kingdom", "US": "United States", "USA": "United States",
    "UAE": "United Arab Emirates", "AE": "United Arab Emirates", "Türkiye": "Turkey", "Czechia": "Czech Republic",
}


def country(raw):
    """Ländername auf die Schreibweise der Regionentabelle bringen; None, wenn unbekannt."""
    c = re.split(r"\s*[(/]", raw or "")[0].strip()
    c = ALIASES.get(c, c)
    if c in _buckets():
        return c
    back = {v: k for k, v in _places().items()}
    c = back.get(c, c)
    c = ALIASES.get(c, c)
    return c if c in _buckets() else None


def country_name(c, lang):
    return _places().get(c, c) if lang == "de" else c


def region(c):
    return _buckets().get(c)
