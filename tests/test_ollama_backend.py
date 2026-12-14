"""Tests for the Ollama-Cloud sister backend (src/ollama_backend.py). No network."""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

import src.ollama_backend as ob
import src.schemas as schemas
from src.agent import Agent, AgentAPIError, AgentError

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.setenv("OLLAMA_API_KEY", "test-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "disabled-sister")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "disabled-sister")
    monkeypatch.setenv("IW_OLLAMA_CALL_LOG", str(tmp_path / "calls.jsonl"))
    ob._SPEND["usd"] = 0.0
    ob._SEMAPHORES.clear()
    yield


def _agent(tmp_path, **kw) -> Agent:
    sp = tmp_path / "S.md"
    ip = tmp_path / "I.md"
    sp.write_text("system")
    ip.write_text("instructions")
    args = dict(name="writer", model="z-ai/glm-5.2", system_prompt_path=str(sp),
                instructions_path=str(ip), reasoning="xhigh")
    args.update(kw)
    return Agent(**args)


SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["label", "items"],
    "properties": {
        "label": {"type": "string", "enum": ["a", "b"]},
        "score": {"type": "integer", "minimum": 1},
        "items": {"type": "array", "minItems": 1, "items": {
            "type": "object", "additionalProperties": False, "required": ["n"],
            "properties": {"n": {"type": ["string", "null"]}}}},
    },
}


# --- mapping ---------------------------------------------------------------------

@pytest.mark.parametrize("r,t", [
    (None, False), ("none", False), ("minimal", "low"), ("low", "low"),
    ("medium", "medium"), ("high", "high"), ("xhigh", "max"), ("max", "max"),
    ({"enabled": True}, True), ({"enabled": True, "effort": "high"}, "high"),
])
def test_reasoning_to_think(r, t):
    assert ob.reasoning_to_think(r) == t


def test_unknown_reasoning_refused():
    with pytest.raises(AgentError):
        ob.reasoning_to_think("ultra")


def test_invalid_think_refused(tmp_path):
    with pytest.raises(AgentError, match="accept"):
        ob.OllamaAgent.from_agent(_agent(tmp_path), "glm-5.4", "xhigh")


def test_all_think_values_in_map_are_allowed():
    for _, think in ob.MODEL_MAP.values():
        assert think is None or think in ob.ALLOWED_THINK


# --- schema validation -------------------------------------------------------------

def test_schema_errors_valid():
    assert ob.schema_errors({"label": "a", "items": [{"n": None}]}, SCHEMA) == []


def test_schema_errors_catches_everything():
    bad = {"label": "delta", "score": 0, "items": [], "colour": "red"}
    errs = ob.schema_errors(bad, SCHEMA)
    text = " | ".join(errs)
    assert "not in allowed values" in text
    assert "minimum" in text
    assert "at least 1" in text
    assert "'colour' is not allowed" in text


def test_schema_errors_nested_and_types():
    errs = ob.schema_errors({"label": "a", "items": [{"n": 3, "x": 1}, {}]}, SCHEMA)
    text = " | ".join(errs)
    assert "$.items[0].n: expected type" in text
    assert "$.items[0]: field 'x' is not allowed" in text
    assert "$.items[1]: missing required field 'n'" in text


def test_bool_is_not_integer():
    s = {"type": "integer"}
    assert ob.schema_errors(True, s)
    assert ob.schema_errors(1.5, s)
    assert ob.schema_errors(2, s) == []


def test_every_production_schema_is_fully_validatable():
    found = 0
    for name in dir(schemas):
        val = getattr(schemas, name)
        if name.endswith("_SCHEMA") and isinstance(val, dict):
            ob.assert_schema_supported(val)
            found += 1
    assert found >= 10


def test_unsupported_keyword_refused():
    with pytest.raises(AgentError, match="anyOf"):
        ob.assert_schema_supported({"type": "object", "anyOf": []})


# --- pricing ---------------------------------------------------------------------

def test_price_window():
    assert ob.ollama_price_window(datetime(2026, 12, 4, 5, 0, tzinfo=timezone.utc)) == "offpeak"
    assert ob.ollama_price_window(datetime(2026, 12, 4, 13, 0, tzinfo=timezone.utc)) == "peak"
    assert ob.ollama_price_window(datetime(2026, 12, 5, 13, 0, tzinfo=timezone.utc)) == "offpeak"


def test_cost_offpeak_halves_deepseek_only():
    night = datetime(2026, 12, 4, 5, 0, tzinfo=timezone.utc)
    noon = datetime(2026, 12, 4, 13, 0, tzinfo=timezone.utc)
    assert ob.ollama_cost_usd("deepseek-v4.1-flash:1017", 1_000_000, 0, night) == pytest.approx(0.15)
    assert ob.ollama_cost_usd("deepseek-v4.1-flash:1017", 1_000_000, 0, noon) == pytest.approx(0.30)
    assert ob.ollama_cost_usd("glm-5.4", 0, 1_000_000, night) == pytest.approx(4.40)


def test_unpriced_model_refused():
    with pytest.raises(AgentError):
        ob.ollama_cost_usd("kimi-k3", 1, 1)


def test_every_mapped_model_is_priced():
    for model, _ in ob.MODEL_MAP.values():
        ob.ollama_cost_usd(model, 1, 1)


# --- full tree conversion ------------------------------------------------------------

def _load_run_module():
    sys.path.insert(0, str(ROOT / "scripts"))
    import run  # noqa: WPS433
    return run


@pytest.mark.parametrize("factory", ["create_agents", "create_agents_hydrated"])
def test_whole_tree_converted(factory):
    run = _load_run_module()
    agents = getattr(run, factory)()
    ob.convert_agents_to_ollama(agents)
    leftovers = [p for _, _, a, p in ob._iter_agent_slots(agents, "agents", set())
                 if not isinstance(a, ob.OllamaAgent)]
    assert leftovers == []
    names = {a.name for _, _, a, _ in ob._iter_agent_slots(agents, "agents", set())}
    assert names <= set(ob.MODEL_MAP)
    # flagship stages moved to the newest GLM
    found = {a.name: a for _, _, a, _ in ob._iter_agent_slots(agents, "agents", set())}
    assert found["writer"].model == "glm-5.4" and found["writer"].think == "max"
    assert found["editor"].model == "glm-5.4"


def test_unmapped_agent_refused(tmp_path):
    with pytest.raises(AgentError, match="no MODEL_MAP"):
        ob.convert_agents_to_ollama({"x": _agent(tmp_path, name="mystery")})


def test_runswitch_unset_is_noop(monkeypatch):
    run = _load_run_module()
    monkeypatch.delenv("IW_LLM_BACKEND", raising=False)
    sentinel = {"a": 1}
    assert run._maybe_convert_to_ollama(sentinel, run.logging.getLogger()) is sentinel


def test_runswitch_unknown_value_aborts(monkeypatch):
    run = _load_run_module()
    monkeypatch.setenv("IW_LLM_BACKEND", "openrouter2")
    with pytest.raises(SystemExit):
        run._maybe_convert_to_ollama({}, run.logging.getLogger())


# --- run(): schema retries, fallback signal, budget, concurrency ----------------------

def _fake_chat(responses, record=None):
    it = iter(responses)

    async def chat(self, messages):
        if record is not None:
            record.append(json.loads(json.dumps(messages)))
        return {"_content": next(it), "prompt_eval_count": 100, "eval_count": 50,
                "done_reason": "stop"}
    return chat


@pytest.mark.asyncio
async def test_prose_wrapped_json_is_extracted(tmp_path, monkeypatch):
    a = ob.OllamaAgent.from_agent(_agent(tmp_path, output_schema=SCHEMA), "glm-5.4", "max")
    monkeypatch.setattr(ob.OllamaAgent, "_chat", _fake_chat(
        ['Sure! Here it is:\n```json\n{"label": "a", "items": [{"n": "x"}]}\n```']))
    res = await a.run("go")
    assert res.structured == {"label": "a", "items": [{"n": "x"}]}
    assert a.last_schema_retries == 0


@pytest.mark.asyncio
async def test_corrective_retry_then_valid(tmp_path, monkeypatch):
    sent = []
    a = ob.OllamaAgent.from_agent(_agent(tmp_path, output_schema=SCHEMA), "glm-5.4", "max")
    monkeypatch.setattr(ob.OllamaAgent, "_chat", _fake_chat([
        '{"label": "delta", "items": [{"n": "x"}]}',
        '{"label": "b", "items": [{"n": "x"}]}',
    ], sent))
    res = await a.run("go")
    assert res.structured["label"] == "b"
    assert a.last_schema_retries == 1
    # the schema reached the prompt, the violation reached the retry
    assert "Output format (mandatory)" in sent[0][0]["content"]
    assert "'delta' not in allowed values" in sent[1][-1]["content"]
    log = [json.loads(l) for l in Path(tmp_path / "calls.jsonl").read_text().splitlines()]
    assert log[-1]["first_try_valid"] is False and log[-1]["final_valid"] is True


@pytest.mark.asyncio
async def test_persistently_invalid_returns_none(tmp_path, monkeypatch):
    a = ob.OllamaAgent.from_agent(_agent(tmp_path, output_schema=SCHEMA), "glm-5.4", "max")
    monkeypatch.setattr(ob.OllamaAgent, "_chat", _fake_chat(["no json at all"] * 3))
    res = await a.run("go")
    assert res.structured is None
    assert a.last_schema_valid is False
    assert res.tokens_used == 3 * 150


@pytest.mark.asyncio
async def test_cost_accumulates_and_budget_stops(tmp_path, monkeypatch):
    monkeypatch.setenv("IW_OLLAMA_RUN_BUDGET_USD", "0.0")
    a = ob.OllamaAgent.from_agent(_agent(tmp_path, output_schema=SCHEMA), "glm-5.4", "max")
    with pytest.raises(AgentAPIError, match="budget"):
        await a._chat([{"role": "user", "content": "x"}])


@pytest.mark.asyncio
async def test_semaphore_caps_concurrency(monkeypatch):
    monkeypatch.setenv("IW_OLLAMA_MAX_CONCURRENCY", "3")
    active = {"now": 0, "peak": 0}

    async def job():
        async with ob._semaphore():
            active["now"] += 1
            active["peak"] = max(active["peak"], active["now"])
            await asyncio.sleep(0.01)
            active["now"] -= 1

    await asyncio.gather(*[job() for _ in range(12)])
    assert active["peak"] == 3


def test_tools_refused(tmp_path):
    a = _agent(tmp_path)
    a.tools = [object()]
    with pytest.raises(AgentError, match="tools"):
        ob.OllamaAgent.from_agent(a, "glm-5.4", "max")
