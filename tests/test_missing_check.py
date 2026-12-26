"""``what_is_missing`` entries disproved by the published source/actor lists."""
import asyncio

from src.bus import RunBus, TopicBus, WhatIsMissing
from src.missing_check import contradiction, split_contradicted
from src.stages.topic_stages import strike_disproved_gaps

SOURCES = [
    {"id": "src-001", "outlet": "Israel Hayom", "country": "Israel", "language": "he",
     "editorial_independence": "independent"},
    {"id": "src-002", "outlet": "Kommersant", "country": "Russia", "language": "ru",
     "editorial_independence": "independent"},
]
ACTORS = [
    {"name": "Avigdor Lieberman", "role": "Defense Minister of Israel", "type": "government",
     "quotes": [{"source_id": "src-001", "evidence_type": "stated", "verbatim": "Q"}]},
    {"name": "Sergei Lavrov", "role": "Russian Foreign Minister", "type": "government",
     "quotes": [{"source_id": "src-002", "evidence_type": "reported", "verbatim": None}]},
]


def _hit(entry):
    return contradiction(entry, SOURCES, ACTORS)


def test_clear_contradictions_are_found():
    assert "Israel Hayom" in _hit("Hebrew-language or Israel-based outlets, with officials "
                                  "appearing only through intermediaries")
    assert _hit("Russian-based outlets and Russian domestic media, with the only source exiled")
    assert "Lieberman" in _hit("Israeli government voices, despite the strike")


def test_unclear_or_partly_true_entries_stay():
    for entry in (
        "Kuwaiti media outlets, Kuwait being the attacked state",             # true
        "Hebrew-language and Arabic-language media",                          # half true
        "Hebrew-language coverage of the riots",                              # topic-scoped
        "Israeli government voices beyond a single statement",                # hedged
        "Israeli civil society",                                              # not understood
        "Russian government officials, despite the talks",                    # only reported
        "Russian state media voices, with only exile outlets present",        # not state media
    ):
        assert _hit(entry) is None, entry


def test_former_officials_do_not_speak_for_the_government():
    actors = [{**ACTORS[0], "name": "X", "role": "Former Prime Minister of Israel"}]
    assert contradiction("Israeli government voices", SOURCES, actors) is None


def test_split_keeps_order():
    kept, struck = split_contradicted(["A b", "Hebrew-language media", "C d"], SOURCES, ACTORS)
    assert kept == ["A b", "C d"]
    assert [s[0] for s in struck] == ["Hebrew-language media"]


def test_stage_strikes_and_logs(caplog):
    tb = TopicBus()
    tb.final_sources = SOURCES
    tb.what_is_missing = WhatIsMissing(
        voices_missing=["Hebrew-language media", "Israeli civil society"], topics_missing=["Cost"])
    with caplog.at_level("INFO"):
        out = asyncio.run(strike_disproved_gaps(tb, RunBus().as_readonly()))
    assert out.what_is_missing.voices_missing == ["Israeli civil society"]
    assert out.what_is_missing.topics_missing == ["Cost"]
    assert "Hebrew-language media" in caplog.text


def test_influenced_private_outlet_does_not_disprove_missing_state_media():
    source = {"id": "src-001", "outlet": "Kommersant", "language": "ru", "country": "Russia",
              "editorial_independence": "state_influenced"}
    entry = "Russia-based and Russian state media voices"
    assert contradiction(entry, [source], []) is None
    assert contradiction(entry, [source | {"editorial_independence": "state_directed"}], [])
