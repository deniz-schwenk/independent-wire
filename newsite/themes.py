"""Themenregister: feste IDs, Namen nur durch Menschen änderbar."""
import json
from collections import defaultdict


class Register:
    def __init__(self, path):
        self.data = json.loads(path.read_text("utf-8"))
        self.by_id = {t["id"]: t for t in self.data["themes"]}
        if len(self.by_id) != len(self.data["themes"]):
            raise ValueError("Themenregister: doppelte ID")
        slugs = [t["slug"] for t in self.data["themes"]]
        if len(set(slugs)) != len(slugs):
            raise ValueError("Themenregister: doppelter Slug")
        for i, a in self.data["assignments"].items():
            for k in ("theme", "also"):
                if a.get(k) and a[k] not in self.by_id:
                    raise ValueError(f"Themenregister: {i} zeigt auf unbekanntes Thema {a[k]}")

    def resolve(self, tid):
        seen = set()
        while tid and self.by_id[tid].get("merged_into"):
            if tid in seen:
                raise ValueError(f"Themenregister: Kreis bei {tid}")
            seen.add(tid)
            tid = self.by_id[tid]["merged_into"]
        return tid

    def of(self, tp_id):
        a = self.data["assignments"].get(tp_id) or {}
        main, also = self.resolve(a.get("theme")), self.resolve(a.get("also"))
        return {"theme": main, "also": also if also != main else None}

    def name(self, tid, lang):
        return self.by_id[tid][f"name_{lang}"]

    def slug(self, tid):
        return self.by_id[tid]["slug"]

    def members(self, ids):
        """Thema -> (Hauptthema-Dossiers, dazu nur im Verlauf gezeigte), jeweils neueste zuerst."""
        main, also = defaultdict(list), defaultdict(list)
        for i in sorted(ids, key=order, reverse=True):
            a = self.of(i)
            if a["theme"]:
                main[a["theme"]].append(i)
            if a["also"]:
                also[a["also"]].append(i)
        return main, also


def order(tp_id):
    """Sortierschlüssel: Datum, dann Platz 1 vor Platz 3 (bei absteigender Sortierung)."""
    return tp_id[3:13], -int(tp_id[14:])
