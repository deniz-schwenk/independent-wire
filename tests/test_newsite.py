"""Neue Seite: Zählung, Vertrag, Grafikregel, Bau und Verweise."""
import copy
import hashlib
import json
import re
from pathlib import Path

import pytest

from newsite import build, draw, land, model
from newsite.themes import Register



@pytest.fixture(autouse=True)
def lists(monkeypatch):
    """Die meisten Tests prüfen auch die zwei Listen, die zurzeit abgeschaltet sind."""
    monkeypatch.setattr(model, "LISTS", True)


@pytest.fixture(autouse=True)
def drawer(monkeypatch, tmp_path_factory):
    """Landschaften landen nicht im echten Ablageordner."""
    monkeypatch.setattr(land, "FOLDER", tmp_path_factory.getbasetemp() / "landscape")


def tp(i="tp-2026-12-25-001"):
    return {
        "id": i, "metadata": {"date": i[3:13]},
        "sources": [
            {"id": "src-001", "outlet": "A", "country": "Germany", "language": "de", "url": "https://a.example/1", "title": "Eins"},
            {"id": "src-002", "outlet": "B", "country": "Kenya", "language": "en", "url": "https://b.example/2", "title": "<b>Two</b>"},
            {"id": "src-003", "outlet": "A", "country": "Atlantis", "language": "de", "url": "javascript:alert(1)", "title": "Drei"},
        ],
        "actors": [
            {"id": "actor-001", "name": "Anna", "type": "government", "role": "Minister of Germany", "quotes": [{"evidence_type": "stated"}]},
            {"id": "actor-002", "name": "Ben", "type": "civil_society", "role": "Activist", "quotes": [{"evidence_type": "mentioned"}]},
            {"id": "actor-003", "name": "Cem", "type": "affected_community", "role": "Resident", "quotes": [{"evidence_type": "reported"}]},
        ],
        "perspectives": {
            "position_clusters": [{"id": "pc-001", "position_label": "It is good.", "position_summary": "S", "source_ids": ["src-001", "src-002"], "stated": ["actor-001"], "reported": [], "mentioned": ["actor-002"]}],
            "missing_positions": [
                {"type": "government", "description": "German officials from Germany, on costs"},
                {"type": "civil_society", "description": "Independent monitors, whose data would help"},
                {"type": "affected_community", "description": "Refugees — in camps"},
            ],
        },
        "article": {"headline": "Old headline.", "subheadline": "Sub", "summary": "Old summary.", "body": ""},
    }


def brief():
    a = lambda label, v, s: {"answer": label, "label": label, "held_by": "X", "value": v, "unit": "dead", "source_ids": s}
    return {
        "headline": "New headline", "summary": [{"text": "One.", "source_ids": ["src-001"]}],
        "facts": [{"statement": "Both say so", "stated_by": None, "source_ids": ["src-001", "src-002"]},
                  {"statement": "Same outlet twice", "stated_by": None, "source_ids": ["src-001", "src-003"]}],
        "disputes": [{"question": "Good?", "kind": "assessment", "answers": [a("yes", None, ["src-001"]), a("no", None, ["src-002"])]},
                     {"question": "How many?", "kind": "figure", "answers": [a("9", 9, ["src-001"]), a("20", 20, ["src-002"])]}],
        "position_names": [{"position_id": "pc-001", "short_name": "Good"}],
        "missing_names": [{"index": 1, "short_name": "Monitors"}],
    }


def test_counts_come_from_the_package():
    d = model.build(tp(), tp(), "en", brief(), None, None)
    assert d["counts"]["sources"] == 3 and d["counts"]["outlets"] == 2 and d["counts"]["languages"] == 2
    assert d["counts"]["voices"] == 2, "nur genannt ist keine Stimme"
    assert d["counts"]["state"] == 1 and d["counts"]["groups"]["affected_community"] == 1
    assert [s["region"] for s in d["sources"]] == ["europe_central_asia", "sub_saharan_africa", None]


def test_fact_needs_two_outlets_not_two_urls():
    d = model.build(tp(), tp(), "en", brief(), None, None)
    assert [f["statement"] for f in d["facts"]] == ["Both say so"]


def test_factual_dispute_leads_and_lone_assessments_are_capped():
    d = model.build(tp(), tp(), "en", brief(), None, None)
    assert [x["kind"] for x in d["disputes"]] == ["figure", "assessment"]
    b = brief()
    b["disputes"] = [b["disputes"][0], copy.deepcopy(b["disputes"][0])]
    assert len(model.build(tp(), tp(), "en", b, None, None)["disputes"]) == 1


def test_missing_drops_what_the_actor_list_refutes():
    assert model.build(tp(), tp(), "en", brief(), None, None)["missing"] is None, "ungeprüft sagt die Seite nichts über fehlende Stimmen"
    d = model.build(tp(), tp(), "en", {**brief(), "missing_checked": True}, None, None)
    assert [(m["short_name"], m["state"]) for m in d["missing"]] == [("Monitors", "absent"), ("Refugees", "thin")]


@pytest.mark.parametrize("change", [
    lambda b: b.update(headline="x" * 200), lambda b: b.update(summary=[]),
    lambda b: b["facts"][0].update(source_ids=["src-999"]), lambda b: b["facts"][0].update(source_ids=[]),
    lambda b: b["disputes"][0]["answers"].pop(), lambda b: b["disputes"][1]["answers"][0].update(value="9"),
    lambda b: b["position_names"][0].update(position_id="pc-9"),
])
def test_broken_brief_falls_back_to_the_old_summary(change):
    b = brief()
    change(b)
    d = model.build(tp(), tp(), "en", b, None, None)
    assert not d["has_brief"] and d["headline"] == "Old headline" and d["summary"][0]["text"] == "Old summary." and d["degraded"]


def dispute(kind, *vals, unit="x"):
    return {"kind": kind, "answers": [{"value": v, "unit": unit} for v in vals]}


@pytest.mark.parametrize("d,want", [
    (dispute("account", 346, 100, None), "strokes"), (dispute("figure", 9, 20), "ladder"), (dispute("figure", 9, 10, 16), "ladder"),
    (dispute("account", None, None), "clash"), (dispute("account", None, None, None), "patterns"),
    (dispute("account", 96.6, 90, unit="%"), "ladder"), (dispute("account", 1, 2), "ladder"), (dispute("account", 0, 0), "clash"),
])
def test_form_rule(d, want):
    assert model.form(d) == want


def test_mixed_units_are_not_compared():
    d = dispute("figure", 9, 20)
    d["answers"][1]["unit"] = "injured"
    assert model.form(d) == "clash"


def test_stroke_unit_keeps_at_most_a_thousand_strokes():
    for top in (1, 1000, 1001, 10_000, 10_001, 1_740_000):
        assert top / draw.stroke_unit(top) <= 1000


@pytest.fixture
def world(tmp_path):
    for n, i in enumerate(["tp-2026-12-24-001", "tp-2026-12-25-001", "tp-2026-12-25-002"]):
        p = tmp_path / "output" / i[3:13]
        (p / "de").mkdir(parents=True, exist_ok=True)
        (p / f"{i}.json").write_text(json.dumps(tp(i)))
        (p / "de" / f"{i}.de.json").write_text(json.dumps({"items": [{"path": "article.headline", "final": f"Alte Zeile {n}."}]}))
    (p / "brief").mkdir()
    (p / "brief" / "tp-2026-12-25-001.json").write_text(json.dumps(brief()))
    (p / "brief" / "tp-2026-12-25-001.de.json").write_text(json.dumps({**brief(), "headline": "Neue Zeile <script>"}))
    t = lambda i, s, m=None: {"id": i, "slug": s, "name_en": s, "name_de": s + "-de", "scope": "", "merged_into": m}
    reg = {"themes": [t("th-1", "war"), t("th-2", "talks"), t("th-3", "old", "th-1")],
           "assignments": {"tp-2026-12-24-001": {"theme": "th-3"}, "tp-2026-12-25-001": {"theme": "th-1", "also": "th-2"}}}
    (tmp_path / "themes.json").write_text(json.dumps(reg))
    return tmp_path


def run(world, **k):
    return build.build(world / "output", world / "themes.json", world / "site" / "neu", **k)


def digest(d):
    return {p.relative_to(d).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.rglob("*")) if p.is_file()}


def test_build_is_complete_deterministic_and_escaped(world):
    r = run(world)
    out = world / "site" / "neu"
    first = digest(out)
    assert not r["failed"] and r["dossiers"]["en"]["all"] == 3 and r["dossiers"]["de"]["without_theme"] == 1
    run(world)
    assert digest(out) == first
    page = (out / "de/reports/tp-2026-12-25-001.html").read_text()
    assert "Neue Zeile &lt;script&gt;" in page and "<script>" not in page and "javascript:" not in page and "&lt;b&gt;Two" in page
    assert "fonts.googleapis" not in "".join(p.read_text() for p in out.rglob("*.html"))


def test_merged_theme_keeps_its_dossiers_and_second_theme_is_not_counted(world):
    run(world)
    out = world / "site" / "neu"
    war, talks = (out / "themes/war.html").read_text(), (out / "themes/talks.html").read_text()
    assert war.count("tp-2026-12-2") >= 2 and not (out / "themes/old.html").exists()
    assert "Main story: war" in talks


def test_every_internal_link_exists(world):
    run(world, preview=True, since="2026-12-25")
    out, old = world / "site" / "neu", set()
    for p in out.rglob("*.html"):
        for h in re.findall(r'(?:href|src|data-src)="(/[^"]*)"', p.read_text()):
            h = re.split(r"[?#]", h)[0]
            if not h.startswith("/neu/"):
                old.add(h)
                continue
            f = out / h[5:]
            assert (f / "index.html" if h.endswith("/") else f).exists(), (p, h)
    assert "/reports/tp-2026-12-24-001.html" in old and "/de/reports/tp-2026-12-24-001.html" in old


def test_one_broken_package_does_not_stop_the_rest(world):
    p = world / "output/2026-12-25/tp-2026-12-25-002.json"
    bad = tp("tp-2026-12-25-002")
    bad["actors"][0].pop("name")
    p.write_text(json.dumps(bad))
    r = run(world)
    assert set(r["failed"]) == {"tp-2026-12-25-002.en", "tp-2026-12-25-002.de"} and r["dossiers"]["en"]["all"] == 2


def test_register_rejects_cycles_and_unknown_themes(tmp_path):
    f = tmp_path / "t.json"
    a = {"id": "a", "slug": "a", "merged_into": "b"}
    b = {"id": "b", "slug": "b", "merged_into": "a"}
    f.write_text(json.dumps({"themes": [a, b], "assignments": {"tp-2026-12-25-001": {"theme": "a"}}}))
    with pytest.raises(ValueError):
        Register(f).of("tp-2026-12-25-001")
    f.write_text(json.dumps({"themes": [a, b], "assignments": {"x": {"theme": "c"}}}))
    with pytest.raises(ValueError):
        Register(f)


def test_only_checked_holders_stand_under_a_position():
    p = lambda b: next(x for x in model.build(tp(), tp(), "en", b, b)["positions"] if x["id"] == "pc-001")["holders"]
    b = brief()
    assert p(b) == []
    b["position_names"][0]["not_holders"] = []
    every = p(b)
    b["position_names"][0]["not_holders"] = tp()["perspectives"]["position_clusters"][0]["stated"][:1]
    assert every and len(p(b)) == len(every) - 1


def test_a_role_that_repeats_the_name_is_left_out():
    from newsite.pages import tells
    assert not tells({"name": "Bundesregierung", "role": "Bundesregierung"}) and not tells({"name": "Generalstab der Ukraine", "role": "Generalstab"})
    assert tells({"name": "Kim", "role": "Staatschef"}) and tells({"name": "Anna", "role": "Ministerin"}) and not tells({"name": "Anna", "role": ""})


def test_a_statement_without_a_tier_is_a_voice():
    t = tp()
    t["actors"] += [{"id": f"actor-00{i}", "name": n, "type": "civil_society", "role": "", "quotes": [q]} for i, n, q in (
        (4, "Dora", {"evidence_type": None, "position": "Prices must fall.", "verbatim": None}), (5, "Emil", {"evidence_type": None, "position": None, "verbatim": None}))]
    d = model.build(t, t, "en")
    assert {a["name"] for a in d["actors"] if a["speaks"]} == {"Anna", "Cem", "Dora"} and d["counts"]["groups"]["civil_society"] == 1


def test_a_role_nobody_translated_stays_off_the_german_page():
    t = tp()
    assert not any(a["role"] for a in model.build(t, t, "de")["actors"]) and all(a["role"] for a in model.build(t, t, "en")["actors"])


def test_every_source_is_one_layer_and_a_missing_region_is_a_hole():
    regs = dict.fromkeys(land.REGIONS["en"], 0) | {"europe_central_asia": 6, "south_asia": 2}
    svg = land.get(regs, "mark", "de")
    assert svg.count("<path") == 3 + 6, "drei Stufen Sockel, dann je Quelle eine Schicht"
    assert svg.count("<ellipse") == 5 and "<text" not in svg and 'aria-hidden="true"' in svg
    named = land.get(regs, "narrow", "de")
    assert "S\u00fcdasien" in named and named.count(">0</text>") == 5 and 'aria-label="Europa und Zentralasien 6, S\u00fcdasien 2' in named


def test_landscapes_are_kept_and_a_failed_one_leaves_the_bars(world, monkeypatch):
    regs = dict.fromkeys(land.REGIONS["en"], 0) | {"south_asia": 3}
    land.get(regs, "mark", "en")
    monkeypatch.setattr(land, "_seen", {})
    monkeypatch.setattr(land, "landscape", lambda *a: 1 / 0)
    assert land.warm([(regs, "mark", "en")]) == 0, "liegt schon im Ordner"
    monkeypatch.setattr(land, "FOLDER", world / "leer")
    monkeypatch.setattr(land, "ProcessPoolExecutor", lambda n: __import__("contextlib").nullcontext(type("P", (), {"map": staticmethod(map)})))
    assert not run(world)["failed"]
    assert '<ul class="reg">' in (world / "site/neu/reports/tp-2026-12-25-001.html").read_text()
    assert land.get(dict.fromkeys(regs, 0), "wide", "en") == ""
