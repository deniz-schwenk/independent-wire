"""Strike ``what_is_missing`` entries that the final dossier itself disproves.

The Consolidator only sees gap descriptions written *before* research, writing
and pruning were finished. An entry such as "Hebrew-language or Israel-based
outlets" can therefore be published next to a source list that contains an
Israeli, Hebrew-language outlet. This module compares each entry with the final
sources and with the actors who speak in them.

Deliberately conservative: an entry is struck only when EVERY subject it names is
understood and disproved. Anything scoped to a topic ("... reporting on the
blast"), hedged ("beyond a single statement") or not understood stays.
"""

from __future__ import annotations

import re
from typing import Any, Optional

# Outlets the state itself runs. "state_influenced" is private ownership under pressure,
# which does not clearly disprove "state media are missing".
_STATE_MEDIA = ("state_directed",)

# country (canonical name in final_sources) -> adjectives / short names
_DEMONYMS: dict[str, tuple[str, ...]] = {
    "Argentina": ("argentine", "argentinian"), "Austria": ("austrian",),
    "Bangladesh": ("bangladeshi",), "Belarus": ("belarusian",), "Belgium": ("belgian",),
    "Brazil": ("brazilian",), "Bulgaria": ("bulgarian",), "Canada": ("canadian",),
    "China": ("chinese",), "Colombia": ("colombian",), "Cuba": ("cuban",),
    "Czech Republic": ("czech",), "Egypt": ("egyptian",), "France": ("french",),
    "Georgia": ("georgian",), "Germany": ("german",), "Greece": ("greek",),
    "Hungary": ("hungarian",), "India": ("indian",), "Indonesia": ("indonesian",),
    "Iran": ("iranian",), "Iraq": ("iraqi",), "Israel": ("israeli",), "Italy": ("italian",),
    "Japan": ("japanese",), "Jordan": ("jordanian",), "Kazakhstan": ("kazakh",),
    "Kenya": ("kenyan",), "Kuwait": ("kuwaiti",), "Latvia": ("latvian",),
    "Lebanon": ("lebanese",), "Malaysia": ("malaysian",), "Mexico": ("mexican",),
    "Nepal": ("nepali", "nepalese"), "Netherlands": ("dutch",), "Nigeria": ("nigerian",),
    "Norway": ("norwegian",), "Oman": ("omani",), "Pakistan": ("pakistani",),
    "Philippines": ("philippine", "filipino"), "Poland": ("polish",),
    "Portugal": ("portuguese",), "Qatar": ("qatari",), "Romania": ("romanian",),
    "Russia": ("russian",), "Saudi Arabia": ("saudi", "saudi arabian"),
    "Serbia": ("serbian",), "Singapore": ("singaporean",), "South Africa": ("south african",),
    "South Korea": ("south korean",), "Spain": ("spanish",), "Sudan": ("sudanese",),
    "Switzerland": ("swiss",), "Syria": ("syrian",), "Taiwan": ("taiwanese",),
    "Thailand": ("thai",), "Turkey": ("turkish",), "Ukraine": ("ukrainian",),
    "United Arab Emirates": ("emirati", "uae"),
    "United Kingdom": ("british", "uk", "uk-based"),
    "United States": ("american", "us", "u.s."), "Uzbekistan": ("uzbek",),
    "Venezuela": ("venezuelan",), "Vietnam": ("vietnamese",), "Yemen": ("yemeni",),
}
_LANGUAGES: dict[str, str] = {
    "arabic": "ar", "bengali": "bn", "bulgarian": "bg", "chinese": "zh", "czech": "cs",
    "dutch": "nl", "english": "en", "french": "fr", "german": "de", "greek": "el",
    "hebrew": "he", "hindi": "hi", "hungarian": "hu", "indonesian": "id",
    "italian": "it", "japanese": "ja", "korean": "ko", "nepali": "ne", "pashto": "ps",
    "persian": "fa", "farsi": "fa", "polish": "pl", "portuguese": "pt",
    "romanian": "ro", "russian": "ru", "serbian": "sr", "spanish": "es", "thai": "th",
    "turkish": "tr", "ukrainian": "uk", "urdu": "ur", "uzbek": "uz", "vietnamese": "vi",
}
_COUNTRY_OF = {adj: c for c, adjs in _DEMONYMS.items() for adj in adjs}
_COUNTRY_OF.update({c.lower(): c for c in _DEMONYMS})

_MEDIA = (r"(?:(?:news|state|domestic|local|national|independent) )?"
          r"(?:media|press|outlets?|newspapers?|coverage|reporting|sources?)"
          r"(?: (?:outlets?|voices|coverage|reporting|sources))?")
_LANG = "|".join(sorted(_LANGUAGES, key=len, reverse=True))
_CTRY = "|".join(re.escape(c) for c in sorted(_COUNTRY_OF, key=len, reverse=True))
_OFFICIAL = (r"(?:government|official|military|army|defen[cs]e ministry|foreign ministry|officials)"
             r"(?: (?:officials?|voices?|perspectives?|responses?|positions?|reactions?|sources?))?")

_LANG_SUBJECT = re.compile(rf"(?P<lang>{_LANG})(?:-|\s)language(?: {_MEDIA})?", re.I)
_MEDIA_SUBJECT = re.compile(rf"(?P<ctry>{_CTRY})(?:-based)?(?: {_MEDIA})", re.I)
_BASED_SUBJECT = re.compile(rf"(?P<ctry>{_CTRY})-based", re.I)
_OFFICIAL_SUBJECT = re.compile(rf"(?P<ctry>{_CTRY}) {_OFFICIAL}", re.I)

# The entry's subject ends at the first of these; what follows is justification.
_TAIL = re.compile(r"\s*(?:,\s*(?:despite|with|given|leaving|though|although|even though)\b"
                   r"|\s+despite\b|\s[—–]\s|;)", re.I)
# The entry concedes that the voice is there, only thinly: not a contradiction.
_HEDGE = re.compile(r"\b(?:beyond|other than|apart from|aside from|except|substantive|"
                    r"in-depth|direct(?:ly)?|on-record|first-hand|firsthand)\b", re.I)
_SPLIT = re.compile(r"\s*,\s*(?:and\s+|or\s+)?|\s+(?:and|or|plus)\s+", re.I)


def _official_speaks(country: str, actors: list[dict], source_ids: set[str]) -> Optional[str]:
    """Name of a government/military actor of ``country`` with a literal quote."""
    names = [country, *_DEMONYMS[country]]
    alt = "|".join(re.escape(n) for n in names)
    starts = re.compile(rf"^(?:the )?(?:{alt})\b", re.I)
    of_country = re.compile(rf"\bof (?:the )?(?:state of )?(?:{alt})$", re.I)
    for actor in actors:
        if not isinstance(actor, dict) or actor.get("is_anonymous"):
            continue
        if actor.get("type") not in ("government", "military"):
            continue
        role = (actor.get("role") or "").strip()
        name = (actor.get("name") or "").strip()
        if re.search(r"\b(?:former|ex-|militia|opposition)\b", f"{name} {role}", re.I):
            continue
        if not (starts.search(name) or starts.search(role) or of_country.search(role)):
            continue
        for quote in actor.get("quotes") or []:
            if (isinstance(quote, dict) and quote.get("evidence_type") == "stated"
                    and quote.get("verbatim") and quote.get("source_id") in source_ids):
                return name
    return None


def _disproof(subject: str, sources: list[dict], actors: list[dict]) -> Optional[str]:
    """Evidence against "``subject`` is missing", or None when there is none."""
    state_only = re.search(r"\bstate (?:media|press|outlets?)", subject, re.I)

    def outlets(key: str, value: str) -> Optional[str]:
        hits = [s.get("outlet") or s.get("id") or "?" for s in sources
                if s.get(key) == value
                and (not state_only
                     or s.get("editorial_independence") in _STATE_MEDIA)]
        return ", ".join(hits[:3]) if hits else None

    m = _LANG_SUBJECT.fullmatch(subject)
    if m:
        return outlets("language", _LANGUAGES[m["lang"].lower()])
    m = _MEDIA_SUBJECT.fullmatch(subject) or _BASED_SUBJECT.fullmatch(subject)
    if m:
        return outlets("country", _COUNTRY_OF[m["ctry"].lower()])
    m = _OFFICIAL_SUBJECT.fullmatch(subject)
    if m:
        ids = {s.get("id") for s in sources}
        return _official_speaks(_COUNTRY_OF[m["ctry"].lower()], actors, ids)
    return None


def contradiction(entry: str, sources: list[dict], actors: list[dict]) -> Optional[str]:
    """Return the evidence that disproves ``entry``, or None to keep it."""
    head = _TAIL.split(entry.strip(), maxsplit=1)[0].strip(" .")
    if not head or _HEDGE.search(entry):
        return None
    evidence = []
    for subject in filter(None, (p.strip() for p in _SPLIT.split(head))):
        found = _disproof(subject, sources, actors)
        if not found:
            return None
        evidence.append(f"{subject}: {found}")
    return "; ".join(evidence) or None


def split_contradicted(
    entries: list[str], sources: list[Any], actors: list[Any]
) -> tuple[list[str], list[tuple[str, str]]]:
    """``(kept, [(struck entry, evidence), ...])`` in input order."""
    srcs = [s for s in sources or [] if isinstance(s, dict)]
    acts = [a for a in actors or [] if isinstance(a, dict)]
    kept: list[str] = []
    struck: list[tuple[str, str]] = []
    for entry in entries or []:
        why = contradiction(entry, srcs, acts)
        if why:
            struck.append((entry, why))
        else:
            kept.append(entry)
    return kept, struck
