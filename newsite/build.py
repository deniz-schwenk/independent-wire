"""Baut die ganze Seite aus fertigen Dateien.

    python -m newsite.build --packages output --themes site/data/themes.json --out site/neu --preview

Reihenfolge und Ergebnis hängen nur von den Eingaben ab: gleicher Input, gleiche Bytes.
"""
import argparse
import datetime
import hashlib
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

from . import land, model, pages
from .texts import GROUPS, MONTHS, STATE_GROUPS, T, country_name
from .themes import Register, order

STATIC = Path(__file__).parent / "static"


class Ctx:
    """Alles, was Seiten über Adressen wissen müssen."""

    def __init__(self, lang, base, reg, new_ids, preview, assets):
        self.lang, self.base, self.reg, self.new_ids, self.preview, self.assets = lang, base.rstrip("/"), reg, new_ids, preview, assets
        self.site_url = "https://independent-wire.org"
        self.old_home = "/de/" if lang == "de" else "/"

    def url(self, path, lang=None):
        return f'{self.base}{"/de" if (lang or self.lang) == "de" else ""}/{path}'

    def old_url(self, tp_id):
        return f'{"/de" if self.lang == "de" else ""}/reports/{tp_id}.html'

    def report_url(self, tp_id):
        return self.url(f"reports/{tp_id}.html") if tp_id in self.new_ids else self.old_url(tp_id)

    def theme_url(self, tid):
        return self.url(f"themes/{self.reg.slug(tid)}.html")

    def asset(self, name):
        return f"{self.base}/assets/{name}?v={self.assets[name]}"


def _read(path):
    return json.loads(path.read_text("utf-8"))


def load(packages, briefs=None):
    """{tp_id: (en, de|None, brief|None, brief_de|None)}. Aufbau wie `output/<Datum>/`."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from scripts.publish_de import splice_de

    out = {}
    for p in sorted(packages.glob("20??-??-??/tp-*.json")):
        if p.name.count(".") > 1:
            continue
        tp = _read(p)
        de_file = p.parent / "de" / f"{p.stem}.de.json"
        folder = briefs / p.parent.name if briefs else p.parent / "brief"
        brief, brief_de = folder / p.name, folder / f"{p.stem}.de.json"
        out[tp["id"]] = (
            tp, splice_de(tp, _read(de_file).get("items", [])) if de_file.exists() else None,
            _read(brief) if brief.exists() else None, _read(brief_de) if brief_de.exists() else None,
        )
    return out


def row(d):
    """Was Übersichten, Themenseite und Archiv von einem Dossier brauchen."""
    c = d["counts"]
    return {
        "id": d["id"], "date": d["date"], "headline": d["headline"], "text": d["sub"] or " ".join(s["text"] for s in d["summary"]),
        "n": c["sources"], "voices": c["voices"], "state": c["state"], "groups": c["groups"], "theme": d["theme"],
        "countries": sorted({s["country"] for s in d["sources"] if s["country"]}), "outlets": sorted({s["outlet"] for s in d["sources"]}),
        "africa": sum(s["region"] == "sub_saharan_africa" for s in d["sources"]), "regions": land.counts(d),
    }


def grid(rows, last, days=14):
    end = datetime.date.fromisoformat(last)
    cols = [(end - datetime.timedelta(i)).isoformat() for i in range(days - 1, -1, -1)]
    hit = [r for r in rows if r["date"] >= cols[0]]
    seen = Counter(r["theme"] for r in hit if r["theme"])
    line = lambda ok: [sum(r["date"] == c and ok(r) for r in hit) for c in cols]
    multi = sorted((k for k, n in seen.items() if n > 1), key=lambda k: (-seen[k], k))
    lines = [(k, line(lambda r, k=k: r["theme"] == k)) for k in multi]
    single = line(lambda r: seen.get(r["theme"], 0) < 2)
    if any(single):
        lines.append((None, single))
    return cols, lines, len(hit)


def month_stats(rows, last, days=30):
    lo = (datetime.date.fromisoformat(last) - datetime.timedelta(days - 1)).isoformat()
    hit = [r for r in rows if r["date"] >= lo]
    s = lambda f: sum(f(r) for r in hit)
    return {"dossiers": len(hit), "voices": s(lambda r: r["voices"]), "state": s(lambda r: r["state"]),
            "affected": s(lambda r: r["groups"]["affected_community"]), "sources": s(lambda r: r["n"]), "africa": s(lambda r: r["africa"])}


def archive_data(ctx, rows):
    lang, t = ctx.lang, T[ctx.lang]
    themes = [k for k, _ in sorted(Counter(r["theme"] for r in rows if r["theme"]).items(), key=lambda z: (-z[1], z[0]))]
    cs = sorted({c for r in rows for c in r["countries"]})
    os_ = sorted({o for r in rows for o in r["outlets"]})
    ti, ci, oi = ({k: i for i, k in enumerate(x)} for x in (themes, cs, os_))
    return {
        "lang": lang, "months": MONTHS[lang],
        "t": {k: t[k] for k in ("all_themes", "all_months", "all_countries", "none", "more")} | {"dossier": t["dossiers"], "sources": t["sources"]},
        "themes": [[k, ctx.reg.name(k, lang)] for k in themes], "countries": [country_name(c, lang) for c in cs], "outlets": os_,
        "d": [[r["id"], r["headline"], r["text"], ti.get(r["theme"], -1), [ci[c] for c in r["countries"]], [oi[o] for o in r["outlets"]], r["n"], ctx.report_url(r["id"])] for r in rows],
    }


def build(packages, themes, out, base="/neu", since=None, preview=True, briefs=None):
    """Schreibt nach `out` und gibt einen Bericht zurück. Ein kaputtes Dossier hält die übrigen nicht auf."""
    reg, data = Register(themes), load(packages, briefs)
    if not data:
        raise SystemExit(f"Keine Topic Packages unter {packages}")
    report = {"dossiers": {}, "degraded": {}, "failed": {}, "pages": 0}
    dossiers = {"en": {}, "de": {}}
    for i, (tp, de, brief, brief_de) in data.items():
        for lang, words, bl in (("en", tp, brief), ("de", de, brief_de)):
            if words is None:
                continue
            use = brief if (lang == "en" or brief_de) else None
            try:
                d = model.build(tp, words, lang, use, bl, reg.of(i))
            except Exception as ex:  # noqa: BLE001 - ein Dossier darf den Bau nicht stoppen
                report["failed"][f"{i}.{lang}"] = repr(ex)
                continue
            dossiers[lang][i] = d
            if d["degraded"] and (not since or d["date"] >= since):
                report["degraded"][f"{i}.{lang}"] = d["degraded"]

    tmp = out.parent / (out.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    (tmp / "assets").mkdir(parents=True)

    def write(path, text):
        f = tmp / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, "utf-8")
        report["pages"] += path.endswith(".html")

    assets = {}
    for f in sorted(STATIC.rglob("*")):
        if f.is_file():
            name = f.relative_to(STATIC).as_posix()
            (tmp / "assets" / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, tmp / "assets" / name)
            assets[name] = hashlib.sha256(f.read_bytes()).hexdigest()[:10]

    fresh = lambda d: not since or d["date"] >= since
    report["landscapes"] = land.warm([(land.counts(d), z, lang) for lang, ds in dossiers.items() for d in ds.values()
                                      for z in (("narrow", "wide", "mark") if fresh(d) else ("mark",))])
    for lang, ds in dossiers.items():
        if not ds:
            continue
        new = {i for i, d in ds.items() if not since or d["date"] >= since}
        rows = [row(ds[i]) for i in sorted(ds, key=order, reverse=True)]
        by_id = {r["id"]: r for r in rows}
        ctx = Ctx(lang, base, reg, new, preview, assets)
        blob = json.dumps(archive_data(ctx, rows), ensure_ascii=False, separators=(",", ":"))
        assets[f"archive.{lang}.json"] = hashlib.sha256(blob.encode()).hexdigest()[:10]
        write(f"assets/archive.{lang}.json", blob)
        pre = "de/" if lang == "de" else ""
        main, also = reg.members(ds)
        for i in sorted(new):
            tid = ds[i]["theme"]
            chain = [by_id[x] for x in main.get(tid, []) if order(x) <= order(i)][:4][::-1] if tid else []
            write(f"{pre}reports/{i}.html", pages.dossier(ctx, ds[i], chain, tid))
        for tid in sorted(set(main) | set(also)):
            ids = sorted(main.get(tid, []) + also.get(tid, []), key=order, reverse=True)
            write(f"{pre}themes/{reg.slug(tid)}.html", pages.theme_page(
                ctx, tid, [by_id[x] for x in ids[:7]], len(main.get(tid, [])), ids[-1][3:13], set(also.get(tid, []))))
        last = rows[0]["date"]
        write(f"{pre}index.html", pages.start(ctx, ds, rows, grid(rows, last), month_stats(rows, last)))
        write(f"{pre}archive.html", pages.archive(ctx))
        report["dossiers"][lang] = {"all": len(ds), "new_pages": len(new), "without_theme": sum(not d["theme"] for d in ds.values()), "latest": last}

    # Erst wenn alles geschrieben ist, tauschen.
    old = out.parent / (out.name + ".old")
    shutil.rmtree(old, ignore_errors=True)
    if out.exists():
        out.rename(old)
    tmp.rename(out)
    shutil.rmtree(old, ignore_errors=True)
    return report


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--packages", type=Path, required=True)
    a.add_argument("--briefs", type=Path, help="Ordner der Kurzfassungen; sonst <Datum>/brief neben den Dossiers")
    a.add_argument("--themes", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--base", default="/neu")
    a.add_argument("--since", help="ab diesem Datum neue Dossierseiten, ältere verlinken auf die bisherige Fassung")
    a.add_argument("--preview", action="store_true", help="Hinweisbalken und noindex")
    o = a.parse_args(argv)
    r = build(o.packages, o.themes, o.out, o.base, o.since, o.preview, o.briefs)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 2 if r["failed"] else 0  # 2: gebaut, aber ohne einzelne Dossiers


if __name__ == "__main__":
    sys.exit(main())
