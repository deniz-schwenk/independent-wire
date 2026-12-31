"""Wer auf der Seite als fehlend steht, darf im Dossier nicht vorkommen.

Die Seite sagt nur den Namen und "kommt nicht vor". Darum zählt hier der Name allein, nicht das Thema, auf das ihn das alte Dossier beschränkte.
Zwei Modelle prüfen: eines an den Sprechern und Quellenangaben, eines an allen Artikeln. Findet eines jemanden, wird der Name enger oder fällt weg.
"""
import asyncio

from . import final, llm
from .write import SIZE

ROUNDS = 2  # Ein engerer Name wird noch einmal geprüft und fällt weg, wenn auch er nicht stimmt.


def known(m):
    return {s["name"].casefold() for s in m.speakers} | {o.casefold() for o in m.outlet.values()}


def heard(row, m, names):
    """Wer die Angabe "fehlt" widerlegt: ein bekannter Sprecher oder ein Medium, oder jemand mit wörtlichem Beleg."""
    return [h["who"] for h in row["heard"] if h["who"].casefold() in names or h["source_id"] and h["passage"] and final.proven([h], m)]


async def ask(call, role, items, m, full):
    said = {s["id"]: [t for _, t in m.own(s["id"])][:6] for s in m.speakers}
    ctx = {"missing": items, "speakers": [{**{k: s[k] for k in ("name", "role", "group")}, "says": said[s["id"]]} for s in m.speakers],
           "sources": [{"source_id": s["id"], "outlet": s.get("outlet"), "country": s.get("country"), "language": s.get("language"), "title": s.get("title"),
                        **({"text": m.text[s["id"]][:20_000]} if full and m.text.get(s["id"]) else {"summary": s.get("summary")})} for s in m.sources]}
    want, names = [x["id"] for x in items], known(m)

    def rules(x):
        got = {r["id"]: r for r in x["missing"]}
        return ([] if sorted(got) == sorted(want) and len(x["missing"]) == len(want) else [f"list each of these ids once: {want}"]) + [
            f"{k}: heard needs a name copied from speakers or sources, or a source_id with a passage copied character by character" for k, r in got.items() if r["verdict"] == "heard" and not heard(r, m, names)] + [
            f"{k}: narrower has {len(r['narrower'])} characters, at most {SIZE['missing']} allowed" for k, r in got.items() if len(r["narrower"] or "") > SIZE["missing"]]

    x, _ = await call.ask(role, ctx, rules, tag=m.id)
    return {r["id"]: (heard(r, m, names), r["narrower"]) for r in x["missing"] if r["verdict"] == "heard"}


async def check(call, b, m):
    """-> Protokoll. Ändert `missing_names` und `not_missing` in `b`. Fällt eines der beiden Modelle aus, gilt das andere."""
    desc, log = dict(m.missing), []
    state = {f"m{i}": dict(x) for i, x in enumerate(b["missing_names"], 1)}
    todo = list(state)
    for n in range(ROUNDS):
        if not todo:
            break
        items = [{"id": k, "name": state[k]["short_name"], "description": desc[state[k]["index"]].get("description")} for k in todo]
        got = await asyncio.gather(ask(call, "missing_check", items, m, False), ask(call, "missing_read", items, m, True), return_exceptions=True)
        good = [g for g in got if not isinstance(g, BaseException)]
        for g in got:
            if isinstance(g, BaseException) and not (isinstance(g, (llm.Failed, llm.Budget)) and good):
                raise g
        again = []
        for k in todo:
            hits = [g[k] for g in good if k in g and g[k][0]]
            if not hits:
                continue
            old = state[k]["short_name"]
            new = next((x.strip().rstrip(".") for _, x in hits if x and len(x) <= SIZE["missing"] and x.strip().casefold() != old.casefold()), None) if n + 1 < ROUNDS else None
            log.append({"name": old, "heard": list(dict.fromkeys(w for who, _ in hits for w in who))[:6], "after": new})
            if new:
                state[k]["short_name"] = new
                again.append(k)
            else:
                b["not_missing"] = [*b.get("not_missing", []), state.pop(k)["index"]]
        todo = again
    b["missing_names"], b["missing_checked"] = list(state.values()), True
    return log
