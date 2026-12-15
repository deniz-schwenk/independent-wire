"""src/ollama_models.py — newest dated DeepSeek build resolution (offline)."""

import json

import pytest

from src import ollama_models as om

LISTING = [
    {"name": "deepseek-v4.1-flash", "modified_at": "2026-09-10T03:00:00Z"},
    {"name": "deepseek-v4.1-flash:1017", "modified_at": "2026-10-17T03:00:00-07:00"},
    {"name": "deepseek-v4.1-flash:1214", "modified_at": "2026-12-14T07:00:00-08:00"},
    {"name": "deepseek-v4-pro:0813", "modified_at": "2026-08-13T08:00:00-07:00"},
    {"name": "glm-5.4", "modified_at": "2026-12-01T08:00:00-08:00"},
]


@pytest.fixture(autouse=True)
def _state(tmp_path, monkeypatch):
    p = tmp_path / "ollama-models.json"
    monkeypatch.setenv("IW_OLLAMA_MODELS_STATE", str(p))
    return p


def test_pins_without_state():
    assert om.tag("deepseek-v4.1-flash") == "deepseek-v4.1-flash:1017"
    assert om.local_cloud_tag("deepseek-v4.1-flash") == "deepseek-v4.1-flash:1017-cloud"
    assert om.tag("deepseek-v4-pro") == "deepseek-v4-pro:0813"


def test_newest_dated_ignores_undated_and_other_families():
    assert om.newest_dated(LISTING, "deepseek-v4.1-flash") == "deepseek-v4.1-flash:1214"
    assert om.newest_dated(LISTING, "deepseek-v4-pro") == "deepseek-v4-pro:0813"
    assert om.newest_dated(LISTING, "kimi") is None


def test_refresh_switches_after_probe_and_persists(_state):
    probed = []
    models, notes = om.refresh("k", fetch_fn=lambda k: LISTING,
                               probe_fn=lambda n, k: probed.append(n))
    assert models["deepseek-v4.1-flash"] == "deepseek-v4.1-flash:1214"
    assert probed == ["deepseek-v4.1-flash:1214"]
    assert any("switched" in n for n in notes)
    assert om.tag("deepseek-v4.1-flash") == "deepseek-v4.1-flash:1214"
    assert json.loads(_state.read_text())["history"]
    # second refresh: nothing new, no probe
    probed.clear()
    _, notes = om.refresh("k", fetch_fn=lambda k: LISTING, probe_fn=lambda n, k: probed.append(n))
    assert probed == [] and notes == []


def test_refresh_keeps_known_good_when_probe_fails():
    models, notes = om.refresh("k", fetch_fn=lambda k: LISTING, probe_fn=lambda n, k: "HTTP 500")
    assert models["deepseek-v4.1-flash"] == "deepseek-v4.1-flash:1017"
    assert "did not answer" in notes[0]


def test_refresh_survives_listing_error():
    def boom(k):
        raise OSError("down")
    models, notes = om.refresh("k", fetch_fn=boom)
    assert models == om.PINNED and "skipped" in notes[0]


def test_broken_or_foreign_state_falls_back_to_pins(_state):
    _state.write_text("{not json")
    assert om.tag("deepseek-v4.1-flash") == "deepseek-v4.1-flash:1017"
    _state.write_text(json.dumps({"models": {"deepseek-v4.1-flash": "glm-5.4"}}))
    assert om.tag("deepseek-v4.1-flash") == "deepseek-v4.1-flash:1017"


def test_autoupdate_switch():
    assert om.autoupdate_enabled({})
    assert not om.autoupdate_enabled({"IW_OLLAMA_MODEL_AUTOUPDATE": "0"})
