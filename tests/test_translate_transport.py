"""Reasoning must be off on every billed translation route."""
import asyncio
from types import SimpleNamespace

from src.translate import transport


def _extra_body(provider):
    seen = {}

    async def create(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"items": []}', tool_calls=None))],
            usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1, total_tokens=2, cost=0.0),
            provider="x")

    provider._client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    asyncio.run(provider.generate("sys", "user", 0.0))
    return seen["extra_body"]


def _chain():
    return {p.name: p for p in transport.build_chain(use_ollama=False)}


def test_openrouter_routes_send_reasoning_none():
    for name in ("openrouter:deepseek", "openrouter:atlas-cloud"):
        body = _extra_body(_chain()[name])
        assert body["reasoning"] == {"effort": "none"}
        assert "thinking" not in body
        assert body["provider"]["allow_fallbacks"] is False


def test_deepseek_direct_keeps_native_thinking_switch():
    body = _extra_body(_chain()["deepseek-direct"])
    assert body["thinking"] == {"type": "disabled"}
    assert "reasoning" not in body
