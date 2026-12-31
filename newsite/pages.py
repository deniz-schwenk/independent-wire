"""Dossier -> HTML. Reine Funktionen, keine Dateien."""
import re
from html import escape

from . import draw, land
from .model import HOLDERS, form
from .texts import GROUPS, REGIONS, STATE_GROUPS, T, count, country_name, day, long_date, month, num, parts, word, WEEKDAYS

e = lambda s: escape(str(s), True)
GAP_GROUPS = ("affected_community", "civil_society", "academia", "international_org")
LANG_NAMES = {
    "de": dict(ar="Arabisch", bn="Bengalisch", cs="Tschechisch", da="Dänisch", de="Deutsch", el="Griechisch", en="Englisch", es="Spanisch", fa="Persisch", fi="Finnisch", fr="Französisch", he="Hebräisch", hi="Hindi", hu="Ungarisch", id="Indonesisch", it="Italienisch", ja="Japanisch", ko="Koreanisch", nl="Niederländisch", no="Norwegisch", pl="Polnisch", pt="Portugiesisch", ro="Rumänisch", ru="Russisch", sv="Schwedisch", sw="Suaheli", th="Thai", tr="Türkisch", uk="Ukrainisch", ur="Urdu", vi="Vietnamesisch", zh="Chinesisch"),
    "en": dict(ar="Arabic", bn="Bengali", cs="Czech", da="Danish", de="German", el="Greek", en="English", es="Spanish", fa="Persian", fi="Finnish", fr="French", he="Hebrew", hi="Hindi", hu="Hungarian", id="Indonesian", it="Italian", ja="Japanese", ko="Korean", nl="Dutch", no="Norwegian", pl="Polish", pt="Portuguese", ro="Romanian", ru="Russian", sv="Swedish", sw="Swahili", th="Thai", tr="Turkish", uk="Ukrainian", ur="Urdu", vi="Vietnamese", zh="Chinese"),
}


# "Six Gulf states" als Rolle: Die Zahl stammt aus der Akteursliste und ist nie geprüft worden.
COUNTED = re.compile(r"\b(\d+|two|three|four|five|six|seven|eight|nine|ten|twelve|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|zwölf)\b(?!\.)", re.I)


def tells(h):
    """Sagt die Rolle mehr als der Name? "Generalstab (Generalstab der Ukraine)" nicht."""
    stems = lambda t: {w[:6] for w in re.findall(r"\w{4,}", t.casefold())}
    a, b = stems(h["name"]), stems(h["role"])
    return bool(b) and not COUNTED.search(h["role"]) and len(h["role"]) <= 60 and not (b <= a or a and a <= b)


def pct(a, b):
    return round(100 * a / b) if b else 0


def shell(ctx, *, title, desc, path, body, nav="", script="", alt=True):
    """Rahmen jeder Seite. `path` ist der Pfad innerhalb der Sprache, z. B. reports/x.html."""
    lang, t = ctx.lang, T[ctx.lang]
    other = "en" if lang == "de" else "de"
    here, there = ctx.url(path), ctx.url(path, other)
    home, arch = ctx.url(""), ctx.url("archive.html")
    cur = lambda k: ' aria-current="page"' if nav == k else ""
    site = ctx.site_url
    alts = f'<link rel="alternate" hreflang="{lang}" href="{site}{here}"><link rel="alternate" hreflang="{other}" href="{site}{there}">' if alt else ""
    robots = '<meta name="robots" content="noindex">' if ctx.preview else ""
    beta = f'<div class="beta"><div class="w"><span>{t["beta_note"]}</span><a href="{ctx.old_home}">{t["beta_link"]}</a></div></div>' if ctx.preview else ""
    tr = f"<p>{t['foot_tr']}</p>" if t["foot_tr"] else ""
    return f'''<!DOCTYPE html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc)}">{robots}
<link rel="canonical" href="{site}{here}">{alts}
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{site}{here}"><meta property="og:type" content="website"><meta property="og:site_name" content="Independent Wire">
<link rel="stylesheet" href="{ctx.asset("site.css")}"></head><body>{draw.DEFS}
{beta}<header><div class="w"><a class="logo" href="{home}">Independent Wire</a><nav aria-label="{t["menu"]}"><a href="{home}"{cur("start")}>{t["start"]}</a><a href="{arch}"{cur("archive")}>{t["archive"]}</a><a href="{there if alt else ctx.url("", other)}" hreflang="{other}" lang="{other}">{other.upper()}</a></nav></div></header>
{body}
<footer><div class="w"><p>{t["foot1"]}</p><p>{t["foot2"]}</p>{tr}<nav aria-label="{t["more_pages"]}"><a href="/about.html">{t["about"]}</a><a href="/impressum.html">{t["imprint"]}</a><a href="/privacy.html">{t["privacy"]}</a></nav></div></footer>
{script}</body></html>
'''


# ---------------------------------------------------------------- Grafiken

def unit_words(a, lang):
    v = a["value"]
    s = num(int(v), lang) if float(v).is_integer() else str(v).replace(".", "," if lang == "de" else ".")
    u = a["unit_word"] or ""
    return f"{s} {u}".strip() if u != "%" else (f"{s} %" if lang == "de" else f"{s}%")


def who_says(a):
    return f'<span class="by">{e(a["held_by"])}</span>'


def graphic(d, lang):
    """Ein Streitpunkt als Bild. Die Form steht in model.form."""
    t, f = T[lang], form(d)
    if f == "strokes":
        vals = [a for a in d["answers"] if a["value"] is not None]
        per = draw.stroke_unit(max(a["value"] for a in vals))
        out = ""
        for i, a in enumerate(vals):
            n = max(1, round(a["value"] / per)) if a["value"] else 0
            cap = t["per1"] if per == 1 else t["perN"].format(n=num(per, lang))
            out += f'<div class="side-a"><b>{e(a["label"])}</b>{who_says(a)}{draw.strokes(n, i == 0, unit_words(a, lang)) if n else ""}<span class="cap">{e(unit_words(a, lang))}. {cap}</span></div>'
        rest = [a for a in d["answers"] if a["value"] is None]
        out += "".join(f'<div class="side-a rest"><b>{e(a["label"])}</b>{who_says(a)}</div>' for a in rest)
        return f'<div class="g-strokes">{out}</div>'
    if f == "ladder":
        vals = sorted((a for a in d["answers"] if a["value"] is not None), key=lambda a: a["value"])
        top = max(a["value"] for a in vals)
        rows = "".join(
            f'<li><div class="bar" style="width:{max(1.5, 100 * a["value"] / top):.1f}%">{draw.pattern(0)}</div><b>{e(unit_words(a, lang))}</b><span class="by">{e(a["held_by"])}</span></li>'
            for a in vals)
        rest = "".join(f'<li><b>{e(a["label"])}</b>{who_says(a)}</li>' for a in d["answers"] if a["value"] is None)
        return f'<ol class="g-ladder">{rows}{rest}</ol>'
    if f == "clash":
        a, b = d["answers"]
        return f'<div class="clash"><b>{e(a["label"])}</b>{who_says(a)}{draw.clash()}<b>{e(b["label"])}</b>{who_says(b)}</div>'
    return '<ul class="ans">' + "".join(
        f'<li><div class="pt">{draw.pattern(i)}</div><div><b>{e(a["label"])}</b>{who_says(a)}</div></li>' for i, a in enumerate(d["answers"])
    ) + "</ul>"


def voices_line(d, lang):
    c, t = d["counts"], T[lang]
    return t["voices_h"].format(k=c["state"], n=c["voices"]), draw.squares(
        c["voices"], 20, c["state"], t["voices_aria"].format(k=c["state"], n=c["voices"]))


def lead_picture(d, lang):
    """Hauptgrafik: der wichtigste Streit zur Sache, sonst wer spricht und wer fehlt."""
    top = next((x for x in d["disputes"] if x["kind"] != "assessment"), None)
    if top:
        return f'<p class="q">{e(top["question"])}</p>{graphic(top, lang)}'
    if not d["counts"]["voices"]:
        return ""
    head, pic = voices_line(d, lang)
    names = [m["short_name"] for m in d["missing"] or [] if m["state"] == "absent"]
    miss = "".join(f'<li class="hole">{e(x)}</li>' for x in names[:4])
    if len(names) > 4:
        miss += f'<li>{T[lang]["and_more"].format(n=len(names) - 4)}</li>'
    return f'<div class="g-voices"><p class="q">{e(head)}</p>{pic}{f"<ul>{miss}</ul>" if miss else ""}</div>'


def meta_line(d, lang):
    return f'{count(d["counts"]["sources"], "sources", lang)}, {count(d["counts"]["languages"], "languages", lang)}'


# ---------------------------------------------------------------- Dossier

def dossier(ctx, d, chain, theme):
    lang, t, c = ctx.lang, T[ctx.lang], d["counts"]
    s = {k: draw.sign(k) for k in "kro"}
    para = " ".join(e(x["text"]) for x in d["summary"])
    said = list(dict.fromkeys(o for x in d["summary"] for o in x["outlets"]))
    what = f'<p class="what"><b>{t["what"]}</b>{para}{src(said)}</p>' if para else ""
    sub = f'<p class="sub">{e(d["sub"])}</p>' if d["sub"] else ""

    facts = "".join(
        "<li>" + e(f["statement"]) + (f' <span class="by">({e(t["said_by"].format(x=f["stated_by"]))})</span>' if f["stated_by"] else "")
        + src(f["outlets"], t["read_by"].format(n=count(len(f["outlets"]), "media", lang)) + ": ") + "</li>" for f in d["facts"])
    jump = [("reported", "k", bool(facts)), ("disputed", "r", bool(d["disputes"])), ("missing", "o", d["missing"] is not None)]
    jump_html = "".join(f'<a href="#{k}">{s[g]}{t[k]}</a>' for k, g, on in jump if on)
    jump_nav = f'<nav class="jump" aria-label="{t["sections"]}"><div class="w">{jump_html}</div></nav>' if facts and d["disputes"] else ""
    rep = f'<section id="reported"><h2>{s["k"]}{t["reported_h"]}</h2><ul class="facts">{facts}</ul></section>' if facts else ""

    # Der erste Streit steht schon oben; unten folgen alle weiteren und die vollen Antworten.
    dis = ""
    if d["disputes"]:
        fact_like = any(x["kind"] != "assessment" for x in d["disputes"])
        blocks = "".join(f'<div class="disp"><h3>{e(x["question"])}</h3>{graphic(x, lang) if i or not fact_like else ""}{answers(x)}</div>' for i, x in enumerate(d["disputes"]))
        dis = f'<section id="disputed"><h2>{s["r"]}{t["disputed_h"] if fact_like else t["assess_h"]}</h2><div class="cols">{blocks}</div></section>'

    def row(p):
        line = f'<span class="t"><span>{e(p["short_name"])}</span><b>{p["sources"]}</b></span>{draw.ticks(p["sources"])}'
        who = [e(h["name"]) + (f" ({e(h['role'])})" if tells(h) else "") for h in p["holders"]]
        if not who:
            return f'<div class="flat">{line}</div>'  # Niemand geprüft oder niemand übrig: nichts zum Aufklappen.
        rest = f' {t["and_more"].format(n=len(who) - HOLDERS)}' if len(who) > HOLDERS else ""
        return f'<details><summary>{line}</summary><p>{t["held_by"]} {", ".join(who[:HOLDERS])}{rest}</p></details>'

    pos, P = "", d["positions"]
    if P:
        more = P[5:] if len(P) > 6 else []
        head = t["pos_h"][0] if len(P) == 1 else t["pos_h"][1].format(n=word(len(P), lang, True))
        rest = f'<details class="more"><summary>{t["pos_more"][0] if len(more) == 1 else t["pos_more"][1].format(n=len(more))}</summary>{"".join(map(row, more))}</details>' if more else ""
        pos = f'<section class="side"><div><h2>{head}</h2><p class="cap">{t["pos_cap"][d["positions_checked"]]}{" " + t["pos_tap"] if any(p["holders"] for p in P) else ""}</p></div><div class="pos">{"".join(map(row, P[:5] if more else P))}{rest}</div></section>'

    voi = ""
    if c["voices"]:
        head, pic = voices_line(d, lang)
        if not any(x["kind"] != "assessment" for x in d["disputes"]):
            pic = ""  # steht schon oben
        tab = "".join(f'<li{" class=k" if g in STATE_GROUPS else ""}><span>{GROUPS[lang][g]}</span><span>{n}</span></li>'
                      for g, n in sorted(c["groups"].items(), key=lambda z: (z[0] not in STATE_GROUPS, -z[1])) if n)
        voi = f'<section class="side"><h2>{head}</h2><div>{pic}<ul class="tab">{tab}</ul></div></section>'

    oq, cq = t["open_quote"], t["close_quote"]
    miss = "".join(f'<li><div aria-hidden="true"><s>{oq}</s><i></i><i></i><i></i><s>{cq}</s></div><p>{e(m["short_name"])}</p></li>' for m in d["missing"] or [])
    miss = f'<ul class="miss">{miss}</ul>' if miss else f'<p>{t["miss_none"]}</p>'
    mis = f'<section class="band" id="missing"><div class="w"><h2>{s["o"]}{t["miss_h"]}</h2>{miss}</div></section>' if d["missing"] is not None else ""

    regs = land.counts(d)
    unknown = sum(x["region"] is None for x in d["sources"])
    zero = sum(not n for n in regs.values())
    rh = t["reg_h0"] if not zero or unknown else t["reg_h"][0] if zero == 1 else t["reg_h"][1].format(n=word(zero, lang))
    rl = "".join(f'<li{"" if n else " class=z"}><span>{REGIONS[lang][k]}</span>{draw.bars(n) if n else "<i class=hole></i>"}<b>{n}</b></li>' for k, n in sorted(regs.items(), key=lambda z: -z[1]))
    if unknown:
        rl += f'<li><span>{t["unknown_country"]}</span>{draw.bars(unknown)}<b>{unknown}</b></li>'
    # Balken nur noch, wenn sich die Landschaft nicht zeichnen lässt
    pic = "".join(land.get(regs, size, lang) for size in ("narrow", "wide"))
    if pic and unknown:
        pic += f'<p class="cap">{t["unknown_country"]}: {unknown}</p>'
    reg = f'<section><h2>{rh}</h2><p class="cap">{t["reg_note"]}</p>{pic}</section>' if pic else f'<section><h2>{rh}</h2><ul class="reg">{rl}</ul></section>'

    cha = ""
    if theme:
        items = "".join(f'<li><b>{day(x["date"], lang)}</b><div>{link(ctx, x) if x["id"] != d["id"] else e(x["headline"])}<span class="src">{count(x["n"], "sources", lang)}</span></div></li>' for x in chain)
        also = f' <span class="src">{t["also"].format(name=theme_link(ctx, d["also"]))}</span>' if d["also"] else ""
        full = f'<p class="full-link"><a href="{ctx.theme_url(theme)}">{t["chain_link"].format(name=e(ctx.reg.name(theme, lang)))}</a>{also}</p>'
        if len(chain) > 1:
            cha = f'<section class="side"><h2>{t["chain_h"]}</h2><div><ol class="chain">{items}</ol>{full}</div></section>'
        elif also:
            cha = f'<section class="side"><h2>{t["chain_h"]}</h2><p class="full-link">{also}</p></section>'

    ln = LANG_NAMES[lang]
    ss = "".join(f'<li><a href="{e(x["url"])}" rel="noopener">{e(x["title"] or x["outlet"])}</a><span class="src">{e(x["outlet"])}{", " + e(country_name(x["country"], lang)) if x["country"] else ""}{", " + e(ln.get(x["lang"], x["lang"])) if x["lang"] else ""}</span></li>'
                 for x in sorted(d["sources"], key=lambda x: x["outlet"].lower()) if x["url"].startswith(("http://", "https://")))
    aa = "".join(f'<li>{e(a["name"])}<span class="src">{e(", ".join(x for x in ("" if COUNTED.search(a["role"]) else a["role"], GROUPS[lang].get(a["type"], "")) if x))}</span></li>'
                 for a in sorted(d["actors"], key=lambda a: a["name"]))
    deep = (f'<section class="deep"><h2>{t["deep_h"]}</h2><details id="sources"><summary><b>{t["deep_src"]}</b><span>{t["deep_from"].format(a=c["sources"], b=t["from_media"][c["outlets"] != 1].format(n=c["outlets"]))}</span></summary><ul>{ss}</ul></details>'
            f'<details id="actors"><summary><b>{t["deep_act"]}</b><span>{c["actors"]}</span></summary><ul>{aa}</ul></details>'
            + (f'<a href="{ctx.old_url(d["id"])}"><b>{t["deep_old"]}</b></a>' if ctx.preview else "") + "</section>")

    body = f'''<main><section class="top w"><h1 class="big">{e(d["headline"])}</h1>{sub}<p class="cap">{long_date(d["date"], lang)}. {meta_line(d, lang)}.</p>
<div class="hero">{lead_picture(d, lang)}</div>{what}</section>
{jump_nav}
<div class="w">{rep}{dis}{pos}{voi}</div>{mis}<div class="w">{reg}{cha}{deep}</div></main>'''
    return shell(ctx, title=f'{d["headline"]} | Independent Wire', desc=(d["summary"][0]["text"] if d["summary"] else d["headline"])[:300], path=f'reports/{d["id"]}.html', body=body,
                 script=f'<script src="{ctx.asset("landscape.js")}" defer></script>')


def answers(x):
    """Die vollen Antworten mit Quellen. Bei der Leiter stehen Wert und Medium schon in der Grafik."""
    if form(x) == "ladder":
        return ""
    return '<ul class="full">' + "".join(f'<li>{e(a["answer"])} <span class="by">{e(a["held_by"])}</span>{src(a["outlets"])}</li>' for a in x["answers"]) + "</ul>"


def src(outlets, before=""):
    if not outlets:
        return ""
    more = f" +{len(outlets) - 6}" if len(outlets) > 6 else ""
    return f'<span class="src">{e(before)}{e(", ".join(outlets[:6]))}{more}</span>'


def link(ctx, row, cls=""):
    return f'<a href="{ctx.report_url(row["id"])}">{e(row["headline"])}</a>'


def theme_link(ctx, tid):
    return f'<a href="{ctx.theme_url(tid)}">{e(ctx.reg.name(tid, ctx.lang))}</a>'


# ---------------------------------------------------------------- Startseite

def start(ctx, days, rows, grid, stats):
    """`days`: Datum -> Dossiers (neu gebaut); `rows`: Archivzeilen, neueste zuerst."""
    lang, t = ctx.lang, T[ctx.lang]
    dates = sorted({r["date"] for r in rows}, reverse=True)
    today, by_day = dates[0], {}
    for r in rows:
        by_day.setdefault(r["date"], []).append(r)
    cards = []
    for i, r in enumerate(by_day[today]):
        d = days[r["id"]]
        tag = "h1" if not i else "h2"
        summ = f'<p class="tease">{e(d["summary"][0]["text"])}</p>' if d["summary"] else ""
        cards.append(f'<section><{tag} class="{"big" if not i else ""}"><a href="{ctx.report_url(r["id"])}">{e(d["headline"])}</a></{tag}>{summ}<div class="hero">{lead_picture(d, lang)}</div>'
                     f'<div class="go"><span class="id">{land.get(land.counts(d), "mark", lang)}<span>{meta_line(d, lang)}</span></span><a href="{ctx.report_url(r["id"])}" aria-hidden="true" tabindex="-1">{t["to_dossier"]}</a></div></section>')
    first, rest = cards[0], "".join(cards[1:])

    yest = ""
    if len(dates) > 1:
        nxt = gap_days(dates[1], today) == 1
        items = "".join(f'<li>{link(ctx, r)}<span>{count(r["n"], "sources", lang)}</span></li>' for r in by_day[dates[1]])
        yest = f'<section class="side"><h2>{t["yesterday"] if nxt else t["earlier"] + ": " + day(dates[1], lang)}</h2><ul class="yest">{items}</ul></section>'
    week = "".join(f'<div><h3>{WEEKDAYS[lang][weekday(x)]} <span>{day(x, lang)}</span></h3><ul>' + "".join(f"<li>{link(ctx, r)}</li>" for r in by_day[x]) + "</ul></div>" for x in dates[2:7])
    first_month = month(dates[-1], lang).split()[0]
    wk = (f'<section class="wk"><h2>{t["week"]}</h2><div class="wg">{week}</div><div class="go"><span>{t["since"].format(n=count(len(rows), "dossiers", lang), month=first_month)}</span>'
          f'<a href="{ctx.url("archive.html")}">{t["search_archive"]}</a></div></section>') if week else ""

    cols, lines, total = grid
    head = "".join(f'<i class="dn{" h" if i == len(cols) - 1 else ""}">{parts(x)[2]}</i>' for i, x in enumerate(cols))
    span = dict(a=long_date(cols[0], lang, False), b=long_date(cols[-1], lang, False))
    gl = ""
    for tid, vals in lines:
        n, name = sum(vals), ctx.reg.name(tid, lang) if tid else t["single"]
        cells = "".join(f'<i class="on">{v if v > 1 else ""}</i>' if v else "<i></i>" for v in vals)
        gl += (f'<div class="r"><div class="n">{f"<a href={ctx.theme_url(tid)}>{e(name)}</a>" if tid else e(name)}<span>{count(n, "dossiers", lang)}</span></div>'
               f'<div class="g" role="img" aria-label="{e(t["running_aria"].format(name=name, n=count(n, "dossiers", lang), **span))}">{cells}</div></div>')
    run = (f'<section><h2>{t["running"].format(n=count(total, "dossiers", lang))}</h2><p class="cap">{t["running_cap"]}</p>'
           f'<div class="fad"><div class="r head"><div></div><div class="g" aria-hidden="true">{head}</div></div>{gl}</div></section>')

    mon = ""
    if stats["voices"]:
        ps, pa = pct(stats["state"], stats["voices"]), pct(stats["affected"], stats["voices"])
        sq = lambda k: draw.squares(100, 25, k, t["squares"].format(n=100, k=k))
        mon = f'''<section class="month"><h2>{t["month_h"]}</h2><div class="cols"><div><h3>{t["month_state"].format(p=ps)}</h3>{sq(ps)}<h3>{t["month_aff"].format(p=pa)}</h3>{sq(pa)}</div>
<div><h3>{t["month_afr"].format(a=num(stats["africa"], lang), b=num(stats["sources"], lang))}</h3>{draw.dots(stats["sources"], stats["africa"], t["month_afr"].format(a=stats["africa"], b=stats["sources"]))}
<p class="cap">{t["month_cap"].format(n=count(stats["dossiers"], "dossiers", lang), b=long_date(today, lang, False))}</p></div></div></section>'''
    s = {k: draw.sign(k) for k in "kro"}
    body = f'''<div class="date"><div class="w"><span>{long_date(today, lang)}</span><span>{count(len(by_day[today]), "dossiers", lang)}</span></div></div>
<main class="w"><p class="lead">{t["lead"].format(**s)}</p>{first}{f'<div class="cols">{rest}</div>' if rest else ""}{yest}{wk}{run}{mon}</main>'''
    return shell(ctx, title="Independent Wire", desc=t["foot1"], path="", body=body, nav="start")


def weekday(date):
    import datetime
    return datetime.date.fromisoformat(date).weekday()


def gap_days(a, b):
    import datetime
    return (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days


# ---------------------------------------------------------------- Themenseite

def theme_page(ctx, tid, episodes, total, since, also_ids):
    """`episodes`: bis zu sieben neueste Folgen mit Zählung, neueste zuerst."""
    lang, t = ctx.lang, T[ctx.lang]
    name, n = ctx.reg.name(tid, lang), len(episodes)
    a, b = episodes[-1]["date"], episodes[0]["date"]
    noun = {"de": ("Folge", "Folgen"), "en": ("episode", "episodes")}[lang]
    span = t["theme_one"].format(a=long_date(b, lang)) if n == 1 else t["theme_span"].format(n=f"{word(n, lang)} {noun[1]}", a=long_date(a, lang, a[:4] != b[:4]), b=long_date(b, lang))
    allof = f' <a href="{ctx.url("archive.html")}?theme={tid}">{t["theme_all"].format(n=count(total, "dossiers", lang), month=month(since, lang))}</a>' if total > n else ""

    gap = ""
    if n > 1:
        old = episodes[::-1]
        miss = {g: [not x["groups"].get(g) for x in old] for g in GAP_GROUPS}
        ranked = sorted((g for g in GAP_GROUPS if any(miss[g])), key=lambda g: -sum(miss[g]))
        if ranked:
            g, k = ranked[0], sum(miss[ranked[0]])
            head = t["theme_gap_all" if k == n else "theme_gap" if 2 * k >= n else "theme_gap_few"].format(g=GROUPS[lang][g], k={"de": "einer", "en": "one"}[lang] if k == 1 else word(k, lang), n=word(n, lang))
            rows = "".join(
                f'<tr class="lab"><td colspan="{n}">{GROUPS[lang][g]} <span>{t["gap_in"].format(k=sum(miss[g]), n=n)}</span></td></tr><tr>'
                + "".join(f'<td><i class="{"hole" if m else ""}" role="img" aria-label="{e(long_date(x["date"], lang, False))}: {t["gap_yes"] if m else t["gap_no"]}"></i></td>' for m, x in zip(miss[g], old)) + "</tr>"
                for g in ranked)
            th = "".join(f'<th scope="col">{day(x["date"], lang)}</th>' for x in old)
            gap = f'<section><h2>{draw.sign("o")}{head}</h2><table class="gapt"><thead><tr>{th}</tr></thead><tbody>{rows}</tbody></table><p class="cap">{t["theme_gap_cap"]}</p></section>'
        else:
            gap = f'<section><h2>{t["theme_gap_none"]}</h2></section>'
    li = ""
    for x in episodes:
        p = pct(x["state"], x["voices"])
        extra = ". " + t["main_theme"].format(name=e(ctx.reg.name(x["theme"], lang))) if x["id"] in also_ids and x["theme"] else ""
        li += f'<li><b>{day(x["date"], lang)}</b>{link(ctx, x)}{land.get(x["regions"], "mark", lang)}<div>{draw.squares(10, 10, round(p / 10)) if x["voices"] else ""}<span class="src">{t["state_share"].format(p=p) if x["voices"] else ""}{extra}</span></div></li>'
    body = f'''<main class="w"><section class="top"><p class="q">{t["theme_q"]}</p><h1 class="big">{e(name)}</h1><p class="cap">{span}{allof}</p></section>
{gap}<section><h2>{t["theme_hist"]}</h2><p class="cap">{t["theme_hist_cap"]}</p><ol class="folge">{li}</ol></section></main>'''
    return shell(ctx, title=f"{name} | Independent Wire", desc=episodes[0]["headline"], path=f"themes/{ctx.reg.slug(tid)}.html", body=body)


# ---------------------------------------------------------------- Archiv

def archive(ctx):
    t = T[ctx.lang]
    body = f'''<main class="w" id="arch" data-src="{ctx.asset("archive." + ctx.lang + ".json")}"><section class="top"><h1 class="big">{t["archive"]}</h1><noscript><p>{t["nojs"]} <a href="{ctx.old_home}">{t["beta_link"]}</a></p></noscript>
<form class="af" id="af" role="search"><label>{t["search"]}<input type="search" id="aq" autocomplete="off" placeholder="{t["search_ph"]}"></label>
<label>{t["theme"]}<select id="at"></select></label><label>{t["month"]}<select id="am"></select></label><label>{t["from"]}<select id="ac"></select></label></form>
<div class="as"><p id="an" role="status" aria-live="polite"></p><button type="button" id="ax" hidden>{t["reset"]}</button></div></section>
<div id="al"></div><button type="button" class="amore" id="amore" hidden></button></main>'''
    return shell(ctx, title=f'{t["archive"]} | Independent Wire', desc=t["search_archive"], path="archive.html", body=body, nav="archive",
                 script=f'<script src="{ctx.asset("archive.js")}" defer></script>')
