"""Kurzfassung, Prüfschritt, Übersetzung und Themenzuordnung ohne Netz."""
import asyncio
import json
import re
from types import SimpleNamespace

import pytest

from newsite import build, model, pages
from newsite.brief import check, file_themes, final, german, holders, llm, material, missing, notes, numbers, run, schemas, write
from src.ollama_backend import assert_schema_supported, schema_errors
@pytest.fixture(autouse=True)
def lists(monkeypatch):
    """Die meisten Tests prüfen auch die zwei Listen, die zurzeit abgeschaltet sind."""
    monkeypatch.setattr(model, "LISTS", True)
    monkeypatch.setattr(run, "NOTES", False)


TEXT = {
    "https://a.example/1": "The ministry said “346 violations” were recorded on Friday. Talks go on in Oslo.",
    "https://b.example/2": "Kyiv counted more than 100 violations by Russian troops. Talks go on in Oslo, officials said.",
}


def tp(i="tp-2026-12-25-001"):
    q = lambda n, p, t="stated", v=None: {"name": n, "role": "official", "type": "government", "position": p, "evidence_type": t, "verbatim_quote": v}
    return {
        "id": i, "metadata": {"title": "Truce", "date": i[3:13], "selection_reason": "r"},
        "sources": [
            {"id": "src-001", "outlet": "A", "country": "Russia", "language": "en", "url": "https://a.example/1", "title": "One", "summary": "S1",
             "actors_quoted": [q("Ministry", "Ukraine broke the truce 346 times", v="346 violations")]},
            {"id": "src-002", "outlet": "B", "country": "Ukraine", "language": "en", "url": "https://b.example/2", "title": "Two", "summary": "S2",
             "actors_quoted": [q("General Staff", "Russia broke the truce more than 100 times")]},
            {"id": "src-003", "outlet": "C", "country": "Kenya", "language": "en", "url": "https://c.example/3", "title": "Three", "summary": "S3", "actors_quoted": []},
        ],
        "actors": [{"id": "actor-001", "name": "Ministry", "type": "government", "role": "Russia", "quotes": [{"evidence_type": "stated"}]},
                   {"id": "actor-002", "name": "General Staff", "type": "military", "role": "Ukraine", "quotes": [{"evidence_type": "stated"}]}],
        "perspectives": {"position_clusters": [{"id": "pc-001", "position_label": "Ukraine broke it", "position_summary": "S", "source_ids": ["src-001"], "stated": ["actor-001"]}],
                         "missing_positions": [{"type": "affected_community", "description": "People in front-line towns, who live with it"}]},
        "article": {"headline": "Old headline.", "subheadline": "", "summary": "Old summary.", "body": ""},
    }


def brief():
    a = lambda t, v, by, s: {"answer": t, "label": t, "value": v, "unit": "violations", "held_by": by, "statement_ids": s}
    return {
        "must_know": [{"line": "Talks between both sides go on in Oslo", "source_ids": ["src-001", "src-002"], "where": "f1"},
                      {"line": "Both sides count violations", "source_ids": ["src-001"], "where": "h"}],
        "facts": [{"statement": "Talks between the two sides go on in Oslo.", "stated_by": None, "source_ids": ["src-001", "src-002"]}],
        "disputes": [{"question": "Who broke the truce, and how often?", "kind": "account",
                      "answers": [a("Ukraine, 346 times", 346, "Ministry", ["q1"]), a("Russia, over 100 times", 100, "General Staff", ["q2"])],
                      "why_not_both": "Each blames the other."}],
        "summary": [{"text": " ".join(["Talks between the two sides go on in Oslo while both of them count violations of the truce,"] * 2), "source_ids": ["src-001", "src-002"]},
                    {"text": "The ministry reports 346 violations by Ukraine; the General Staff in Kyiv says that Russian troops broke the truce more than 100 times on that day.", "source_ids": ["src-001", "src-002"]}],
        "headline": "Both sides count violations of the truce",
        "position_names": [{"position_id": "pc-001", "short_name": "Moscow: Ukraine broke it"}],
        "missing_names": [{"index": 0, "short_name": "People in front-line towns"}],
    }


def mat(**k):
    return material.Material(tp(), TEXT, **k)


GOOD = {"src-001": "Talks go on in Oslo", "src-002": "Talks go on in Oslo, officials said"}


def verdicts(us, **over):
    out = []
    for u in us:
        c = {"unit_id": u["unit_id"], "evidence": [{"source_id": s, "passage": GOOD[s]} for s in u["source_ids"]][:3], "contradicted_by": None,
             "speaker": None, "verdict": "supported", "problem": None, "replacement": None}
        out.append({**c, **over.get(u["unit_id"], {})})
    return {"checks": out}


SAID = {"q1": ("src-001", "346 violations"), "q2": ("src-002", "more than 100 violations by Russian troops")}


def fair(ctx, **over):
    """Prüfung der Streitpunkte: alles hält, außer was `over` je Kennung (d1 oder d1a1) ändert."""
    return {"disputes": [{"id": d["id"], "answers": [
        {"id": a["id"], "passages": [{"source_id": SAID[q][0], "passage": SAID[q][1]} for q in a["statement_ids"] if q in SAID], "refers_to": "The truce.", "said": "S", "gap": None,
         "statement_ids": a["statement_ids"], "status": "holds", "answer": None, "label": None, "held_by": None, **over.get(d["id"] + a["id"], {})}
        for a in d["answers"]], "question": None, "both_true": None, "because": None, "verdict": "dispute", "reason": None, **over.get(d["id"], {})} for d in ctx["disputes"]]}


def silent(ctx, **over):
    return {"missing": [{"id": x["id"], "speakers": [], "said_on_it": None, "verdict": "missing", "short_name": None, **over.get(x["id"], {})} for x in ctx["missing"]],
            "wrong_names": over.get("wrong", [])}


def none_wrong(ctx):
    side = {"speaker": None, "day": None, "span": None, "status": "fact"}
    return {"pieces": [{"key": k, "claims": [{"claim": "It says so", "answers": ["q1"], "passages_say": None, "page": side, "passages": side, "differs": [], "verdict": "match"}], "edit": None} for k in ctx["check"]]}


def all_missing(ctx, **over):
    return {"missing": [{"id": x["id"], "heard": [], "verdict": "missing", "narrower": None, **over.get(x["id"], {})} for x in ctx["missing"]]}


def all_hold(ctx):
    return {"positions": [{"id": p["id"], "limited_to": None, "holders": [{"id": h["id"], "lines": [x["id"] for x in h["says"]], "in_group": True, "latin": None, "why": "Says so.", "holds": True} for h in p["holders"]]} for p in ctx["positions"]]}


def nothing_more(ctx):
    return {"positions": [{"id": p["id"], "statement_ids": []} for p in ctx["positions"]]}


class Fake:
    """Statt des Modells: eine Funktion je Rolle."""
    where, spent = "fake", 0.0

    def __init__(self, **roles):
        self.roles, self.seen, self.by_role = {"dispute_check": fair, "voice_check": silent, "holder_check": all_hold, "sweep": nothing_more, "de_check": lambda ctx: {"changes": []}, "final_again": none_wrong, "de_again": lambda ctx: {"changes": []}, "missing_check": all_missing, "missing_read": all_missing, **roles}, [], {}

    async def ask(self, role, context, check=lambda x: [], addendum="", tag=""):
        self.seen.append((role, context, addendum))
        out = self.roles[role](context)
        assert not schema_errors(out, llm.ROLES[role][1]), schema_errors(out, llm.ROLES[role][1])
        return out, check(out)


def test_schemas_are_checkable_and_examples_fit():
    for s in (role[1] for role in llm.ROLES.values()):
        assert_schema_supported(s)
    for folder, schema in (("brief", schemas.BRIEF), ("check", schemas.CHECK), ("disputes", schemas.DISPUTES), ("voices", schemas.VOICES),
                           ("notes", schemas.NOTES), ("sweep", schemas.SWEEP), ("holders", schemas.HOLDERS), ("final_ask", schemas.ASK), ("final_read", schemas.READ), ("final_compare", schemas.COMPARE), ("final_verify", schemas.VERIFY)):
        t = (llm.PROMPTS / folder / "INSTRUCTIONS.md").read_text("utf-8")
        i = t.index("{", t.index("# OUTPUT FORMAT"))
        assert not schema_errors(json.JSONDecoder().raw_decode(t[i:])[0], schema)


@pytest.mark.parametrize("text,lang,want", [
    ("1,740 drones, 3.5 per cent", "en", [1740, 3.5]), ("1.740 Drohnen, 3,5 Prozent", "de", [1740, 3.5]),
    ("$12 billion", "en", [12e9]), ("12 Milliarden", "de", [12e9]), ("12bn", "en", [12e9]), ("24. Dezember", "de", [24]), ("٣٤٦", "en", [346]),
    ("5 m deep", "en", [5]), ("1 234 567", "en", [1234567]),
])
def test_numbers(text, lang, want):
    assert numbers.numbers(text, lang) == want


@pytest.mark.parametrize("en,de,ok", [
    ("at least 1,500 dead", "mindestens 1.500 Tote", True), ("at least 1,500 dead", "mindestens 15.000 Tote", False),
    ("two of 14 ships", "2 von 14 Schiffen", True), ("on 24 December", "am 24. Dezember", True), ("no figure", "39 Tote", False),
    ("at 9 p.m.", "um 21 Uhr", True), ("1.5 million people", "1,5 Millionen Menschen", True), ("48-hour truce", "48-stündige Waffenruhe", True),
])
def test_number_drift(en, de, ok):
    assert (not german.number_drift(en, de)) == ok


def test_a_clean_brief_has_no_problems():
    assert write.problems(brief(), mat()) == []


def test_problems_name_every_broken_rule():
    b = brief()
    b["facts"][0]["source_ids"] = ["src-001", "src-003"]
    b["disputes"][0]["answers"][0]["value"] = 512
    b["summary"][1]["text"] += " “never said”"
    b["position_names"] = []
    p = "\n".join(write.problems(b, mat()))
    for part in ("facts[0]: needs two", "value 512", "never said", "pc-001"):
        assert part in p


def test_repair_drops_what_stays_broken_but_keeps_the_text():
    b = brief()
    b["facts"][0]["source_ids"] = ["src-001", "src-003"]
    b["disputes"][0]["answers"][0]["value"] = 512
    out, log = write.repair(b, mat())
    assert out["facts"] == [] and out["disputes"][0]["answers"][0]["value"] is None and len(log) == 2


def test_without_snapshot_sources_with_evidence_count_as_read():
    m = material.Material(tp(), None)
    assert m.read == {"src-001": True, "src-002": True, "src-003": False}


def test_passages_match_across_quote_and_space_variants():
    m = mat()
    assert m.contains("src-001", 'The ministry said "346  violations" were recorded')
    assert not m.contains("src-002", "The ministry said")


def test_checker_is_checked():
    m, b = mat(), brief()
    us = check.units(b, m)
    fake = verdicts(us, s1={"evidence": [{"source_id": "src-001", "passage": "a passage that nobody wrote"}]}, f1={"evidence": [{"source_id": "src-001", "passage": GOOD["src-001"]}]})["checks"]
    ok, void = check.judge(us, [c for c in fake if c["unit_id"] != "s2"], m)
    assert set(void) == {"s1", "f1", "s2"} and set(ok) == {"h"}


def test_passage_from_another_source_counts_and_joins_the_sources():
    m, b = mat(), brief()
    b["summary"][0]["source_ids"] = ["src-001"]
    us = check.units(b, m)
    ok, void = check.judge(us, verdicts(us, s1={"evidence": [{"source_id": "src-002", "passage": GOOD["src-002"]}]})["checks"], m)
    assert not void and check.apply(b, us, ok, m)[0]["summary"][0]["source_ids"] == ["src-001", "src-002"]


def test_contradiction_fells_a_fact_but_not_an_attributed_one():
    t = tp()
    t["sources"][2]["actors_quoted"] = [{"name": "X", "role": "", "type": "government", "position": "There are no talks at all", "evidence_type": "stated", "verbatim_quote": None}]
    m = material.Material(t, {**TEXT, "https://c.example/3": "No talks."})
    b = brief()
    for who, want in ((None, "unsupported"), ("Ministry", "supported")):
        b["facts"][0]["stated_by"] = who
        us = check.units(b, m)
        ok, _ = check.judge(us, verdicts(us, f1={"contradicted_by": {"source_id": "src-003", "passage": "There are no talks at all"}})["checks"], m)
        assert ok["f1"]["verdict"] == want


def test_wrong_speaker_is_corrected_not_removed():
    m, b = mat(), brief()
    us = check.units(b, m)
    ok, _ = check.judge(us, verdicts(us, f1={"verdict": "attribution_dropped", "problem": "p", "speaker": "General Staff"})["checks"], m)
    out, rows = check.apply(b, us, ok, m)
    assert out["facts"][0]["stated_by"] == "General Staff" and out["facts"][0]["statement"] == b["facts"][0]["statement"] and rows[0]["speaker"]


def test_replacement_is_used_then_checked_once_more():
    seen = []

    def checker(ctx):
        seen.append(([u["unit_id"] for u in ctx["units"]], ctx.get("corrections")))
        first = {"h": {"verdict": "scope_shift", "problem": "p", "replacement": "Both sides report violations of the truce."}}
        return verdicts(ctx["units"], **({} if ctx.get("corrections") else first))

    b, rows, n = asyncio.run(check.check(Fake(brief_check=checker), brief(), mat()))
    assert b["headline"] == "Both sides report violations of the truce" and n == 9 and len(rows) == 1
    # Die Nachprüfung sieht auch den Satz, der dasselbe sagt.
    assert seen[1][0] == ["h", "s1"] and seen[1][1][0]["problem"] == "p"


def test_removed_fact_makes_related_lines_be_checked_again():
    seen = []

    def checker(ctx):
        seen.append([u["unit_id"] for u in ctx["units"]])
        return verdicts(ctx["units"], **({} if ctx.get("corrections") else {"f1": {"verdict": "unsupported", "problem": "p"}}))

    b, _, _ = asyncio.run(check.check(Fake(brief_check=checker), brief(), mat()))
    assert b["facts"] == [] and seen[1] == ["s1"]


@pytest.mark.parametrize("over", [
    {"d1": {"both_true": "The count rose during the day.", "because": "count_stages", "verdict": "compatible", "reason": "r"}},
    {"d1": {"verdict": "unfair_question", "reason": "r"}},
    {"d1a2": {"status": "not_said"}}, {"d1a1": {"status": "no_answer"}}, {"d1a1": {"statement_ids": []}},
    {"d1a1": {"passages": [{"source_id": "src-001", "passage": "words that nobody wrote"}]}}, {"d1a2": {"gap": "said nothing of the kind"}},
])
def test_dispute_that_does_not_hold_is_left_out(over):
    b, rows, _ = asyncio.run(check.check(Fake(brief_check=lambda c: verdicts(c["units"]), dispute_check=lambda c: fair(c, **over)), brief(), mat()))
    assert b["disputes"] == [] and rows and b["headline"]


def test_unchecked_disputes_do_not_reach_the_page():
    def broken(ctx):
        raise llm.Failed("x")
    b, _, _ = asyncio.run(check.check(Fake(brief_check=lambda c: verdicts(c["units"]), dispute_check=broken, voice_check=broken), brief(), mat()))
    assert b["disputes"] == [] and len(b["missing_names"]) == 1


def test_corrected_answer_gets_a_short_caption():
    m, b = mat(), brief()
    new = "Implicitly blamed Iran; ordered a commission to Tehran to determine causes"
    got = fair(check.dispute_input(b, m), d1a1={"answer": new, "label": None, "held_by": "Iraqi prime minister"})
    kept, rows = check.apply_disputes(b, {d["id"]: d for d in got["disputes"]}, m)
    a = kept[0]["answers"][0]
    assert a["answer"] == new and a["label"] == "Implicitly blamed Iran" and a["held_by"] == "Iraqi prime minister" and len(rows) == 1


def test_question_can_be_fitted_and_captions_do_not_break_off():
    m, b = mat(), brief()
    q = "Does each side break the truce?"
    long = "No: the strikes hit military, energy, transport and port infrastructure"
    got = fair(check.dispute_input(b, m), d1={"question": q}, d1a1={"answer": long, "label": "No, military sites"}, d1a2={"answer": long})
    kept, _ = check.apply_disputes(b, {d["id"]: d for d in got["disputes"]}, m)
    assert kept[0]["question"] == q and [a["label"] for a in kept[0]["answers"]] == ["No, military sites", "No"]


def test_text_and_disputes_learn_from_each_other():
    seen, texts = [], []

    def disputes(ctx):
        seen.append(ctx.get("corrections"))
        return fair(ctx, d1a1={"status": "not_said", "said": "It only counted 346 violations by Ukraine"})

    def text(ctx):
        texts.append(([u["unit_id"] for u in ctx["units"]], ctx.get("corrections")))
        return verdicts(ctx["units"], **({} if ctx.get("corrections") else {"f1": {"verdict": "unsupported", "problem": "p"}}))

    b = brief()
    b["disputes"][0]["answers"][0]["answer"] = "Ukraine, with 346 violations of the truce, the ministry reports"
    b, _, _ = asyncio.run(check.check(Fake(brief_check=text, dispute_check=disputes), b, mat()))
    assert seen[0][0]["problem"] == "p" and b["disputes"] == [] and "s2" in texts[1][0] and len(texts[1][1]) == 3


def test_what_most_sources_report_has_to_be_in_the_brief():
    b = brief()
    b["must_know"][0]["where"] = None
    b["must_know"][1]["where"] = "s3"
    p = write.problems(b, mat())
    assert len(p) == 2 and "most sources" in p[0] and "s3 does not say this" in p[1]


def test_a_contradiction_is_not_called_compatible_without_a_reason():
    m, seen = mat(), []

    class Strict(Fake):
        async def ask(self, role, context, check=lambda x: [], addendum="", tag=""):
            out, left = await super().ask(role, context, check, addendum, tag)
            seen.extend(left)
            return out, left

    asyncio.run(check.check_disputes(Strict(dispute_check=lambda c: fair(c, d1={"verdict": "compatible", "both_true": "One says yes, one says no."})), write.repair(brief(), m)[0], m))
    assert len(seen) == 1 and "the verdict is dispute" in seen[0]


def test_an_organisation_that_speaks_is_a_party_even_if_it_is_a_source():
    t = tp()
    t["sources"][1]["outlet"] = "General Staff"
    assert write.problems(brief(), material.Material(t, TEXT)) == []


def test_wrong_position_name_is_corrected():
    fix = [{"id": "p1", "problem": "The speaker is missing.", "short_name": "Ukraine broke it, says Moscow"}]
    b, rows, _ = asyncio.run(check.check(Fake(brief_check=lambda c: verdicts(c["units"]), voice_check=lambda c: silent(c, wrong=fix)), brief(), mat()))
    assert b["position_names"][0]["short_name"] == "Ukraine broke it, says Moscow" and len(rows) == 1


def test_an_outlet_is_no_party_and_a_mention_is_no_statement():
    t = tp()
    t["sources"][0]["actors_quoted"][0]["evidence_type"] = "mentioned"
    m, b = material.Material(t, TEXT), brief()
    b["disputes"][0]["answers"][1]["held_by"] = "B"
    p = "\n".join(write.problems(b, m))
    assert "B is an outlet" in p and "['q1'] are not statements" in p and write.repair(b, m)[0]["disputes"] == []


def test_text_that_stays_too_long_loses_its_last_sentence():
    b = brief()
    b["summary"].append({"text": " ".join(["word"] * 60) + ".", "source_ids": ["src-001"]})
    out, log = write.repair(b, mat())
    assert len(out["summary"]) == 2 and "zu lang" in log[0]


def test_replacement_that_breaks_a_rule_is_refused():
    m, b = mat(), brief()
    u = check.units(b, m)[2]
    c = {"replacement": "The ministry reports “a million” violations.", "verdict": "scope_shift"}
    assert check.usable(u, c, m, b) is None


def test_voice_that_speaks_is_not_missing_on_the_page():
    m = mat()
    say = lambda **k: asyncio.run(check.check(Fake(brief_check=lambda c: verdicts(c["units"]), voice_check=lambda c: silent(c, m1=k)), brief(), m))[0]
    assert say(speakers=["Nobody we know"], said_on_it="x", verdict="present")["not_missing"] == []
    part = say(speakers=["Ministry"], verdict="partly", short_name="Farmers")
    assert part["not_missing"] == [] and part["missing_names"][0]["short_name"] == "Farmers"
    assert say(speakers=["Ministry"], verdict="present")["not_missing"] == []
    b = say(speakers=["Ministry"], said_on_it="It lives there", verdict="present")
    assert b["not_missing"] == [0] and model.build(tp(), tp(), "en", {**b, "missing_checked": True})["missing"] == []


class Agent:
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    async def run(self, context=None, instructions_addendum=None):
        self.calls.append((context, instructions_addendum))
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return SimpleNamespace(structured=a, content=json.dumps(a), cost_usd=0.4, model="m", provider="p", tokens_used=1, duration_seconds=1)


def caller(tmp_path, first, second=(), **k):
    agents = {False: Agent(list(first)), True: Agent(list(second))}
    return llm.Caller("openrouter", log_file=tmp_path / "calls.jsonl", make=lambda role, where, fb, turn=0: agents[fb], **k), agents


THEME_OK = {"assignments": [{"dossier": "tp-2026-12-25-001", "theme": "th-1xx", "also": None, "new_theme": None}]}


def test_caller_sends_the_schema_and_corrects_once(tmp_path):
    c, a = caller(tmp_path, [{"assignments": []}, THEME_OK])
    out, left = asyncio.run(c.ask("themes", {"x": 1}))
    assert out == THEME_OK and not left and "JSON Schema" in a[False].calls[0][1] and a[False].calls[1][0]["problems"]
    assert len((tmp_path / "calls.jsonl").read_text().splitlines()) == 2


def test_caller_falls_back_and_stops_at_the_budget(tmp_path):
    c, a = caller(tmp_path, [RuntimeError("503")], [THEME_OK])
    assert asyncio.run(c.ask("themes", {}))[0] == THEME_OK and len(a[True].calls) == 1
    c, _ = caller(tmp_path, [None, None], [None, None], limit_usd=0.5)
    with pytest.raises(llm.Budget):
        asyncio.run(c.ask("themes", {}))
    c, _ = caller(tmp_path, [None, None], [None, None], limit_usd=9)
    with pytest.raises(llm.Failed):
        asyncio.run(c.ask("themes", {}))


def register():
    t = lambda i, n: {"id": i, "slug": n.lower(), "name_en": n, "name_de": n, "scope": "", "reviewed": True, "merged_into": None, "aliases": []}
    return {"themes": [t("th-1xx", "Truce")], "assignments": {"tp-2026-12-24-001": {"theme": "th-1xx", "also": None}}}


def test_new_theme_gets_its_own_id_and_a_known_name_does_not():
    def answer(ctx):
        n = {"name_en": "Truce", "name_de": "Waffenruhe", "scope": "Alles zur Waffenruhe"}
        return {"assignments": [{"dossier": d["id"], "theme": None, "also": None, "new_theme": n if k == 0 else {**n, "name_en": "Côte d'Ivoire", "name_de": "Elfenbeinküste"}}
                                for k, d in enumerate(ctx["dossiers"])]}
    data = register()
    d = [{"id": f"tp-2026-12-25-00{k}", "headline": "H", "summary": "S"} for k in (1, 2)]
    new = asyncio.run(file_themes.assign(Fake(themes=answer), data, d, {}))
    assert data["assignments"]["tp-2026-12-25-001"]["theme"] == "th-1xx"
    assert [t["slug"] for t in new] == ["cote-d-ivoire"] and new[0]["id"] == "th-2026-12-25-002" and new[0]["reviewed"] is False


@pytest.fixture
def world(tmp_path):
    day = tmp_path / "output/2026-12-25"
    (day / "de").mkdir(parents=True)
    (day / "tp-2026-12-25-001.json").write_text(json.dumps(tp()))
    (day / "de/tp-2026-12-25-001.de.json").write_text(json.dumps({"items": [{"path": "article.headline", "final": "Alt"}]}))
    st = day / "_state/run-1"
    st.mkdir(parents=True)
    bus = {"editor_selected_topic": {"id": "tp-2026-12-25-001"}, "hydration_fetch_results": [{"url": u, "status": "success", "extracted_text": t} for u, t in TEXT.items()]}
    (st / "topic_buses.json").write_text(json.dumps([bus]))
    (tmp_path / "themes.json").write_text(json.dumps(register()))
    return tmp_path


def de(ctx):
    return {"items": [{"key": i["key"], "de": i["text"].replace("Both sides", "Beide Seiten")} for i in ctx["items"]]}


def test_a_day_from_package_to_page(world):
    fake = Fake(brief=lambda c: brief(), brief_check=lambda c: verdicts(c["units"]), brief_de=de,
                themes=lambda c: {"assignments": [{"dossier": "tp-2026-12-25-001", "theme": "th-1xx", "also": None, "new_theme": None}]})
    before = {p: p.read_bytes() for p in (world / "output").rglob("*") if p.is_file()}
    go = lambda: asyncio.run(run.day_run(fake, world / "output", "2026-12-25", world / "briefs", world / "state", world / "themes.json"))
    r = go()
    assert r["dossiers"]["tp-2026-12-25-001"]["brief"] == "geschrieben" and "themes_error" not in r
    assert before == {p: p.read_bytes() for p in (world / "output").rglob("*") if p.is_file()}, "die Produktion bleibt unberührt"
    n = len(fake.seen)
    assert go()["dossiers"]["tp-2026-12-25-001"]["brief"] == "vorhanden" and len(fake.seen) == n
    rep = build.build(world / "output", world / "themes.json", world / "site/neu", briefs=world / "briefs")
    assert not rep["failed"] and not rep["degraded"]
    assert "Beide Seiten count violations" in (world / "site/neu/de/reports/tp-2026-12-25-001.html").read_text()


def test_the_day_runs_with_the_last_editor_and_survives_without(world):
    def compare(ctx):
        e = {k: v for k, v in fix("p1", "Moscow blames Ukraine").items() if k != "key"}
        return {"pieces": [{"key": k, "claims": [{"claim": "It says so", "answers": ["q1"], "passages_say": None, "page": SIDE, "passages": SIDE, "differs": [], "verdict": "other_speaker" if k == "p1" else "match"}],
                            "edit": e if k == "p1" else None} for k in ctx["check"]]}

    def broken(ctx):
        raise llm.Failed("final_ask: 503")
    base = dict(brief=lambda c: brief(), brief_check=lambda c: verdicts(c["units"]), brief_de=de, final_read=read_all, final_compare=compare, final_positions=compare, final_verify=yes, final_second=yes)
    for ask, name in ((ask_all, "Moscow blames Ukraine"), (broken, "Moscow: Ukraine broke it")):
        r = asyncio.run(run.day_run(Fake(final_ask=ask, **base), world / "output", "2026-12-25", world / "briefs", world / "state", force=True, last=True))
        got = [json.loads((world / f"briefs/2026-12-25/tp-2026-12-25-001{x}.json").read_text())["position_names"][0]["short_name"] for x in ("", ".de")]
        assert got == [name, name] and "error" not in r["dossiers"]["tp-2026-12-25-001"]
    assert "ausgefallen" in r["dossiers"]["tp-2026-12-25-001"]["final"]


def test_second_draft_gets_the_findings_then_the_brief_is_withheld(world):
    bad = lambda c: verdicts(c["units"], h={"verdict": "unsupported", "problem": "no source says so"})
    fake = Fake(brief=lambda c: brief(), brief_check=bad)
    r = asyncio.run(run.day_run(fake, world / "output", "2026-12-25", world / "briefs", world / "state"))
    assert r["dossiers"]["tp-2026-12-25-001"]["brief"] == "zurückgehalten" and not (world / "briefs/2026-12-25/tp-2026-12-25-001.json").exists()
    drafts = [c for role, c, _ in fake.seen if role == "brief"]
    assert len(drafts) == 2 and drafts[1]["findings"][0]["problem"] == "no source says so"


def test_german_with_a_wrong_number_is_not_published(world):
    wrong = lambda c: {"items": [{"key": i["key"], "de": i["text"].replace("346", "364")} for i in c["items"]]}
    fake = Fake(brief=lambda c: brief(), brief_check=lambda c: verdicts(c["units"]), brief_de=wrong)
    r = asyncio.run(run.day_run(fake, world / "output", "2026-12-25", world / "briefs", world / "state"))
    assert "figures differ" in r["dossiers"]["tp-2026-12-25-001"]["error"]
    assert (world / "briefs/2026-12-25/tp-2026-12-25-001.json").exists() and not (world / "briefs/2026-12-25/tp-2026-12-25-001.de.json").exists()


def test_output_inside_production_is_refused(world):
    with pytest.raises(SystemExit):
        run.main(["--packages", str(world / "output"), "--date", "2026-12-25", "--out", str(world / "output/x")])


def test_model_reads_a_checked_copy():
    b = run.published(write.repair(brief(), mat())[0])
    assert model.build(tp(), tp(), "en", b)["has_brief"] and "statement_ids" not in json.dumps(b)


def test_trial_counts_faults_and_false_alarms(world):
    from newsite.brief import trial

    seed = lambda c: {"faults": [{"type": "scope_shift", "unit_id": "h", "text": "Everybody counts violations of the truce"}],
                      "false_dispute": {"question": "Do talks go on or not?", "answers": [{"answer": "Yes", "held_by": "Ministry", "statement_ids": ["q1"]},
                                                                                         {"answer": "In Oslo", "held_by": "General Staff", "statement_ids": ["q2"]}],
                                        "why_both_true": "Talks go on, and they do so in Oslo."}}

    def checker(c):
        wrong = {u["unit_id"]: {"verdict": "scope_shift", "problem": "p"} for u in c["units"] if u["text"].startswith("Everybody")}
        return verdicts(c["units"], **wrong)

    s = asyncio.run(trial.trial(Fake(brief=lambda c: brief(), brief_check=checker, brief_check_max=checker, seed=seed), world / "output", ["tp-2026-12-25-001"], 2, world / "trial", ["max"]))
    c = s["checker"]["max"]
    assert s["with_brief"] == 2 and c["faults_found"] == "1/1" and c["false_alarms"] == "0/3" and not s["errors"]
    assert s["checker"]["dispute"]["faults_found"] == "0/1" and s["checker"]["dispute"]["false_alarms"] == "0/1"


def test_german_uses_one_spelling_for_kyiv():
    from newsite.brief import german
    pairs = german._glossary(mat(), {}, "Kyiv says the IRGC is involved")
    assert {"en": "Kyiv", "de": "Kiew"} in pairs and {"en": "IRGC", "de": "Revolutionsgarde"} in pairs
    assert not [p for p in pairs if p["en"] == "POW"]


def test_a_correction_may_not_name_a_paper_or_bring_in_new_words():
    m, b = mat(), brief()
    got = fair(check.dispute_input(b, m), d1a1={"held_by": "News reports (NYT and RFI)"})
    assert check.apply_disputes(b, {d["id"]: d for d in got["disputes"]}, m)[0][0]["answers"][0]["held_by"] == "Ministry"
    fix = [{"id": "p1", "problem": "It is too short.", "short_name": "Moscow: responding to provocations"}]
    names, rows = asyncio.run(check.check_names(Fake(voice_check=lambda c: silent(c, wrong=fix)), b, m))
    assert names["position_names"] == b["position_names"] and not rows


def test_counts_put_the_stages_of_a_toll_side_by_side():
    t = tp()
    m = material.Material(t, {
        "https://a.example/1": "At least 16 people were killed in Kyiv. The mayor spoke. Police arrested 45 men.",
        "https://b.example/2": "Bei den Angriffen wurden mindestens 20 Menschen getötet. In 2024 a treaty was signed.",
        "https://c.example/3": "В результате удара погибли 19 человек."})
    got = {(c["source_id"], c["what"]) for c in m.counts()}
    assert got == {("src-001", "dead"), ("src-001", "arrested"), ("src-002", "dead"), ("src-003", "dead")}
    assert m.brief_input()["counts"] == m.counts()


def test_one_figure_against_none_is_a_dispute_about_facts():
    b = brief()
    b["disputes"][0]["kind"] = "figure"
    b["disputes"][0]["answers"][1].update(value=None, unit=None)
    assert write.repair(b, mat())[0]["disputes"][0]["kind"] == "account"


def test_a_voice_only_others_report_does_not_refute_a_gap():
    t = tp()
    t["sources"][0]["actors_quoted"][0].update(evidence_type="reported", verbatim_quote=None)
    fake = Fake(voice_check=silent)
    asyncio.run(check.check_names(fake, brief(), material.Material(t, TEXT)))
    assert [s["name"] for s in fake.seen[0][1]["speakers"]] == ["General Staff"]


def test_a_higher_count_becomes_a_hint():
    m = material.Material(tp(), {"https://a.example/1": "At least 14 people were killed.", "https://b.example/2": "The death toll rose to 20 people killed.", "https://c.example/3": "In 1998 a quake killed 5000 people."})
    u = [{"unit_id": "s1", "kind": "summary_sentence", "text": "The strikes killed at least 14 people.", "source_ids": ["src-001"]}]
    notes = [h["note"] for h in write.hints(u, m) if "counts[]" in h.get("note", "")]
    assert len(notes) == 1 and "20 in src-002" in notes[0] and "5000" not in notes[0]


def test_a_replacement_may_not_drop_more_than_it_explains():
    us = [{"unit_id": "s1", "text": "Russia says it hit only military and infrastructure targets"}]
    c = {"unit_id": "s1", "problem": "Nobody says only.", "replacement": "Russia says it hit military targets"}
    assert "infrastructure" in check.silent_cuts(us, [c])[0]
    assert not check.silent_cuts(us, [{**c, "problem": "No source names infrastructure."}])


def test_ceasefire_counts_are_found_with_verbs_too():
    m = material.Material(tp(), {"https://a.example/1": "Ukraine had violated the ceasefire 3,210 times.", "https://b.example/2": "Ucraina a comis 3.556 de încălcări."})
    assert [(c["what"], c["figure"]) for c in m.counts()] == [("violations", 3210), ("violations", 3556)]


def test_counts_read_thousands_and_keep_room_for_every_kind():
    dead = " ".join(f"{n} people were killed there." for n in range(10, 15))
    t = tp()
    t["sources"] = [{**t["sources"][0], "id": f"src-{i:03d}", "url": f"u{i}", "actors_quoted": []} for i in range(1, 41)]
    texts = {f"u{i}": dead.replace("1", str(i % 9 + 1)) for i in range(1, 40)} | {"u40": "রাশিয়া ১ হাজার ৩০০ বার লঙ্ঘন করেছে। Over 100 violations were logged."}
    got = material.Material(t, texts).counts()
    assert {c["figure"] for c in got if c["what"] == "violations"} == {1300, 100} and sum(c["what"] == "dead" for c in got) == 25


def test_a_headline_does_not_end_on_a_bare_attribution():
    b = brief()
    b["headline"] = "Drones kill teenager; seven regions lack power, ministry"
    assert any("attribution" in p for p in write.problems(b, mat()))
    b["headline"] = "Russian missiles hit Kyiv as truce ends, sides trade blame"
    assert not any("attribution" in p for p in write.problems(b, mat()))
    b["headline"] = "Russian missiles hit Odesa, Kyiv"
    assert not any("attribution" in p for p in write.problems(b, mat()))


def test_two_violation_figures_side_by_side_are_questioned():
    us = [{"unit_id": "s1", "text": "Russia counted 3,556 violations; Ukraine logged 100.", "source_ids": []}, {"unit_id": "s2", "text": "Russia counted 346 violations.", "source_ids": []}]
    assert [h["unit_id"] for h in write.hints(us, mat()) if "same period" in h.get("note", "")] == ["s1"]


def test_dates_times_and_ages_are_not_counts():
    from newsite.brief.counts import undated
    gone = ("killed on 21 December", "killed on December 21, 2026", "a 16-year-old boy killed", "killed at 21:30", "died in 2025", "погибли 21 декабря", "Tote am 3. Januar", "قتل في 21 ديسمبر", "12月21日死亡", "24일 사망", "2026年死亡", "KH-101 missiles broke the truce")
    for t in gone:
        assert not re.search(r"\d", undated(t)), t
    for t, n in (("21 people were killed on 24 December", 21), ("1,300 dead", 1300), ("погибли 14 человек", 14), ("march with 20 injured", 20), ("3.556 Verstöße", 3556), ("2,024 dead", 2024), ("20 marines killed", 20), ("5 may have died", 5), ("killed 1950 civilians", 1950), ("погибла 17 часть", 17)):
        assert re.findall(r"\d[\d.,]*", undated(t))[0].replace(",", "").replace(".", "") == str(n), t
    assert write.hints([{"unit_id": "s1", "text": "346 violations on the first day, 7,383 violations over 48 hours.", "source_ids": []}], mat()) == []


# ---------------------------------------------------------------- Schlussredaktion

def finished():
    """Eine Kurzfassung, wie sie in data/brief liegt."""
    b, _ = write.repair(brief(), mat())
    return {"schema": run.SCHEMA, "id": "tp-2026-12-25-001", **run.published(b)}


def ask_all(ctx):
    return {"questions": [{"keys": [p["key"]], "question": f"What do the articles say on matter {i}?"} for i, p in enumerate(ctx["pieces"][:3])]}


def read_all(ctx):
    assert "pieces" not in ctx and all(set(q) == {"id", "question"} for q in ctx["questions"])
    return {"answers": [{"id": q["id"], "passages": [{"source_id": "src-002", "passage": GOOD["src-002"]}], "answer": "A", "when": None, "differs": None, "found": "clear"} for q in ctx["questions"]]}


def fix(key, after, passage=GOOD["src-002"], severity="severe"):
    return {"key": key, "passages": [{"source_id": "src-002", "passage": passage}], "problem": "The page says it differently.", "severity": severity, "after": after}


SIDE = {"speaker": None, "day": None, "span": None, "status": "fact"}


def yes(ctx, **over):
    return {"verdicts": [{"key": e["key"], "reason": "Checked it.", "verdict": "accept", "after": None, **over.get(e["key"], {})} for e in ctx["edits"]]}


def last_look(edits, answers=None, log=None, **roles):
    todo = {e["key"]: {k: v for k, v in e.items() if k != "key"} for e in edits}

    def compare(ctx):
        return {"pieces": [{"key": k, "claims": [{"claim": "It says so", "answers": ["q1"], "passages_say": None, "page": SIDE, "passages": SIDE, "differs": [], "verdict": "other_time" if k in todo else "match"}], "edit": todo.get(k)} for k in ctx["check"]]}
    f = Fake(**{"final_ask": ask_all, "final_read": read_all, "final_compare": compare, "final_positions": compare, "final_verify": yes, "final_second": yes, "brief_check": lambda ctx: verdicts(ctx["units"]), **roles})
    b, log = asyncio.run(final.edit(f, finished(), mat(), answers, log))
    return b, log, f


def test_the_last_editor_changes_nothing_without_a_finding():
    b, log, f = last_look([])
    assert b == finished() and [r for r, *_ in f.seen] == ["final_ask", "final_read", "final_compare", "final_positions", "final_again", "final_again"]
    checked = [k for r, c, _ in f.seen if r in ("final_compare", "final_positions") for k in c["check"]]
    assert sorted(checked) == sorted(p["key"] for p in final.pieces(finished(), mat()))


def test_the_last_editor_corrects_every_kind_of_piece_and_rechecks_the_text():
    b, log, f = last_look([fix("h", "Talks go on in Oslo as both sides count violations"), fix("p1", "Moscow counts violations"), fix("d1a2.by", "Kyiv's General Staff"), fix("d1a1", "Ukraine broke it")])
    assert b["headline"].startswith("Talks go on") and b["position_names"][0]["short_name"].startswith("Moscow counts")
    a = b["disputes"][0]["answers"]
    assert a[1]["held_by"] == "Kyiv's General Staff" and (a[0]["answer"], a[0]["value"]) == ("Ukraine broke it", None)
    assert b["missing_names"] == finished()["missing_names"] and all(e["applied"] for e in log["edits"])
    units = [c for r, c, _ in f.seen if r == "brief_check"][0]["units"]
    assert [u["unit_id"] for u in units] == ["h"]
    assert model.build(tp(), tp(), "en", b)["positions"][0]["short_name"].startswith("Moscow counts")


def test_the_second_model_can_reject_and_repair_an_edit():
    say = lambda ctx: yes(ctx, **{"p1": {"verdict": "reject"}, "d1a1": {"verdict": "fix", "after": "Ukraine, 346 times"}, "h": {"verdict": "fix", "after": "Both sides count 9,999 violations"}})
    b, log, _ = last_look([fix("p1", "Other name"), fix("d1a1", "Ukraine broke it"), fix("h", "Talks go on in Oslo")], final_verify=say)
    assert b["position_names"] == finished()["position_names"] and b["headline"] == finished()["headline"]
    assert {e["key"]: e["applied"] for e in log["edits"]} == {"p1": False, "d1a1": False, "h": False}  # Die Nachbesserung zu d1a1 gleicht dem alten Text.


@pytest.mark.parametrize("e", [
    fix("h", "Talks go on", passage="Nobody wrote this sentence"), fix("h", None), fix("h", "x" * 200), fix("d1", "Not a question"),
    fix("h", "Both sides count 9,999 violations of the truce"), fix("p1", None),
])
def test_edits_without_proof_or_form_are_refused(e):
    b, log, _ = last_look([e])
    assert b == finished() and log["refused"] and not log["edits"]


def test_a_wrong_claim_needs_an_edit_and_an_edit_a_wrong_claim():
    ps = final.pieces(finished(), mat())
    say = {"s1": ("outdated", None), "h": ("match", {k: v for k, v in fix("h", "Talks go on").items() if k != "key"})}
    f = Fake(final_compare=lambda ctx: {"pieces": [{"key": k, "claims": [{"claim": "It says so", "answers": [], "passages_say": None, "page": SIDE, "passages": SIDE, "differs": [], "verdict": say.get(k, ("match",))[0]}], "edit": say.get(k, (0, None))[1]} for k in ctx["check"]]})
    _, edits, left = asyncio.run(final.compare(f, ps, [], final.groups(ps)[0], mat()))
    assert edits == [] and any(x.startswith("s1: a claim is outdated") for x in left) and any(x.startswith("h: an edit without") for x in left)


def test_an_edit_needs_the_yes_of_both_models():
    b, log, f = last_look([fix("p1", "Other name"), fix("d1a1", "Ukraine broke it")], final_second=lambda ctx: yes(ctx, p1={"verdict": "reject"}))
    assert b["position_names"] == finished()["position_names"] and b["disputes"][0]["answers"][0]["answer"] == "Ukraine broke it"
    assert [[v["ok"] for v in e["votes"]] for e in log["edits"] if e["key"] == "p1"] == [[True, False]]


@pytest.mark.parametrize("page,passages,claim,want", [
    ({}, {"status": "suspected"}, "The US struck the camp", ["status"]), ({"status": "denied"}, {"status": "no_comment"}, "Moscow denies it", ["status"]),
    ({"status": "claimed"}, {"span": "first 12 hours", "status": "claimed"}, "346 violations", ["span"]), ({"status": "claimed"}, {"status": "fact"}, "He says so", []),
    ({}, {"span": "in May"}, "He left the town", []),
])
def test_page_and_passages_are_compared_by_code(page, passages, claim, want):
    c = {"claim": claim, "differs": [], "page": {**SIDE, **page}, "passages": {**SIDE, **passages}}
    assert final.gaps(c) == want and final.gaps({**c, "passages": None}) == []


def test_positions_are_compared_in_small_groups():
    ps = [{"key": k} for k in ["h", "s1", "d1a1"] + [f"p{i}" for i in range(1, 25)]]
    g = final.groups(ps)
    assert [len(x) for x in g] == [3, 10, 10, 4] and [k for x in g for k in x] == [p["key"] for p in ps]


def test_the_checker_sees_what_the_articles_say_about_dropped_words():
    t = {**TEXT, "https://a.example/1": "An Il-20 flew over the Baltic without a flight plan. Another plane, an An-124, crossed the border on Friday. A drone crashed in a field in Poland, the minister confirmed."}
    m = material.Material(tp(), t)
    lost, rest = final.trace("An Il-20 flew over the Baltic Sea with its transponder off.", "An An-124 crossed the border on Friday.", final.lines(m), m)
    assert lost[0]["source_id"] == "src-001" and "Il-20" in lost[0]["text"]
    lost, _ = final.trace("A drone crashing in Poland alarmed NATO.", "A drone alarmed NATO.", final.lines(m), m)
    assert any("confirmed" in x["text"] for x in lost)
    assert final.trace("Talks go on.", "Talks go on in Oslo.", final.lines(m), m)[0] == []


def test_answers_of_an_earlier_run_save_the_reading():
    _, log, _ = last_look([])
    _, again, f = last_look([], answers=log["answers"] + [{**log["answers"][0], "id": "q9", "keys": ["m1"]}])
    assert again["answers"] == log["answers"] and {r for r, *_ in f.seen} == {"final_compare", "final_positions", "final_again"}


def test_a_text_that_no_longer_stands_keeps_the_old_one():
    b, log, _ = last_look([fix("s1", None), fix("p1", "Moscow blames Ukraine")])
    assert b["summary"] == finished()["summary"] and b["position_names"][0]["short_name"] == "Moscow blames Ukraine"
    assert {e["key"]: e["applied"] for e in log["edits"]} == {"s1": False, "p1": True} and log["too_long"] == ["s1"]


def test_a_minor_edit_gives_way_when_the_text_grows_too_long():
    b0 = finished()
    b0["summary"][1]["text"] = " ".join(["Officials in Oslo talk"] * 14)
    long = " ".join(["Talks go on in Oslo"] * 9)
    text, out = final.fitting(b0, [fix("s1", long + " and more of them each day", severity="minor"), fix("s2", b0["summary"][1]["text"] + " now")], mat())
    assert out == ["s1"] and [e["key"] for e in text] == ["s2"]


def test_the_second_round_asks_only_for_what_is_open():
    seen = []

    def say(ctx):
        seen.append(ctx["check"])
        wrong = {"claim": "It says so", "answers": [], "passages_say": None, "page": SIDE, "passages": {**SIDE, "status": "suspected"}, "differs": [], "verdict": "match"}
        return {"pieces": [{"key": k, "claims": [wrong if k == "h" and len(seen) == 1 else {**wrong, "passages": SIDE}], "edit": None} for k in ctx["check"]]}
    ps = final.pieces(finished(), mat())
    entries, edits, left = asyncio.run(final.compare(Fake(final_compare=say), ps, [], final.groups(ps)[0], mat()))
    assert seen[1] == ["h"] and len(entries) == len(seen[0]) and not edits and not left


def test_two_speakers_on_different_days_in_one_sentence():
    c = lambda who, day, page=None: {"page": {**SIDE, "day": page}, "passages": {**SIDE, "speaker": who, "day": day}}
    assert "Peskow" in final.undated([c("Stubb", "25 December"), c("Peskow", "24 December")])
    assert final.undated([c("Stubb", "25 December"), c("Peskow", "24 December", "earlier")]) is None and final.undated([c("A", "Monday"), c("B", "Monday")]) is None


def test_removed_facts_do_not_shift_the_recheck():
    b0 = finished()
    b0["facts"] = [b0["facts"][0], {**b0["facts"][0], "statement": "Second fact about the talks in Oslo."}]
    b, again = final.apply(b0, [fix("f1", None), fix("f2", "The talks in Oslo go on.")], mat())
    assert again == ["f1"] and [x["statement"] for x in b["facts"]] == ["The talks in Oslo go on."]


def test_all_articles_go_in_and_long_ones_share_the_room(monkeypatch):
    a = final.articles(finished(), mat())
    assert {x["source_id"] for x in a} == {"src-001", "src-002", "src-003"} and all(x["read"] or x["statements"] is not None for x in a)
    assert [x["statements"] for x in final.articles(finished(), material.Material(tp())) if x["source_id"] == "src-001"][0][0]["actor"] == "Ministry"
    monkeypatch.setattr(final, "TOTAL", 10)
    assert all(len(x["text"]) <= 2000 for x in final.articles(finished(), mat()) if x["read"])


def test_translation_and_themes_keep_a_share_of_the_budget(tmp_path):
    c, _ = caller(tmp_path, [THEME_OK], limit_usd=1.0)
    c.spent = 0.9
    with pytest.raises(llm.Budget):
        asyncio.run(c.ask("final_read", {}))
    assert asyncio.run(c.ask("themes", {}))[0] == THEME_OK


def test_a_lesser_office_in_the_articles_is_shown():
    ps = [{"key": "h", "text": "Hezbollah chief killed in Israeli strike on Beirut"}, {"key": "s1", "text": "Hezbollah's chief of staff was killed in Beirut."}, {"key": "f1", "text": "The army chief spoke in Rome."}]
    row = lambda t: ("src-001", t, final.marks(t))
    rows = [row("Israel says it killed Hezbollah's chief of staff in a strike on Beirut"), row("The chief of staff of a bank resigned")]
    got = final.offices(ps, rows)
    assert list(got) == ["h"] and "chief of staff" in got["h"][0] and len(got["h"]) == 1
    assert "s1" in final.offices([{"key": "s1", "text": "President Moreno met the unions in Quito."}], [row("Former President Moreno met the unions in Quito")])


def test_a_broken_run_keeps_what_is_paid_for(world):
    def broken(ctx):
        raise llm.Budget("Kostengrenze")
    part = {}
    with pytest.raises(llm.Budget):
        last_look([], log=part, final_compare=broken)
    assert part["answers"] and "claims" not in part
    f = Fake(brief=lambda c: brief(), brief_check=lambda c: verdicts(c["units"]), brief_de=de, final_ask=ask_all, final_read=read_all, final_compare=broken, final_positions=broken)
    asyncio.run(run.day_run(f, world / "output", "2026-12-25", world / "briefs", world / "state", last=True))
    log = json.loads((world / "state/2026-12-25/tp-2026-12-25-001.log.json").read_text())
    assert log["final_open"]["answers"] and "final" not in log


def test_an_answer_without_a_passage_does_not_count():
    empty = lambda ctx: {"answers": [{**a, "passages": []} for a in read_all(ctx)["answers"]]}
    _, log, _ = last_look([], final_read=empty)
    assert log["answers"] == []


def test_days_that_differ_are_no_match():
    day = final.dt.date(2026, 12, 28)
    c = lambda a, b: {"claim": "He said so", "differs": [], "page": {**SIDE, "day": a}, "passages": {**SIDE, "day": b}}
    assert final.gaps(c("Friday", "Thursday, 24 December"), day) == ["day"] and final.gaps(c("December 24", "on Thursday"), day) == []
    assert final.gaps(c("after the talks", "Thursday"), day) == [] and final.when("2 January", day) == {final.dt.date(2027, 1, 2)}


def test_a_label_is_checked_and_corrected_like_its_answer():
    b0 = finished()
    a = b0["disputes"][0]["answers"][0]
    a["label"] = "Kyiv alone"
    assert "d1a1.label" in [p["key"] for p in final.pieces(b0, mat())] and "d1a2.label" not in [p["key"] for p in final.pieces(finished(), mat()) if finished()["disputes"][0]["answers"][1]["answer"].startswith(finished()["disputes"][0]["answers"][1]["label"])]
    b, _ = final.apply(b0, [fix("d1a1.label", "Mostly Kyiv"), fix("d1a1", "Ukraine broke it")], mat())
    assert b["disputes"][0]["answers"][0]["label"] == "Mostly Kyiv" and b["disputes"][0]["answers"][0]["answer"] == "Ukraine broke it"


def test_a_limit_and_a_lost_place_are_asked_about_once():
    seen = []

    def say(ctx):
        seen.append(ctx.get("problems"))
        one = lambda k: {"claim": "It says so", "answers": [], "passages_say": "Only troops outside the camp" if k == "s1" else None, "page": SIDE, "passages": SIDE, "differs": [], "verdict": "outdated" if k == "h" else "match"}
        e = {k: v for k, v in fix("h", "Both sides count violations of the truce").items() if k != "key"}
        return {"pieces": [{"key": k, "claims": [one(k)], "edit": e if k == "h" else None} for k in ctx["check"]]}
    b0 = {**finished(), "headline": "Both sides count violations of the truce in Ukraine"}
    ps = final.pieces(b0, mat())
    _, edits, left = asyncio.run(final.compare(Fake(final_compare=say), ps, [], final.groups(ps)[0], mat()))
    assert "Ukraine" in seen[1]["h"][0] and "Only" in seen[1]["s1"][0] and len(seen) == 2 and not left and [e["key"] for e in edits] == ["h"]


def test_answers_from_different_days_are_asked_about():
    day = final.dt.date(2026, 12, 27)
    e = lambda passages, page=None: {"claims": [{"page": {**SIDE, "day": page}, "passages": {**SIDE, "day": passages}}], "edit": None}
    got = final.apart({"d1": e(None), "d1a1": e("Thursday, 24 December 2026"), "d1a2": e("Saturday"), "d2": e(None), "d2a1": e("Saturday"), "d2a2": e("26 December")}, day)
    assert list(got) == ["d1"] and "24 December" in got["d1"] and "26 December" in got["d1"]
    assert not final.apart({"d1": e(None), "d1a1": e("24 December", "24 December"), "d1a2": e("Saturday")}, day)


@pytest.mark.parametrize("t,want", [("26 and 27 December 2026", {26, 27}), ("26 to 27 December", {26, 27}), ("Dec 25-26, 2026", {25, 26}), ("December 24–26", {24, 25, 26}), ("26 December, 14:00", {26}), ("December 26 to 11:30", {26})])
def test_spans_of_days_are_read_whole(t, want):
    assert {x.day for x in final.when(t, final.dt.date(2026, 12, 28))} == want


def unsure(todo, seen=None):
    """Vergleich, der `todo` {Kennung: Urteil der ersten Runde} zuerst nicht belegt findet und in der zweiten als unbelegt streicht."""
    def say(ctx):
        two = "problems" in ctx
        if seen is not None:
            seen.append(ctx)
        out = []
        for k in ctx["check"]:
            hit = k in todo
            v = "match" if not hit else "unsupported" if two else todo[k]
            e = {"passages": [], "problem": "No article gives this reason.", "severity": "severe", "after": "Ukraine"} if hit and two else None
            out.append({"key": k, "claims": [{"claim": "It gives a reason", "answers": [], "passages_say": None, "page": SIDE, "passages": None, "differs": [], "verdict": v}], "edit": e})
        return {"pieces": out}
    return say


@pytest.mark.parametrize("found,want", [("nothing", "Ukraine"), ("clear", "Ukraine")])
@pytest.mark.parametrize("first", ["not_covered", "unsupported"])
def test_a_claim_no_article_bears_out_is_searched_for_before_it_goes(found, want, first):
    def read(ctx):
        got = read_all(ctx)
        return got if found == "clear" or ctx["questions"][0]["id"][0] == "q" else {"answers": [{**a, "passages": [], "answer": "Nothing.", "found": "nothing"} for a in got["answers"]]}
    seen = []
    old = finished()["position_names"][0]["short_name"]
    b, log, f = last_look([], final_read=read, final_positions=unsure({"p1": first}, seen))
    assert b["position_names"][0]["short_name"] == (want or old) and [a["id"] for a in log["searched"]] == ["n1"]
    assert [r for r, *_ in f.seen].count("final_read") == 2 and seen[1]["check"] == ["p1"] and "n1" in {a["id"] for a in seen[1]["answers"]}
    if want:
        assert log["edits"][0]["unfounded"] and log["edits"][0]["applied"]


def test_an_edit_without_a_passage_adds_nothing():
    by = {p["key"]: p for p in final.pieces(finished(), mat())}
    e = {"key": "p1", "passages": [], "problem": "x", "severity": "minor", "unfounded": True}
    assert final.fault({**e, "after": "Ukraine"}, by, mat()) is None and "not say something new" in final.fault({**e, "after": "Moscow blames American weapons"}, by, mat())


def test_only_who_says_it_stands_under_a_position(world):
    t = tp()
    t["perspectives"]["position_clusters"][0].update(stated=["actor-001", "actor-002"], reported=["actor-003"])
    t["actors"].append({"id": "actor-003", "name": "Nobody Heard", "type": "academia", "role": ""})
    m, b = material.Material(t, TEXT), finished()
    f = Fake(holder_check=lambda ctx: {"positions": [{"id": p["id"], "limited_to": None, "holders": [{"id": h["id"], "lines": [x["id"] for x in h["says"]], "in_group": True, "latin": None, "why": "Speaks of something else.", "holds": h["id"] == "actor-001"} for h in p["holders"]]} for p in ctx["positions"]]})
    log = asyncio.run(holders.check(f, b, m))
    assert b["position_names"][0]["not_holders"] == ["actor-002", "actor-003"] and {x["name"] for x in log} == {"General Staff", "Nobody Heard"}
    assert "Nobody Heard" not in json.dumps(f.seen[0][1])
    assert model.build(t, t, "en", b)["positions"][0]["holders"] == [{"name": "Ministry", "role": "Russia"}]


def test_without_the_holder_check_nobody_is_named(world):
    def broken(ctx):
        raise llm.Failed("503")
    f = Fake(brief=lambda c: brief(), brief_check=lambda c: verdicts(c["units"]), brief_de=de, holder_check=broken)
    r = asyncio.run(run.day_run(f, world / "output", "2026-12-25", world / "briefs", world / "state"))["dossiers"]["tp-2026-12-25-001"]
    b = json.loads((world / "briefs/2026-12-25/tp-2026-12-25-001.json").read_text())
    assert "ausgefallen" in r["holders"] and r["brief"] == "geschrieben" and b["position_names"][0]["not_holders"] == ["actor-001"]


def test_the_holder_check_can_be_made_up_for_later(world):
    f = Fake(brief=lambda c: brief(), brief_check=lambda c: verdicts(c["units"]), brief_de=de)
    asyncio.run(run.day_run(f, world / "output", "2026-12-25", world / "briefs", world / "state"))
    files = [world / f"briefs/2026-12-25/tp-2026-12-25-001{x}.json" for x in ("", ".de")]
    for g in files:
        x = json.loads(g.read_text())
        x["position_names"][0].pop("not_holders")
        g.write_text(json.dumps(x))
    no = lambda ctx: {"positions": [{"id": p["id"], "limited_to": None, "holders": [{"id": h["id"], "lines": [x["id"] for x in h["says"]], "in_group": True, "latin": None, "why": "Says no such thing.", "holds": False} for h in p["holders"]]} for p in ctx["positions"]]}
    got = asyncio.run(holders.day_run(Fake(holder_check=no), world / "output", world / "briefs", "2026-12-25"))
    assert len(got["tp-2026-12-25-001"]["holders"]) == 1 and [json.loads(g.read_text())["position_names"][0]["not_holders"] for g in files] == [["actor-001"]] * 2


def test_statements_under_every_name_of_a_holder_count():
    t = tp()
    q = lambda sid, p, e="stated", v=None: {"source_id": sid, "position": p, "evidence_type": e, "verbatim": v}
    t["actors"][0]["quotes"] = [q("src-002", "Far away"), q("src-001", "Ukraine broke the truce"), q("src-001", "Only named here", "mentioned"), q("src-001", "Others say so of it", "reported")]
    m = material.Material(t, TEXT)
    h = holders.table(finished(), m)[0]["holders"][0]
    assert [x["text"] for x in h["says"]] == ["Ukraine broke the truce", "Others say so of it", "Far away"]  # Zuerst aus den Quellen der Position.
    assert [x for _, x in m.own("actor-001", True)] == ["Far away", "Ukraine broke the truce"] and material.Material(tp(), TEXT).own("actor-001") == [("src-001", "Ukraine broke the truce 346 times")]


def test_holders_get_their_german_name_and_role(world):
    b, m = finished(), mat()
    b["position_names"][0]["not_holders"] = []
    word = {"Ministry": "Ministerium", "Russia": "Russland"}
    f = Fake(brief_de=lambda c: {"items": [{"key": i["key"], "de": word.get(i["text"], i["text"])} for i in c["items"]]})
    g = asyncio.run(german.translate(f, b, m, {}))
    assert g["holders"] == {"actor-001": {"name": "Ministerium", "role": "Russland"}} and [r for r, *_ in f.seen] == ["brief_de", "de_check", "de_again", "brief_de", "de_check"]
    assert model.build(tp(), tp(), "de", b, g)["positions"][0]["holders"] == [{"name": "Ministerium", "role": "Russland"}]
    assert model.build(tp(), tp(), "de", b, {k: v for k, v in g.items() if k != "holders"})["positions"][0]["holders"] == [{"name": "Ministry", "role": ""}]

    def broken(c):
        raise llm.Failed("503")
    assert asyncio.run(german.holders(Fake(brief_de=broken), b, m, {})) == {}


def test_a_second_model_compares_the_german_with_the_english():
    b, seen, log = finished(), [], {}

    def check(ctx):
        seen.append(ctx)
        return {"changes": [{"key": "headline", "reason": "Says it less strongly.", "de": "Beide Seiten zählen Verstöße gegen die Waffenruhe"},
                            {"key": "s1", "reason": "Wrong number.", "de": "Das Ministerium meldet 999 Verstöße der Ukraine."}, {"key": "x9", "reason": "No such line.", "de": "Nichts davon"}]}
    g = asyncio.run(german.translate(Fake(brief_de=de, de_check=check), b, mat(), {}, log))
    assert g["headline"].startswith("Beide Seiten zählen") and "346" in g["summary"][1]["text"] and [c["applied"] for c in log["changes"]] == [True, False, False]
    row = {i["key"]: i for i in seen[0]["items"]}
    assert row["headline"]["en"] == b["headline"] and seen[0]["date"] == "2026-12-25" and row["p0"]["note"].startswith("Ukraine broke it") and row["m0"]["note"]


def test_a_failed_comparison_is_reported(world):
    def broken(ctx):
        raise llm.Failed("503")
    f = Fake(brief=lambda c: brief(), brief_check=lambda c: verdicts(c["units"]), brief_de=de, de_check=broken)
    r = asyncio.run(run.day_run(f, world / "output", "2026-12-25", world / "briefs", world / "state"))["dossiers"]["tp-2026-12-25-001"]
    assert r["de"].startswith("ohne Abgleich") and (world / "briefs/2026-12-25/tp-2026-12-25-001.de.json").exists()
    assert "503" in json.loads((world / "state/2026-12-25/tp-2026-12-25-001.log.json").read_text())["german"]["failed"]


def test_a_broken_answer_goes_to_the_next_host(tmp_path):
    turns = []

    def make(role, where, fb, turn=0):
        turns.append((fb, turn))
        return Agent([None] if not turn else [THEME_OK])
    c = llm.Caller("openrouter", log_file=tmp_path / "calls.jsonl", make=make)
    assert asyncio.run(c.ask("themes", {}))[0] == THEME_OK and turns == [(False, 0), (False, 1)]
    assert "raw" in json.loads((tmp_path / "calls.jsonl").read_text().splitlines()[0])


def test_a_holder_outside_the_named_group_goes():
    t = tp()
    t["perspectives"]["position_clusters"][0]["stated"] = ["actor-001", "actor-002"]
    m, b = material.Material(t, TEXT), finished()
    f = Fake(holder_check=lambda ctx: {"positions": [{"id": p["id"], "limited_to": "Moscow", "holders": [{"id": h["id"], "lines": [x["id"] for x in h["says"]], "why": "Agrees.", "latin": None, "in_group": h["id"] == "actor-001", "holds": True} for h in p["holders"]]} for p in ctx["positions"]]})
    asyncio.run(holders.check(f, b, m))
    assert b["position_names"][0]["not_holders"] == ["actor-002"]


def test_every_model_on_openrouter_has_a_dated_name_or_several_hosts():
    used = {r[2] for r in llm.ROLES.values()} | {r[7] for r in llm.ROLES.values() if r[7]}
    for m in used - {"glm-5.3-flash"}:
        slug, hosts = llm.OPENROUTER[m]
        assert len(hosts) >= 3 and len(set(hosts)) == len(hosts) and (not m.startswith("deepseek") or re.search(r"-\d{4}$", slug))


def test_an_empty_answer_is_asked_again_as_it_was(tmp_path):
    seen = []

    class A(Agent):
        async def run(self, **kw):
            seen.append(kw)
            res = await super().run(**kw)
            res.content = "" if res.structured is None else res.content
            return res
    agents = [A([None]), A([THEME_OK])]
    c = llm.Caller("openrouter", make=lambda role, where, fb, turn=0: agents[turn])
    asyncio.run(c.ask("themes", {"a": 1}))
    assert seen[0] == seen[1]


def test_failed_names_and_earlier_failures_stay_in_the_report(world):
    b, log = finished(), {}
    b["position_names"][0]["not_holders"] = []

    def names_fail(ctx):
        if any(i["kind"] == "actor_name" for i in ctx["items"]):
            raise llm.Failed("503")
        return de(ctx)
    g = asyncio.run(german.translate(Fake(brief_de=names_fail, de_check=lambda c: {"changes": []}), b, mat(), {}, log))
    assert g["holders"] == {} and log["failed"].startswith("Namen")

    def no(ctx):
        raise llm.Failed("503")
    f = Fake(brief=lambda c: brief(), brief_check=lambda c: verdicts(c["units"]), holder_check=no, brief_de=no)
    r = asyncio.run(run.day_run(f, world / "output", "2026-12-25", world / "briefs", world / "state"))["dossiers"]["tp-2026-12-25-001"]
    assert "error" in r and r["holders"].startswith("ausgefallen")


def test_what_only_the_second_pass_finds_goes_to_the_checkers():
    def again(ctx):
        out = none_wrong(ctx)
        for p in out["pieces"]:
            if p["key"] == "p1":
                p["claims"][0]["verdict"] = "other_speaker"
                p["edit"] = {k: v for k, v in fix("p1", "Moscow blames Ukraine").items() if k != "key"}
        return out
    b, log, f = last_look([], final_again=again)
    assert b["position_names"][0]["short_name"] == "Moscow blames Ukraine" and log["edits"][0]["again"] and len(log["edits"][0]["votes"]) == 2
    b, log, _ = last_look([], final_again=again, final_second=lambda c: yes(c, p1={"verdict": "reject"}))
    assert b == finished()

    def broken(ctx):
        raise llm.Failed("503")
    b, log, _ = last_look([fix("p1", "Moscow blames Ukraine")], final_again=broken)
    assert b["position_names"][0]["short_name"] == "Moscow blames Ukraine" and len(log["again_failed"]) == 2


def test_the_name_of_a_position_takes_no_point_in_time():
    m = mat()
    by = {p["key"]: p for p in final.pieces(finished(), m)}
    assert "point in time" in final.fault(fix("p1", "Ukraine broke it before the talks"), by, m)
    assert "point in time" in final.fault(fix("p1", "Ukraine broke it on Friday"), by, m)
    assert final.fault(fix("p1", "Moscow blames Ukraine"), by, m) is None


def test_a_position_without_any_source_leaves_the_page():
    m, b = mat(), finished()
    by = {p["key"]: p for p in final.pieces(b, m)}
    gone = {**fix("p1", None), "passages": [], "unfounded": True}
    assert final.fault(gone, by, m) is None and final.fault({**gone, "passages": fix("p1", None)["passages"], "unfounded": False}, by, m)
    new, _ = final.apply(b, [gone], m)
    assert "p1" not in {p["key"] for p in final.pieces(new, m)} and "hidden" not in b["position_names"][0]
    t = tp()
    assert len(model.build(t, t, "en", new)["positions"]) == len(model.build(t, t, "en", b)["positions"]) - 1
    f = Fake()
    asyncio.run(holders.check(f, new, m))
    assert all(p["id"] != "p1" for _, c, _ in f.seen for p in c["positions"])


def test_a_name_in_another_script_is_spelled_out():
    t = tp()
    a = next(x for x in t["actors"] if x["id"] == "actor-001")
    a["name"] = "王毅"
    said = [{"source_id": "src-001", "position": "Ukraine broke it.", "evidence_type": "stated"}]
    a["quotes"] = said
    hold = lambda latin: lambda ctx: {"positions": [{"id": p["id"], "limited_to": None, "holders": [{"id": h["id"], "lines": [x["id"] for x in h["says"]], "why": "Says so.", "latin": latin, "in_group": True, "holds": True} for h in p["holders"]]} for p in ctx["positions"]]}
    for latin, want in (("Wang Yi", ["Wang Yi"]), (None, []), ("王毅", [])):
        b = finished()
        asyncio.run(holders.check(Fake(holder_check=hold(latin)), b, material.Material(t, TEXT)))
        assert [h["name"] for h in model.build(t, t, "en", b)["positions"][0]["holders"]] == want


def test_the_beginning_of_an_article_from_the_search_counts_as_evidence(world):
    day = world / "output/2026-12-25"
    t = json.loads((day / "tp-2026-12-25-001.json").read_text())
    s = t["sources"][-1]
    s["url"] = "https://new.example/9"
    (day / "tp-2026-12-25-001.json").write_text(json.dumps(t))
    body = "The bloc issued a second statement on Monday.\n\n2. A numbered line\nand its latest wording was refused by one member. " + "More of it. " * 40
    f = day / "_state/run-1/topic_buses.researcher_search.0.json"
    f.write_text(json.dumps({"editor_selected_topic": {"id": t["id"]}, "researcher_search_results": [{"query": "x", "results": f"Results for: x\n\n1. Bloc splits\n   https://new.example/9\n   {body}\n2. Other\n   https://other.example/1\n   Nothing"}]}))
    m = material.load(day, t["id"])
    assert m.contains(s["id"], "its latest wording was refused by one member") and not m.read[s["id"]] and "Nothing" not in m.text[s["id"]]
    row = next(a for a in final.articles(finished(), m) if a["source_id"] == s["id"])
    assert "second statement" in row["text"] and not row["read"]


def test_an_open_matter_is_asked_about_once():
    asked = []

    def compare(ctx):
        asked.append(ctx.get("problems"))
        out = none_wrong(ctx)
        for p in out["pieces"]:
            p["claims"][0]["passages_say"] = "He sees no reason at present to assume intent, and the police are investigating."
        return out
    last_look([], final_positions=compare)
    assert asked[0] is None and "the matter is open" in json.dumps(asked[1]) and len(asked) == 2


def test_a_chinese_text_is_not_shorter_than_its_english_summary():
    assert material.size("王毅说中方反对") > material.size("Wang Yi objects") and material.size("abc") == 3


def test_a_voice_that_speaks_is_not_called_missing():
    m = mat()
    hit = {"heard": [{"who": "Ministry", "source_id": None, "passage": None}], "verdict": "heard", "narrower": None}

    def go(**roles):
        b = finished()
        return b, asyncio.run(missing.check(f := Fake(**roles), b, m)), f
    b, log, f = go()
    assert b["missing_names"] == finished()["missing_names"] and not log and [r for r, *_ in f.seen] == ["missing_check", "missing_read"]
    assert all("text" not in s for s in f.seen[0][1]["sources"]) and any("text" in s for s in f.seen[1][1]["sources"])
    for role in ("missing_check", "missing_read"):  # Einer genügt.
        b, log, _ = go(**{role: lambda c: all_missing(c, m1=hit)})
        assert b["missing_names"] == [] and b["not_missing"] == [0] and log[0]["heard"] == ["Ministry"]
        assert model.build(tp(), tp(), "en", b)["missing"] == []
    b, _, _ = go(missing_check=lambda c: all_missing(c, m1={**hit, "heard": [{"who": "Nobody we know", "source_id": "src-001", "passage": "never said"}]}))
    assert b["missing_names"]


def test_a_narrower_name_is_tested_again():
    m = mat()
    hit = {"heard": [{"who": "Ministry", "source_id": None, "passage": None}], "verdict": "heard", "narrower": "Farmers near the front"}
    for stays in (True, False):
        def look(c):
            return all_missing(c, m1=hit) if not stays or c["missing"][0]["name"] != "Farmers near the front" else all_missing(c)
        b = finished()
        asyncio.run(missing.check(Fake(missing_check=look), b, m))
        assert [x["short_name"] for x in b["missing_names"]] == (["Farmers near the front"] if stays else [])


def test_one_model_is_enough_for_the_missing_voices_but_not_none():
    def broken(ctx):
        raise llm.Failed("503")
    b = finished()
    assert asyncio.run(missing.check(Fake(missing_read=broken), b, mat())) == []
    with pytest.raises(llm.Failed):
        asyncio.run(missing.check(Fake(missing_read=broken, missing_check=broken), b, mat()))


def test_and_others_leaves_the_group_open():
    t = tp()
    t["perspectives"]["position_clusters"][0]["stated"] = ["actor-001", "actor-002"]
    out = lambda ctx: {"positions": [{"id": p["id"], "limited_to": "Moscow", "holders": [{"id": h["id"], "lines": [x["id"] for x in h["says"]], "why": "Agrees.", "latin": None, "in_group": False, "holds": True} for h in p["holders"]]} for p in ctx["positions"]]}
    for name, gone in (("Moscow and others: Ukraine broke it", []), ("Moscow: Ukraine broke it", ["actor-001", "actor-002"])):
        b = finished()
        b["position_names"][0]["short_name"] = name
        asyncio.run(holders.check(Fake(holder_check=out), b, material.Material(t, TEXT)))
        assert b["position_names"][0]["not_holders"] == gone


def test_a_late_check_carries_new_names_into_the_german_file():
    b, m = finished(), mat()
    g = {**finished(), "missing_names": [{**finished()["missing_names"][0], "short_name": "Alt"}]}
    before = {0: b["missing_names"][0]["short_name"]}
    f = Fake(brief_de=lambda c: {"items": [{"key": i["key"], "de": "Neu"} for i in c["items"]]})
    asyncio.run(german.renamed(f, b, g, m, before))
    assert g["missing_names"][0]["short_name"] == "Alt" and not f.seen
    b["missing_names"][0]["short_name"] = "Farmers near the front"
    asyncio.run(german.renamed(f, b, g, m, before))
    assert g["missing_names"][0]["short_name"] == "Neu"


def test_the_small_model_thinks_less_on_a_second_try(monkeypatch):
    monkeypatch.setattr("src.agent.Agent", lambda **k: SimpleNamespace(**k))
    a, b = llm._agent("final_read", "openrouter"), llm._agent("final_read", "openrouter", turn=1)
    assert (a.reasoning, b.reasoning) == ("high", "medium") and llm._agent("final_compare", "openrouter", turn=1).reasoning == "high"


def test_without_the_lists_nothing_is_asked_about_them(world, monkeypatch):
    monkeypatch.setattr(model, "LISTS", False)
    empty = {**brief(), "position_names": [], "missing_names": []}
    compare = lambda ctx: none_wrong(ctx)
    f = Fake(brief=lambda c: empty, brief_check=lambda c: verdicts(c["units"]), brief_de=de, final_ask=ask_all, final_read=read_all, final_compare=compare)
    r = asyncio.run(run.day_run(f, world / "output", "2026-12-25", world / "briefs", world / "state", last=True))["dossiers"]["tp-2026-12-25-001"]
    assert r["brief"] == r["de"] == "geschrieben" and not {"final", "holders", "missing"} & {k for k, v in r.items() if "ausgefallen" in str(v)}
    assert not {"voice_check", "holder_check", "missing_check", "missing_read", "final_positions"} & {x for x, *_ in f.seen}
    first = f.seen[0][1]
    assert first["positions"] == [] and first["missing"] == []
    build.build(world / "output", world / "themes.json", world / "site/neu", briefs=world / "briefs")
    for page in ("reports", "de/reports"):
        html = (world / f"site/neu/{page}/tp-2026-12-25-001.html").read_text()
        assert 'id="missing"' not in html and 'class="pos"' not in html and "#missing" not in html


def test_old_briefs_lose_the_lists(world, monkeypatch):
    b = {**finished(), "missing_checked": True}
    assert b["position_names"] and material.trim(b) is b
    monkeypatch.setattr(model, "LISTS", False)
    assert not material.trim(b)["position_names"] and not material.trim(b)["missing_names"]
    d = model.build(tp(), tp(), "en", b)
    assert d["positions"] == [] and d["missing"] is None


def sorted_notes(ctx):
    return {"positions": [{"claim": "Ukraine broke the truce.", "short_name": "Moscow: Ukraine broke it", "statement_ids": ["q1"]},
                          {"claim": "Russia broke the truce.", "short_name": "Kyiv: Russia broke it", "statement_ids": ["q2", "q1"]}],
            "missing": [{"short_name": "People in front-line towns", "group": "affected_community", "why": "They live with it."}]}


def test_lists_come_from_the_statements(world, monkeypatch):
    monkeypatch.setattr(run, "NOTES", True)
    empty = {**brief(), "position_names": [], "missing_names": []}

    def holds(ctx):  # Das Ministerium hat nicht gesagt, dass Russland die Waffenruhe brach.
        return {"positions": [{"id": p["id"], "limited_to": None, "holders": [{"id": h["id"], "lines": [x["id"] for x in h["says"]], "in_group": True, "latin": None, "why": "Says so.", "holds": not (p["id"] == "p2" and h["id"] == "actor-001")}
                                                                            for h in p["holders"]]} for p in ctx["positions"]]}
    f = Fake(brief=lambda c: empty, brief_check=lambda c: verdicts(c["units"]), brief_de=de, final_ask=ask_all, final_read=read_all, final_compare=none_wrong, notes=sorted_notes, holder_check=holds)
    r = asyncio.run(run.day_run(f, world / "output", "2026-12-25", world / "briefs", world / "state", last=True))["dossiers"]["tp-2026-12-25-001"]
    assert r["brief"] == r["de"] == "geschrieben" and not any("ausgefallen" in str(v) for v in r.values()), r
    first = next(c for x, c, _ in f.seen if x == "brief")
    assert first["positions"] == [] and first["missing"] == []
    assert not {"voice_check", "final_positions"} & {x for x, *_ in f.seen}
    b = json.loads((world / "briefs/2026-12-25/tp-2026-12-25-001.json").read_text())
    c = b["perspectives"]["position_clusters"]
    assert [x["source_ids"] for x in c] == [["src-001"], ["src-002"]] and "statement_ids" not in json.dumps(b)
    t = tp()
    t["perspectives"] = {}  # Die Stufe der Produktion darf wegfallen.
    d = model.build(t, t, "en", b)
    assert [(p["short_name"], p["sources"], [h["name"] for h in p["holders"]]) for p in d["positions"]] == [
        ("Moscow: Ukraine broke it", 1, ["Ministry"]), ("Kyiv: Russia broke it", 1, ["General Staff"])]
    assert [x["short_name"] for x in d["missing"]] == ["People in front-line towns"] and not d["degraded"]
    g = json.loads((world / "briefs/2026-12-25/tp-2026-12-25-001.de.json").read_text())
    assert model.build(t, t, "de", b, g)["positions"][0]["short_name"]


def test_without_the_lists_the_text_still_appears(world, monkeypatch):
    monkeypatch.setattr(run, "NOTES", True)
    empty = {**brief(), "position_names": [], "missing_names": []}

    def broken(ctx):
        raise llm.Failed("notes: leer")
    f = Fake(brief=lambda c: empty, brief_check=lambda c: verdicts(c["units"]), brief_de=de, notes=broken)
    r = asyncio.run(run.day_run(f, world / "output", "2026-12-25", world / "briefs", world / "state"))["dossiers"]["tp-2026-12-25-001"]
    assert r["brief"] == "geschrieben" and r["notes"].startswith("ausgefallen")
    b = json.loads((world / "briefs/2026-12-25/tp-2026-12-25-001.json").read_text())
    d = model.build(tp(), tp(), "en", b)
    assert d["positions"] == [] and d["missing"] is None and d["headline"] and not d["degraded"]


def test_a_statement_belongs_to_the_person_the_dossier_knows():
    t = tp()
    t["sources"][0]["actors_quoted"][0]["name"] = "Defence Ministry in Moscow"
    t["actors"][0]["quotes"] = [{"source_id": "src-001", "position": "Ukraine broke the truce 346 times", "evidence_type": "stated"}]
    m = material.Material(t, TEXT)
    assert [m.speaker(s) for s in m.statements()] == ["actor-001", "actor-002"]
    rows = notes.speakers(m)
    assert {r["name"] for r in rows} == {"Ministry", "General Staff"} and rows[0]["statements"][0]["id"] == "q1"


def test_a_position_nobody_holds_leaves_the_page():
    m = mat()
    persp, names, _ = asyncio.run(notes.sort(Fake(notes=sorted_notes), m))
    b = notes.adopt(finished(), m, persp, names)
    notes.settle(b, m, [{"position_id": "pc-001", "id": "actor-001", "holds": False}])
    assert b["position_names"][0].get("hidden") and not b["position_names"][1].get("hidden")


def test_a_broken_rule_is_mended_by_the_small_model(tmp_path):
    seen = []

    class R:
        cost_usd, model, provider, tokens_used, duration_seconds, content = 0.01, "x", "y", 1, 1, "x"

    class A:
        def __init__(self, who): self.who = who
        async def run(self, context, instructions_addendum):
            seen.append((self.who, "problems" in context))
            r = R(); r.structured = {**brief(), "headline": "Bad" * 10 if len(seen) == 1 else "Both sides count violations"}
            return r
    call = llm.Caller("openrouter", 1.0, tmp_path / "c.jsonl", make=lambda role, where, fallback=False, turn=0: A(fallback))
    out, left = asyncio.run(call.ask("brief", {}, lambda x: ["headline"] if x["headline"].startswith("Bad") else []))
    assert out["headline"].startswith("Both") and not left and seen == [(False, False), ("mend", True)]


def test_a_joint_statement_keeps_its_signatories_apart():
    t = tp()
    joint = "The strike violates international law"
    q = lambda n, r="": {"name": n, "role": r, "type": "government", "position": joint, "evidence_type": "stated", "verbatim_quote": None}
    t["sources"][2]["actors_quoted"] = [q("Mexico"), q("France"), q("Brazil"), q("Norway", "Foreign Ministry of Norway"), q("Somebody")]
    names = [("Mexico", "Government"), ("France", "Government"), ("Brazilian government", "State"), ("Oslo", "Government of Norway")]
    t["actors"] += [{"id": f"actor-01{i}", "name": n, "role": r, "type": "government", "quotes": [{"source_id": "src-003", "position": joint, "evidence_type": "stated"}]} for i, (n, r) in enumerate(names)]
    m = material.Material(t, TEXT)
    assert [m.speaker(s) for s in m.statements("src-003")] == ["actor-010", "actor-011", "actor-012", "actor-013", None]
    assert {"France", "Mexico", "Somebody"} <= {r["name"] for r in notes.speakers(m)}


def test_a_name_with_two_claims_goes_back():
    m, seen = mat(), []

    class F(Fake):
        async def ask(self, role, context, check=lambda x: [], addendum="", tag=""):
            out, left = await super().ask(role, context, check, addendum, tag)
            seen.append((role, left))
            return out, left
    for name, bad in (("Democrats: strike unlawful, Congress will act", 1), ("Trump and Israel: Iran sent drones", 1), ("Moscow: Ukraine broke it", 0), ("Clash over land and water", 0), ("Kyiv: 2,200 prisoners to go home", 0)):
        x = {"positions": [{"claim": "Ukraine broke the truce.", "short_name": name, "statement_ids": ["q1"]}], "missing": []}
        asyncio.run(notes.sort(F(notes=lambda c: x), m))
        assert len(next(left for role, left in reversed(seen) if role == "notes")) == bad, name


def test_only_articles_whose_statement_carries_the_position_count():
    t = tp()
    said = lambda p: {"name": "Ministry", "role": "Russia", "type": "government", "position": p, "evidence_type": "stated", "verbatim_quote": None}
    t["sources"][1]["actors_quoted"].append(said("Kyiv broke it again"))
    t["sources"][2]["actors_quoted"] = [said("There was fighting")]
    m = material.Material(t, TEXT)
    ids = [s["id"] for s in m.statements() if m.speaker(s) == "actor-001"]
    first = lambda c: {"positions": [{"claim": "Ukraine broke the truce.", "short_name": "Moscow: Ukraine broke it", "statement_ids": [ids[0], ids[2]]}], "missing": []}
    more = lambda c: {"positions": [{"id": "pc-001", "statement_ids": [ids[1], "q99"]}]}
    persp, names, log = asyncio.run(notes.sort(Fake(notes=first, sweep=more), m))
    assert log["swept"] == {"pc-001": [ids[1]]} and persp["position_clusters"][0]["source_ids"] == ["src-001", "src-003", "src-002"]
    b = notes.adopt(finished(), m, persp, names)
    check_ = lambda c: {"positions": [{"id": "p1", "limited_to": "Moscow", "holders": [{"id": "actor-001", "lines": ids[:2], "why": "Says so.", "latin": None, "in_group": True, "holds": True}]}]}
    log = asyncio.run(holders.check(Fake(holder_check=check_), b, m))
    notes.settle(b, m, log)
    assert b["position_names"][0]["not_holders"] == [] and [r["line"] for r in log] == [ids[2]]
    assert b["perspectives"]["position_clusters"][0]["source_ids"] == ["src-001", "src-002"] and b["positions_checked"]


def test_the_page_says_how_sources_are_counted_only_when_it_is_so():
    from newsite import model, texts
    b = finished()
    for flag in (False, True):
        d = model.build(tp(), tp(), "en", {**b, "positions_checked": flag})
        assert d["positions_checked"] is flag
    assert not model.build(tp(), tp(), "de", b)["positions_checked"] and "ganz" in texts.T["de"]["pos_cap"][True] and "ganz" not in texts.T["de"]["pos_cap"][False]


def test_a_counted_role_is_not_shown():
    assert not pages.tells({"name": "Joint letter", "role": "Six Gulf states"}) and pages.tells({"name": "Anna", "role": "Minister of Kenya"})


def test_the_lists_can_be_made_alone(world, monkeypatch):
    f = Fake(notes=sorted_notes)
    monkeypatch.setattr(llm, "Caller", lambda **k: f)
    assert notes.main(["--packages", str(world / "output"), "--out", str(world / "lists"), "--date", "2026-12-25"]) == 0
    x = json.loads((world / "lists/2026-12-25/tp-2026-12-25-001.json").read_text())
    assert [p["short_name"] for p in x["positions"]] == ["Kyiv: Russia broke it", "Moscow: Ukraine broke it"] and x["positions"][0]["statements"][0]["id"] == "q2"
    assert x["missing"] == ["People in front-line towns"] and {r for r, *_ in f.seen} >= {"notes", "sweep", "holder_check", "missing_check"}
