"""Ordnet die Dossiers eines Tages den Themen zu. Namen bestehender Themen ändert nur ein Mensch."""
import json
import os
import re
import unicodedata

from ..themes import order


def slugify(name, taken):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "theme"
    base, n = s, 2
    while s in taken:
        s, n = f"{base}-{n}", n + 1
    return s


def _same(name, themes):
    key = lambda x: re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFKD", x or "").encode("ascii", "ignore").decode().lower()).strip()
    return next((t["id"] for t in themes if key(name) in {key(t["name_en"]), key(t["name_de"])} | {key(a) for a in t.get("aliases") or []}), None)


async def assign(call, data, dossiers, headlines):
    """`dossiers`: [{id, headline, summary}]. Ändert `data` und gibt die neuen Themen zurück."""
    todo = [d for d in dossiers if d["id"] not in data["assignments"]]
    if not todo:
        return []
    live = [t for t in data["themes"] if not t.get("merged_into")]
    last = {}
    for i in sorted(data["assignments"], key=order):
        if t := data["assignments"][i].get("theme"):
            last[t] = i
    ctx = {"themes": [{"id": t["id"], "name": t["name_en"], "scope": t["scope"], "last_date": last.get(t["id"], "")[3:13] or None,
                       "last_headline": headlines.get(last.get(t["id"]))} for t in live], "dossiers": todo}
    ids, want = {t["id"] for t in live}, {d["id"] for d in todo}

    def rules(x):
        got = [a["dossier"] for a in x["assignments"]]
        out = [] if sorted(got) == sorted(want) else [f"every dossier exactly once: {sorted(want)}"]
        for a in x["assignments"]:
            for k in ("theme", "also"):
                if a[k] and a[k] not in ids:
                    out.append(f"{a['dossier']}: unknown theme id {a[k]} in {k}")
            if bool(a["theme"]) == bool(a["new_theme"]):
                out.append(f"{a['dossier']}: give either an existing theme or a new_theme")
        return out

    x, left = await call.ask("themes", ctx, rules, tag=todo[0]["id"][:13])
    if left:
        from .llm import Failed
        raise Failed("themes: " + "; ".join(left[:5]))
    new = []
    for a in sorted(x["assignments"], key=lambda a: a["dossier"]):
        tid = a["theme"]
        if not tid:
            n = a["new_theme"]
            tid = _same(n["name_en"], data["themes"]) or _same(n["name_de"], data["themes"])
            if not tid:
                tid = "th-" + a["dossier"][3:]
                t = {"id": tid, "slug": slugify(n["name_en"], {t["slug"] for t in data["themes"]}), **n, "reviewed": False, "merged_into": None, "aliases": []}
                data["themes"].append(t)
                new.append(t)
        data["assignments"][a["dossier"]] = {"theme": tid, "also": a["also"] if a["also"] != tid else None}
    return new


def save(data, path):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf-8")
    os.replace(tmp, path)
