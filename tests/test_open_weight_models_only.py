"""Owner rule, 2026-12-28: no Anthropic model anywhere in the pipeline."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from src.agent import Agent
from src.ollama_backend import GLM_FLAGSHIP, MODEL_MAP, _iter_agent_slots

ROOT = Path(__file__).resolve().parents[1]
CLOSED = re.compile(r"anthropic|claude|openai|gpt-|gemini", re.I)
# Gemini, but only for the opt-in build_production_stages_llm_assignment();
# neither production stage list runs it.
NOT_RUN = {"assign_clusters"}


def _agents(monkeypatch, factory) -> list[Agent]:
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-key-for-unit-test")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake-key-for-unit-test")
    import scripts.run as run
    tree = getattr(run, factory)()
    return [a for _, _, a, _ in _iter_agent_slots(tree, "agents", set())]


@pytest.mark.parametrize("factory", ["create_agents", "create_agents_hydrated"])
def test_every_agent_runs_on_open_weights(monkeypatch, factory):
    agents = _agents(monkeypatch, factory)
    assert len(agents) > 15
    bad = {a.name: a.model for a in agents
           if CLOSED.search(a.model) and a.name not in NOT_RUN}
    assert not bad


def test_glm_and_deepseek_protect_each_other(monkeypatch):
    by_name = {a.name: a.model for a in _agents(monkeypatch, "create_agents_hydrated")}
    for stage in ("editor", "writer", "perspective", "qa_analyze", "bias_judge",
                  "hydration_aggregator_phase2"):
        assert by_name[stage].startswith("z-ai/"), stage
        assert by_name[f"{stage}_fallback"].startswith("deepseek/"), stage
    assert by_name["researcher_hydrated_plan"].startswith("deepseek")
    assert by_name["researcher_hydrated_plan_incumbent"].startswith("z-ai/")


def test_flagship_glm_stages_run_the_newest_version(monkeypatch):
    """Owner rule: always the newest model. OpenRouter and Ollama agree."""
    for a in _agents(monkeypatch, "create_agents_hydrated"):
        if a.model.startswith("z-ai/") and "flash" not in a.model:
            assert a.model == f"z-ai/{GLM_FLAGSHIP}", a.name


def test_no_anthropic_model_id_is_configured():
    source = (ROOT / "scripts" / "run.py").read_text(encoding="utf-8")
    assert not re.search(r'model\s*=\s*"(anthropic/|claude)', source)
    assert not any(CLOSED.search(model) for model, _ in MODEL_MAP.values())
