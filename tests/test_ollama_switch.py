"""Production switch to Ollama: spend ledger, runner gate, planner envelope
repair, translation chain order, and the preflight's fallback-only view of
OpenRouter. No network, no spend: the gate's probe and the preflight fetch are fakes."""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import ollama_gate  # noqa: E402
import preflight as pf  # noqa: E402
from src import ollama_ledger as ledger  # noqa: E402
from src.ollama_backend import wrap_bare_array  # noqa: E402
from src.schemas import RESEARCHER_PLAN_SCHEMA  # noqa: E402
from src.translate import transport  # noqa: E402

CFG = {"soft": 45.0, "hard": 55.0, "start_day": 1}


def _write(path: Path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def test_cycle_start_handles_month_and_year_wrap():
    assert ledger.cycle_start(date(2026, 12, 14), 1) == date(2026, 12, 1)
    assert ledger.cycle_start(date(2026, 12, 14), 20) == date(2026, 11, 20)
    assert ledger.cycle_start(date(2027, 1, 5), 20) == date(2026, 12, 20)
    assert ledger.cycle_start(date(2026, 3, 31), 31) == date(2026, 3, 28)  # clamped


def test_status_sums_only_the_current_cycle_and_skips_damaged_lines(tmp_path):
    p = tmp_path / "l.jsonl"
    _write(p, [{"ts": "2026-11-30T23:00:00+00:00", "kind": "llm", "usd": 40.0},
               {"ts": "2026-12-01T05:00:00+00:00", "kind": "seed", "usd": 29.12},
               {"ts": "2026-12-14T05:00:00+00:00", "kind": "llm", "usd": 1.3},
               {"ts": "2026-12-14T05:10:00+00:00", "kind": "web_search", "usd": 0.008}])
    with p.open("a") as fh:
        fh.write("not json\n")
    st = ledger.status(today=date(2026, 12, 14), cfg=CFG, path=p)
    assert st["level"] == ledger.OK and st["spent"] == 30.43
    assert st["by_kind"]["seed"] == 29.12


@pytest.mark.parametrize("usd,level", [(44.99, "ok"), (45.0, "warn"), (54.99, "warn"), (55.0, "over")])
def test_status_levels(tmp_path, usd, level):
    p = tmp_path / "l.jsonl"
    _write(p, [{"ts": "2026-12-02T05:00:00+00:00", "kind": "llm", "usd": usd}])
    assert ledger.status(today=date(2026, 12, 14), cfg=CFG, path=p)["level"] == level


def test_missing_ledger_reads_as_zero(tmp_path):
    st = ledger.status(today=date(2026, 12, 14), cfg=CFG, path=tmp_path / "absent.jsonl")
    assert st["spent"] == 0.0 and st["level"] == ledger.OK


def test_record_appends_and_never_raises(tmp_path, monkeypatch):
    p = tmp_path / "l.jsonl"
    monkeypatch.setenv("IW_OLLAMA_LEDGER", str(p))
    ledger.record("llm", 0.123456789, agent="writer")
    row = json.loads(p.read_text())
    assert row["kind"] == "llm" and row["usd"] == 0.123457 and row["agent"] == "writer"
    monkeypatch.setenv("IW_OLLAMA_LEDGER", str(tmp_path))  # a directory: open() fails
    ledger.record("llm", 1.0)


def test_record_is_silent_in_tests_without_an_explicit_ledger(tmp_path, monkeypatch):
    monkeypatch.delenv("IW_OLLAMA_LEDGER", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    ledger.record("llm", 1.0)
    assert not list(tmp_path.rglob("*.jsonl"))


# ---------------------------------------------------------------- gate

def _status(level, spent=10.0):
    return {"level": level, "spent": spent, "soft": 45.0, "hard": 55.0, "cycle_start": "2026-12-01"}


def test_gate_ok_uses_ollama_without_ping():
    rc, msg, ping = ollama_gate.decide({"OLLAMA_API_KEY": "k"}, {}, _status("ok"), lambda *a: None)
    assert rc == 0 and not ping and "$10.00" in msg


def test_gate_soft_limit_warns_and_stays_on_ollama():
    rc, msg, ping = ollama_gate.decide({"OLLAMA_API_KEY": "k"}, {}, _status("warn", 47), lambda *a: None)
    assert rc == 0 and ping and msg.startswith("WARN")


def test_gate_hard_limit_falls_back_without_probing():
    def boom(*a):
        raise AssertionError("no probe once the budget is spent")
    rc, msg, ping = ollama_gate.decide({"OLLAMA_API_KEY": "k"}, {}, _status("over", 56), boom)
    assert rc == 10 and ping and "budget" in msg


def test_gate_missing_key_and_unreachable_fall_back():
    assert ollama_gate.decide({}, {}, _status("ok"), lambda *a: None)[0] == 10
    rc, msg, _ = ollama_gate.decide({"OLLAMA_API_KEY": "k"}, {}, _status("ok"), lambda *a: "HTTP 401")
    assert rc == 10 and "HTTP 401" in msg


# ---------------------------------------------------------------- planner envelope

def test_bare_array_is_wrapped_for_a_single_array_envelope():
    plan = [{"query": "q", "language": "en"}]
    assert wrap_bare_array(plan, RESEARCHER_PLAN_SCHEMA) == {"queries": plan}


def test_wrap_leaves_everything_else_alone():
    two = {"type": "object", "properties": {"a": {"type": "array"}, "b": {"type": "string"}}}
    scalar = {"type": "object", "properties": {"a": {"type": "string"}}}
    assert wrap_bare_array([1], two) == [1]
    assert wrap_bare_array([1], scalar) == [1]
    assert wrap_bare_array({"queries": []}, RESEARCHER_PLAN_SCHEMA) == {"queries": []}
    assert wrap_bare_array(None, RESEARCHER_PLAN_SCHEMA) is None
    assert wrap_bare_array([1], None) == [1]


# ---------------------------------------------------------------- translation chain

def test_translation_chain_is_flash_then_pro_then_billed():
    chain = transport.build_chain()
    assert [p.name for p in chain] == ["ollama-cloud", "ollama-cloud-pro", "deepseek-direct",
                                       "openrouter:deepseek", "openrouter:atlas-cloud"]
    assert chain[0].model.startswith("deepseek-v4.1-flash")
    assert chain[1].model.startswith("deepseek-v4-pro")


def test_translation_chain_without_ollama_starts_at_the_billed_providers():
    assert [p.name for p in transport.build_chain(use_ollama=False)][0] == "deepseek-direct"


def test_translation_ledger_price_is_zero_for_unknown_models():
    assert transport._ollama_ledger_usd("mystery:cloud", 10**6, 10**6) == 0.0
    assert transport._ollama_ledger_usd("deepseek-v4.1-flash:1017-cloud", 10**6, 0) in (0.15, 0.30)


# ---------------------------------------------------------------- preflight

def _credits(remaining):
    return pf.HttpResponse(200, json.dumps(
        {"data": {"total_credits": 100.0, "total_usage": 100.0 - remaining}}).encode())


def test_empty_openrouter_aborts_on_openrouter_but_only_warns_on_ollama():
    cfg = pf.load_config(REPO / "config" / "preflight.json")
    fetch = lambda *a: _credits(1.0)  # noqa: E731
    assert pf.check_openrouter_credits(cfg, fetch, {"OPENROUTER_API_KEY": "k"}).level == pf.ABORT
    r = pf.check_openrouter_credits(cfg, fetch, {"OPENROUTER_API_KEY": "k", "IW_LLM_BACKEND": "ollama"})
    assert r.level == pf.WARN and "Ollama" in r.notify
