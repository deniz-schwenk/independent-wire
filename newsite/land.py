"""Legt die fertigen Landschaften ab, denn eine zu rechnen dauert ein bis sieben Sekunden.

Gleiche Zahlen und Namen ergeben immer dasselbe Bild. Deshalb rechnet der tägliche Bau nur, was neu ist.
"""
import hashlib
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .landscape import SIZES, landscape
from .texts import REGIONS

FOLDER = Path(os.environ.get("IW_LANDSCAPE_CACHE") or Path(__file__).resolve().parent.parent / "state" / "landscape")
CODE = hashlib.sha256((Path(__file__).parent / "landscape.py").read_bytes()).hexdigest()
_seen = {}


def counts(d):
    """Quellen je Weltregion in fester Reihenfolge."""
    return {k: sum(s["region"] == k for s in d["sources"]) for k in REGIONS["en"]}


def _job(regs, size, lang):
    return tuple(regs[k] for k in REGIONS["en"]), size, "" if size == "mark" else lang


def _draw(job):
    """Das SVG oder None. Ein Rechenfehler kostet nur das eine Bild."""
    ns, size, lang = job
    regs, names = dict(zip(REGIONS["en"], ns)), REGIONS[lang or "en"]
    label = None if size == "mark" else ", ".join(f"{names[k]} {n}" for k, n in sorted(regs.items(), key=lambda z: -z[1]))
    try:
        return landscape(regs, names, size, label)
    except Exception as ex:  # noqa: BLE001 - die Seite zeigt dann Balken
        print(f"Landschaft {job}: {ex!r}")
        return None


def _file(job):
    return FOLDER / (hashlib.sha256(json.dumps([CODE, job, REGIONS[job[2] or "en"]]).encode()).hexdigest()[:24] + ".svg")


def warm(jobs, workers=None):
    """Rechnet alle fehlenden Bilder nebeneinander und legt sie ab."""
    todo = []
    for job in dict.fromkeys(_job(*j) for j in jobs):
        if job in _seen or not any(job[0]):
            continue
        if _file(job).exists():
            _seen[job] = _file(job).read_text("utf-8")
        else:
            todo.append(job)
    if not todo:
        return 0
    FOLDER.mkdir(parents=True, exist_ok=True)

    def keep(done):
        for job, svg in zip(todo, done):   # sofort ablegen: ein abgebrochener Bau rechnet beim nächsten Mal weiter
            _seen[job] = svg
            if svg:
                part = _file(job).with_suffix(".part")
                part.write_text(svg, "utf-8")
                part.replace(_file(job))

    if len(todo) < 4:
        keep(map(_draw, todo))
    else:
        with ProcessPoolExecutor(workers or max(1, (os.cpu_count() or 2) - 1)) as pool:
            keep(pool.map(_draw, todo))
    return len(todo)


def get(regs, size, lang):
    """Die Landschaft als SVG, leer ohne Quellen mit bekanntem Land oder nach einem Rechenfehler."""
    if not any(regs.values()):
        return ""
    job = _job(regs, size, lang)
    if job not in _seen:
        warm([(regs, size, lang)])
    return _seen[job] or ""


assert set(REGIONS["en"]) == set(SIZES["wide"]["at"]), "Landschaft und Seite kennen verschiedene Weltregionen"
