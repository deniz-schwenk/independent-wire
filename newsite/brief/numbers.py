"""Zahlen aus Texten lesen und vergleichen."""
import re
import unicodedata

SCALE = {"thousand": 1e3, "tausend": 1e3, "million": 1e6, "millionen": 1e6, "mio": 1e6, "m": 1e6, "billion": 1e9, "bn": 1e9,
         "milliarden": 1e9, "milliarde": 1e9, "mrd": 1e9, "trillion": 1e12, "billionen": 1e12}
WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                                    "seventeen eighteen nineteen twenty".split())}
WORDS_DE = {w: i for i, w in enumerate("null ein zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn "
                                       "siebzehn achtzehn neunzehn zwanzig".split())} | {"eine": 1, "eins": 1, "einen": 1, "einem": 1, "einer": 1}
NUM = re.compile(r"\d+(?:[.,\u202f\u00a0 ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?")


def _one(s, lang):
    s = re.sub(r"[\u202f\u00a0 ]", "", s)
    thousand, dec = (".", ",") if lang == "de" else (",", ".")
    if re.fullmatch(r"\d{1,3}(?:%s\d{3})+(?:%s\d+)?" % (re.escape(thousand), re.escape(dec)), s):
        s = s.replace(thousand, "")
    return float(s.replace(dec, ".")) if s.count(dec) <= 1 and thousand not in s else float(re.sub(r"[.,]", "", s))


def _ascii(s):
    return "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() and unicodedata.digit(c, None) is not None else c for c in s or "")


def numbers(s, lang="en", words=False):
    """Zahlenwerte eines Textes, Größenwörter eingerechnet ("1.5 million" = 1500000)."""
    s, out = _ascii(s), []
    for m in NUM.finditer(s):
        v = _one(m.group(), lang)
        nxt = re.match(r"[\s-]*([A-Za-zäöüß]+)", s[m.end():])
        w = nxt.group(1).lower() if nxt else ""
        glued = nxt and not s[m.end():m.end() + 1].isspace()
        out.append(v * SCALE[w] if w in SCALE and (w != "m" or glued) else v)
    if words:
        table = WORDS_DE if lang == "de" else WORDS
        out += [float(table[w]) for w in re.findall(r"[a-zäöüß]+", s.lower()) if w in table]
    return out


def in_material(value, hay):
    """Kommt der Wert im Quelltext vor, in irgendeiner üblichen Schreibweise?"""
    seen = set(numbers(hay, "en", True)) | set(numbers(hay, "de"))
    return any(abs(value - x) < 1e-9 * max(1, value) for x in seen) or any(abs(value / k - x) < 1e-9 * max(1, x) for k in (1e3, 1e4, 1e6, 1e8, 1e9, 1e12) if value >= k for x in seen)
