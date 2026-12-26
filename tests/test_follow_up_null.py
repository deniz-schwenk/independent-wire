"""The Editor sometimes writes the string "null" as the follow-up id."""
import pytest

from scripts.publish import build_card
from scripts.render import build_follow_up_ref
from src.agent_stages import _assign_ids_and_slugs, _clean_follow_up_id


@pytest.mark.parametrize("value", ["null", "None", " none ", "", None, 7, "tp-2026-8-23-1", "see tp-2026-08-23-001"])
def test_non_ids_mean_no_follow_up(value):
    assert _clean_follow_up_id(value) is None


def test_valid_id_is_kept_and_reason_follows_the_id():
    raws = [
        {"title": "A", "priority": 9, "follow_up_to": "tp-2026-08-22-001", "follow_up_reason": "r"},
        {"title": "B", "priority": 5, "follow_up_to": "null", "follow_up_reason": "null"},
    ]
    a, b = _assign_ids_and_slugs(raws, "2026-08-23")
    assert (a["follow_up_to"], a["follow_up_reason"]) == ("tp-2026-08-22-001", "r")
    assert (b["follow_up_to"], b["follow_up_reason"]) == (None, None)


NULL = {"previous_tp_id": "null", "reason": "null", "previous_headline": "", "previous_date": ""}


def test_no_empty_box_on_page_or_card():
    assert build_follow_up_ref({"metadata": {"follow_up": NULL}}) == ""
    meta = {"id": "tp-2026-08-23-001", "date": "2026-08-23", "headline": "H", "subheadline": "",
            "summary": "", "word_count": 1, "sources_count": 1, "languages_count": 1,
            "divergences_count": 0, "html_filename": "reports/tp-2026-08-23-001.html",
            "follow_up": NULL}
    assert "follow-up-hint" not in build_card(meta, 1)
