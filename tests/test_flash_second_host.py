"""glm-5.3-flash gets a second attempt on other hosts, and the perspective
verify leg a DeepSeek rung, before anything ships unverified (2026-12-31)."""

import pytest

from src.agent import AgentAPIError, AgentResult
from src.hydration_phase2_fallback import HydrationPhase2WithFallback
from src.perspective_chain import PerspectiveDraftVerifyChain
from src.qa_fallback import QaAnalyzeWithFallback

SCHEMA = {"type": "object", "properties": {"x": {"type": "string"}},
          "required": ["x"], "additionalProperties": False}
OK = {"x": "ok"}
DOWN = AgentAPIError("down", status_code=503)


class Fake:
    def __init__(self, model, *answers):
        self.model, self.name, self.answers, self.calls = model, model, list(answers), 0

    async def run(self, *args, **kwargs):
        self.calls += 1
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return AgentResult(content="", structured=a, cost_usd=0.01, tokens_used=1,
                           model=self.model, provider=self.model)

    def reset_call_metrics(self):
        pass


@pytest.mark.asyncio
@pytest.mark.parametrize("wrapper", [QaAnalyzeWithFallback, HydrationPhase2WithFallback])
@pytest.mark.parametrize("first", [None, DOWN])
async def test_second_host_answers_before_the_other_family(wrapper, first):
    a, b, c = Fake("a", first), Fake("b", OK), Fake("c")
    w = wrapper(a, c, SCHEMA, second=b)
    assert (await w.run("m")).structured == OK
    assert (a.calls, b.calls, c.calls) == (1, 1, 0)
    assert w.last_provider_used == "b"
    assert w.last_cost_usd == pytest.approx(0.02 if first is None else 0.01)
    assert not getattr(w, "last_qa_fallback_used", getattr(w, "last_fallback_used", None))


@pytest.mark.asyncio
@pytest.mark.parametrize("wrapper", [QaAnalyzeWithFallback, HydrationPhase2WithFallback])
async def test_other_family_runs_once_after_both_hosts(wrapper):
    a, b, c = Fake("a", None), Fake("b", DOWN), Fake("c", OK)
    w = wrapper(a, c, SCHEMA, second=b)
    assert (await w.run("m")).structured == OK
    assert (a.calls, b.calls, c.calls) == (1, 1, 1)
    assert getattr(w, "last_qa_fallback_used", getattr(w, "last_fallback_used", None))


def _chain(*verify):
    return PerspectiveDraftVerifyChain(
        draft=Fake("draft", {"x": "draft"}), verify=verify[0], fallback=Fake("never"),
        output_schema=SCHEMA, verify_repair=verify[1], verify_fallback=verify[2])


@pytest.mark.asyncio
async def test_verify_ladder_ends_at_the_other_family():
    v = Fake("v", None), Fake("r", DOWN), Fake("f", OK)
    chain = _chain(*v)
    assert (await chain.run("m", context={})).structured == OK
    assert [x.calls for x in v] == [1, 1, 1]
    assert chain.last_verify_skipped is False
    assert chain.extra_log_fields["perspective_verify_model"] == "f"
    assert chain.extra_log_fields["perspective_verify_attempts"] == 3
    assert chain.last_model_used == "draft"        # the author, never the filter
    assert chain.last_fallback_used is False


@pytest.mark.asyncio
async def test_unverified_draft_ships_only_after_all_three():
    v = Fake("v", None), Fake("r", None), Fake("f", None)
    chain = _chain(*v)
    assert (await chain.run("m", context={})).structured == {"x": "draft"}
    assert [x.calls for x in v] == [1, 1, 1]
    assert chain.last_verify_skipped is True
    assert chain.extra_log_fields["perspective_verify_attempts"] == 3


def test_wiring(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-key-for-unit-test")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake-key-for-unit-test")
    import scripts.run as run
    agents = run.create_agents_hydrated()
    qa, p2, persp = (agents[k] for k in ("qa_analyze", "hydration_aggregator_phase2",
                                         "perspective"))
    for first, second in ((qa.primary, qa.second), (p2.primary, p2.second),
                          (persp.verify, persp.verify_repair)):
        for attr in ("model", "temperature", "max_tokens", "reasoning", "output_schema",
                     "structured_output_mode", "_extra_body_override",
                     "system_prompt_path", "instructions_path"):
            assert getattr(first, attr) == getattr(second, attr), (second.name, attr)
        assert not any("z-ai" in h for h in second._provider_routing["order"])
        assert second._provider_routing["quantizations"] == ["fp8"]
        assert second._provider_routing["allow_fallbacks"] is False
        assert len(second._provider_routing["order"]) > 1
    f = persp.verify_fallback
    assert f.model == "deepseek/deepseek-v4-pro-0813"
    assert f.instructions_path == persp.verify.instructions_path
