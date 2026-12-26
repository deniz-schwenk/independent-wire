"""Tests for Phase 2 of TASK-RESOLVE-ACTOR-ALIASES — every consumer
of the actor list reads from ``canonical_actors[]`` instead of
``final_actors[]``.

Covered consumers:

- ``PerspectiveStage`` — agent context carries ``canonical_actors``.
- ``enrich_perspective_clusters`` — cluster ``actor_ids[]`` validated
  against ``canonical_actors``; counts (``n_actors``) match the post-
  resolution membership.
- ``BiasLanguageStage`` — bias-card ``distinct_actor_count`` reads
  ``len(canonical_actors)``.
- ``WriterStage`` — agent context carries ``actors`` (canonical) and
  ``actor_aliases`` (alias mapping).
- Render Actors-Section — emits canonical entries only; aliased IDs
  do not appear.
- Render Sources-Section — per-source actor refs resolve source-side
  name variants to canonical IDs via the alias mapping.
- Non-mutation invariant: the resolver does not modify
  ``final_actors[]``.
- Resolver agent registration carries the verified Y-config
  (``temp=1.0``, ``reasoning="medium"``, ``max_tokens=66000``).
"""

from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
from typing import Any

import pytest

from src.agent import AgentResult
from src.agent_stages import (
    BiasLanguageStage,
    PerspectiveStage,
    ResolveActorAliasesStage,
    WriterStage,
    _build_bias_card_for_agent_input,
)
from src.bus import EditorAssignment, RunBus, TopicBus, WriterArticle
from src.stages.topic_stages import enrich_perspective_clusters


# ---------------------------------------------------------------------------
# Fake Agent — minimal surface for wrapper tests
# ---------------------------------------------------------------------------


class FakeAgent:
    def __init__(self, *, structured: Any = None, name: str = "fake") -> None:
        self._structured = structured
        self.name = name
        self.calls: list[dict] = []

    async def run(
        self, message: str = "", context: dict | None = None, **kwargs: Any
    ) -> AgentResult:
        self.calls.append({"message": message, "context": context or {}})
        return AgentResult(
            content="",
            structured=self._structured,
            tool_calls=[],
        )


def _run(stage, *args, **kwargs):
    return asyncio.run(stage(*args, **kwargs))


def _ro(rb: RunBus | None = None):
    return (rb or RunBus()).as_readonly()


# ---------------------------------------------------------------------------
# 1. PerspectiveStage receives canonical_actors[] in agent context
# ---------------------------------------------------------------------------


def test_perspective_stage_passes_canonical_actor_pools_to_agent():
    """Post-evidence-type migration: PerspectiveStage passes the three
    evidence-partitioned pools to the agent instead of the unified
    canonical_actors[] list."""
    fake = FakeAgent(
        structured={"position_clusters": [], "missing_positions": []}
    )
    tb = TopicBus(editor_selected_topic=EditorAssignment(title="t"))
    tb.final_sources = [
        {"id": "src-001", "country": "US", "language": "en"},
    ]
    tb.canonical_actors_stated = [
        {"id": "actor-001", "name": "Russian Defense Ministry"},
    ]
    tb.canonical_actors_reported = [
        {"id": "actor-002", "name": "An anonymous official"},
    ]
    tb.canonical_actors_mentioned = []
    stage = PerspectiveStage(fake)
    _run(stage, tb, _ro())

    ctx = fake.calls[0]["context"]
    assert "canonical_actors_stated" in ctx
    assert "canonical_actors_reported" in ctx
    assert "canonical_actors_mentioned" in ctx
    assert "canonical_actors" not in ctx, (
        "Post-migration: PerspectiveStage must read the three pools, "
        "not the unified canonical_actors list"
    )
    assert "final_actors" not in ctx
    assert len(ctx["canonical_actors_stated"]) == 1
    assert ctx["canonical_actors_stated"][0]["name"] == "Russian Defense Ministry"
    assert len(ctx["canonical_actors_reported"]) == 1
    assert ctx["canonical_actors_mentioned"] == []


def test_perspective_stage_reads_tuple_lists_canonical_actor_pools():
    from src.stage import get_stage_meta

    fake = FakeAgent(
        structured={"position_clusters": [], "missing_positions": []}
    )
    meta = get_stage_meta(PerspectiveStage(fake))
    assert "canonical_actors_stated" in meta.reads
    assert "canonical_actors_reported" in meta.reads
    assert "canonical_actors_mentioned" in meta.reads
    assert "canonical_actors" not in meta.reads
    assert "final_actors" not in meta.reads


# ---------------------------------------------------------------------------
# 2. enrich_perspective_clusters joins against canonical_actors[]
# ---------------------------------------------------------------------------


def test_enrich_clusters_validates_actor_ids_against_canonical_only():
    """An actor_id present in final_actors but NOT in canonical_actors
    (i.e. an aliased ID) must be dropped — the validator now joins
    against canonical_actors, not final_actors. ``actor_ids`` is derived
    from the sub-list union after dropping unknowns."""
    tb = TopicBus()
    tb.perspective_clusters = [
        {
            "position_label": "X",
            "source_ids": ["src-001"],
            "stated": ["actor-001", "actor-002"],
        },
    ]
    tb.final_sources = [{"id": "src-001", "country": "X", "language": "en"}]
    # final_actors carries both — the pre-resolution snapshot
    tb.final_actors = [
        {"id": "actor-001", "name": "Russian Defense Ministry"},
        {"id": "actor-002", "name": "Russia's Defense Ministry"},
    ]
    # canonical_actors carries only the canonical entry; actor-002 was
    # merged into actor-001 by the resolver
    tb.canonical_actors = [
        {"id": "actor-001", "name": "Russian Defense Ministry"},
    ]
    tb_after = _run(enrich_perspective_clusters, tb, _ro())
    cluster = tb_after.perspective_clusters[0]
    assert cluster["actor_ids"] == ["actor-001"]
    assert cluster["n_actors"] == 1


def test_enrich_clusters_n_actors_reflects_canonical_membership():
    tb = TopicBus()
    tb.perspective_clusters = [
        {
            "position_label": "X",
            "source_ids": ["src-001"],
            "stated": ["actor-001", "actor-002", "actor-003"],
        },
    ]
    tb.final_sources = [{"id": "src-001", "country": "X", "language": "en"}]
    tb.canonical_actors = [
        {"id": "actor-001", "name": "A"},
        {"id": "actor-002", "name": "B"},
        {"id": "actor-003", "name": "C"},
    ]
    tb_after = _run(enrich_perspective_clusters, tb, _ro())
    assert tb_after.perspective_clusters[0]["n_actors"] == 3


# ---------------------------------------------------------------------------
# 3. BiasLanguageStage distinct_actor_count reads canonical_actors
# ---------------------------------------------------------------------------


def test_bias_card_distinct_actor_count_reads_canonical_actors():
    tb = TopicBus(editor_selected_topic=EditorAssignment(title="t"))
    tb.qa_corrected_article = WriterArticle(summary="s", body="b")
    tb.final_sources = [{"id": "src-001", "country": "X", "language": "en"}]
    tb.perspective_clusters_synced = [
        {"id": "pc-001", "actor_ids": ["actor-001"], "source_ids": ["src-001"]},
    ]
    # final_actors has 4 (pre-resolution: includes 3 alias variants)
    tb.final_actors = [
        {"id": "actor-001", "name": "Russian Defense Ministry"},
        {"id": "actor-002", "name": "Russia's Defense Ministry"},
        {"id": "actor-003", "name": "Russian Ministry of Defense"},
        {"id": "actor-004", "name": "Putin"},
    ]
    # canonical_actors collapses the 3 alias variants into 1
    tb.canonical_actors = [
        {"id": "actor-001", "name": "Russian Defense Ministry"},
        {"id": "actor-004", "name": "Putin"},
    ]
    bc = _build_bias_card_for_agent_input(tb)
    # distinct_actor_count must reflect the canonical (post-merge) count
    assert bc["perspectives"]["distinct_actor_count"] == 2


def test_bias_language_stage_reads_canonical_actors():
    fake = FakeAgent(
        structured={
            "language_bias": {"findings": []},
            "reader_note": "n",
        }
    )
    tb = TopicBus(editor_selected_topic=EditorAssignment(title="t"))
    tb.qa_corrected_article = WriterArticle(headline="h", body="b", summary="s")
    tb.final_sources = [{"id": "src-001", "country": "X", "language": "en"}]
    tb.perspective_clusters_synced = [
        {"id": "pc-001", "actor_ids": ["actor-001"], "source_ids": ["src-001"]},
    ]
    tb.final_actors = [
        {"id": "actor-001", "name": "A"},
        {"id": "actor-002", "name": "B"},
    ]
    # Only one survives canonicalisation
    tb.canonical_actors = [{"id": "actor-001", "name": "A"}]
    stage = BiasLanguageStage(fake)
    _run(stage, tb, _ro())
    bias_card_ctx = fake.calls[0]["context"]["bias_card"]
    assert bias_card_ctx["perspectives"]["distinct_actor_count"] == 1


# ---------------------------------------------------------------------------
# 4. WriterStage receives canonical_actors[] only; actor_alias_mapping and
#    per-source actors_quoted are NOT in the Writer's substrate.
# ---------------------------------------------------------------------------


def test_writer_stage_passes_canonical_actors_and_drops_alias_residue(tmp_path: Path):
    fake = FakeAgent(
        structured={
            "headline": "H", "subheadline": "S", "body": "B",
            "summary": "Sm", "sources": [],
        }
    )
    tb = TopicBus(editor_selected_topic=EditorAssignment(title="t"))
    tb.final_sources = [
        {
            "id": "src-001",
            "country": "X",
            "language": "en",
            "actors_quoted": [{"name": "Russia's Defense Ministry"}],
        }
    ]
    tb.canonical_actors = [
        {"id": "actor-001", "name": "Russian Defense Ministry"},
    ]
    tb.actor_alias_mapping = [
        {"alias_id": "actor-002", "alias_name": "Russia's Defense Ministry",
         "canonical_id": "actor-001"},
    ]
    tb.perspective_clusters_synced = [
        {"id": "pc-001", "actor_ids": ["actor-001"], "source_ids": ["src-001"]},
    ]
    # Use a non-existent FOLLOWUP path to avoid file-system coupling.
    stage = WriterStage(fake, followup_path=tmp_path / "no-such-file.md")
    _run(stage, tb, _ro())

    ctx = fake.calls[0]["context"]
    assert "actors" in ctx
    assert ctx["actors"] == [
        {"id": "actor-001", "name": "Russian Defense Ministry"},
    ]
    # actor_aliases removed: alias-mapping audit trail is consumed only by
    # render layers, not by the Writer.
    assert "actor_aliases" not in ctx
    # Per-source actors_quoted is pre-consolidation residue and is dropped
    # from the source projection before reaching the Writer.
    assert "sources" in ctx
    for src in ctx["sources"]:
        assert "actors_quoted" not in src


def test_writer_stage_reads_tuple_excludes_actor_alias_mapping():
    from src.stage import get_stage_meta

    fake = FakeAgent()
    meta = get_stage_meta(WriterStage(fake))
    assert "canonical_actors" in meta.reads
    assert "actor_alias_mapping" not in meta.reads


# ---------------------------------------------------------------------------
# 5. Render Actors-Section emits canonical actors only
# ---------------------------------------------------------------------------


def _load_render_module():
    """Import scripts/render.py as a module (it's not on the package
    path because scripts/ is not a Python package)."""
    spec = importlib.util.spec_from_file_location(
        "scripts_render",
        Path(__file__).resolve().parents[1] / "scripts" / "render.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_actors_section_renders_canonical_only_via_actors_key():
    """Phase 2: ``tp["actors"]`` carries canonical_actors content. The
    Actors-Section builder reads ``tp["actors"]`` and therefore renders
    canonical entries only."""
    render = _load_render_module()
    tp = {
        "actors": [
            {
                "id": "actor-001",
                "name": "Russian Defense Ministry",
                "role": "Government Ministry",
                "type": "government",
                "source_ids": ["src-001"],
                "quotes": [
                    {"source_id": "src-001",
                     "position": "denies escalation",
                     "verbatim": None},
                ],
                "is_anonymous": False,
            },
        ],
        "perspectives": {
            "position_clusters": [
                {"id": "pc-001", "actor_ids": ["actor-001"],
                 "source_ids": ["src-001"]},
            ],
        },
    }
    html = render.build_actors_section(tp)
    assert 'id="actor-001"' in html
    assert "Russian Defense Ministry" in html
    # Aliased name from final_actors must NOT appear (it is not in
    # tp["actors"]).
    assert "Russia&rsquo;s Defense Ministry" not in html
    assert "Russia's Defense Ministry" not in html


def test_actors_section_emits_anonymous_marker():
    """Actors with is_anonymous=True render with the ``(anonymous)``
    italic suffix; named individuals/specific institutions do not."""
    render = _load_render_module()
    tp = {
        "actors": [
            {"id": "actor-001", "name": "Senior US officials",
             "role": "Unnamed officials", "type": "government",
             "source_ids": ["src-001"], "quotes": [],
             "is_anonymous": True},
            {"id": "actor-002", "name": "Donald Trump",
             "role": "US President", "type": "government",
             "source_ids": ["src-002"], "quotes": [],
             "is_anonymous": False},
        ],
        "perspectives": {"position_clusters": []},
    }
    html = render.build_actors_section(tp)
    # Anonymous actor carries the marker
    assert 'class="actor-anonymous"' in html
    assert "(anonymous)" in html
    # The marker must sit inside the anonymous actor's <li>, not the
    # named one. A coarse check: the markup appears once in total
    # (one anonymous actor).
    assert html.count("(anonymous)") == 1


# ---------------------------------------------------------------------------
# 6. Render Sources-Section actor-refs link to canonical anchor IDs
# ---------------------------------------------------------------------------


def test_sources_section_resolves_alias_to_canonical_anchor():
    """When a source's actors_quoted carries the alias name (e.g.
    ``Russia's Defense Ministry``), the rendered link text shows the
    canonical name (``Russian Defense Ministry``) and the anchor target
    is the canonical ``actor-NNN`` ID."""
    render = _load_render_module()
    tp = {
        "sources": [
            {
                "id": "src-001",
                "outlet": "Reuters",
                "url": "https://example.com/reuters",
                "title": "Headline",
                "country": "US",
                "language": "en",
                "summary": "...",
                "actors_quoted": [
                    {"name": "Russia's Defense Ministry"},
                ],
            },
        ],
        "actors": [
            {"id": "actor-001", "name": "Russian Defense Ministry",
             "role": "Government Ministry", "type": "government",
             "source_ids": ["src-001"], "quotes": [],
             "is_anonymous": False},
        ],
        "actor_alias_mapping": [
            {"alias_id": "actor-002",
             "alias_name": "Russia's Defense Ministry",
             "canonical_id": "actor-001"},
        ],
    }
    html = render.build_sources_section(tp)
    # Anchor target is the canonical ID
    assert 'href="#actor-001"' in html
    # Link text is the canonical name (escaped)
    assert "Russian Defense Ministry" in html


def test_sources_section_direct_canonical_name_match_still_works():
    """If a source quotes the canonical name directly (no alias
    resolution needed), the link still resolves to the canonical
    anchor."""
    render = _load_render_module()
    tp = {
        "sources": [
            {
                "id": "src-001",
                "outlet": "Reuters",
                "url": "https://example.com/reuters",
                "title": "Headline",
                "country": "US",
                "language": "en",
                "summary": "...",
                "actors_quoted": [{"name": "Donald Trump"}],
            },
        ],
        "actors": [
            {"id": "actor-001", "name": "Donald Trump",
             "role": "US President", "type": "government",
             "source_ids": ["src-001"], "quotes": [],
             "is_anonymous": False},
        ],
        "actor_alias_mapping": [],
    }
    html = render.build_sources_section(tp)
    assert 'href="#actor-001"' in html
    assert "Donald Trump" in html


# ---------------------------------------------------------------------------
# 7. Non-mutation invariant: resolver does not modify final_actors[]
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# ResolveActorAliasesStage empty-output retry — DeepSeek cache-cold mitigation
# ---------------------------------------------------------------------------


class _SequencedResolverAgent:
    def __init__(self, results: list[AgentResult]):
        self._results = list(results)
        self.name = "fake-resolver"
        self.model = "deepseek/deepseek-v4-flash"
        self.temperature = 0.5
        self.max_tokens = 160000
        self.reasoning = "none"
        self.calls: list[dict] = []

    async def run(self, message: str = "", context: dict | None = None, **kwargs):
        self.calls.append({"message": message, "context": context or {}, **kwargs})
        if not self._results:
            raise AssertionError(
                "_SequencedResolverAgent exhausted — too many calls"
            )
        return self._results.pop(0)


def _resolver_empty_result(response_id: str) -> AgentResult:
    return AgentResult(
        content="",
        structured={"aliases": [], "anonymous_flags": []},
        cost_usd=0.001,
        tokens_used=5_000,
        response_id=response_id,
        tool_calls=[],
    )


def _resolver_nonempty_result(*, response_id: str = "resp-ok") -> AgentResult:
    return AgentResult(
        content="",
        structured={
            "aliases": [
                {"alias_id": "actor-002", "canonical_id": "actor-001"},
            ],
            "anonymous_flags": ["actor-003"],
        },
        cost_usd=0.002,
        tokens_used=8_000,
        response_id=response_id,
        tool_calls=[],
    )


# Names with a MERGE CANDIDATE in them. Since TASK-ALIAS-GATE-TRIGGER the
# resolver's empty-retry path only engages when the input plausibly has
# something to merge, so a fixture of "Actor 1".."Actor N" — which genuinely has
# nothing to merge — would correctly skip every retry and make these tests
# vacuous. The first two entries are a transliteration variant pair, the shape
# this stage exists to resolve.
_RESOLVER_NAMES = [
    "Volodymyr Zelenskyy",
    "Volodymyr Zelensky",
    "Andrii Sybiha",
    "Radoslaw Sikorski",
    "Kaja Kallas",
    "Emmanuel Macron",
]


def _make_resolver_tb(n_actors: int = 4) -> TopicBus:
    tb = TopicBus()
    actors = []
    for i in range(1, n_actors + 1):
        actors.append({
            "id": f"actor-{i:03d}",
            "name": _RESOLVER_NAMES[(i - 1) % len(_RESOLVER_NAMES)],
            "role": "official",
            "type": "individual",
            "source_ids": [f"src-{i:03d}"],
            "quotes": [
                {"source_id": f"src-{i:03d}", "position": "p", "verbatim": None}
            ],
        })
    tb.final_actors = actors
    return tb


def test_resolver_retry_empty_empty_nonempty(caplog):
    import logging

    agent = _SequencedResolverAgent([
        _resolver_empty_result(response_id="resp-1"),
        _resolver_empty_result(response_id="resp-2"),
        _resolver_nonempty_result(response_id="resp-3"),
    ])
    stage = ResolveActorAliasesStage(agent)
    tb = _make_resolver_tb(n_actors=4)

    with caplog.at_level(logging.WARNING, logger="src.agent_stages"):
        tb_after = _run(stage, tb, _ro())

    # Non-empty result on attempt 3 → 1 alias merged + 1 anonymous flagged.
    assert tb_after.resolve_actor_aliases_n_attempts == 3
    assert len(agent.calls) == 3
    assert len(tb_after.actor_alias_mapping) == 1
    assert any(a.get("is_anonymous") for a in tb_after.canonical_actors)

    warns = [r for r in caplog.records if r.levelno == logging.WARNING]
    errs = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(warns) == 2
    assert errs == []
    msgs = " ".join(r.getMessage() for r in warns)
    assert "ResolveActorAliasesStage" in msgs
    assert "resp-1" in msgs and "resp-2" in msgs


def test_resolver_retry_all_three_empty_logs_error_passthrough_canonical(caplog):
    """All 3 attempts empty (with input >= 3), on a BARE agent with no
    fallback rung → the stage degrades loudly instead of reporting success.

    This test used to assert the defect. Its old contract was "the loud signal
    is the ERROR log plus resolve_actor_aliases_n_attempts on the bus, both
    observable by post-hoc audit" — and on 2026-09-14 topic 3 exactly that
    happened: ERROR logged, n_attempts=3 on the bus, `status: "success"` in
    run_stage_log.jsonl, and a dossier published with 0 of 63 actors merged.
    Nobody audits post-hoc. Since TASK-ALIAS-EMPTY-GATE the stage carries a
    machine-readable degradation report that the runner turns into
    `status: "degraded"` and the publish-time gate fires on.

    The pass-through behaviour itself is unchanged and deliberate: the
    unmerged canonical_actors set is a worse dossier, not a broken one, so the
    stage still writes it rather than raising."""
    import logging

    agent = _SequencedResolverAgent([
        _resolver_empty_result(response_id="resp-1"),
        _resolver_empty_result(response_id="resp-2"),
        _resolver_empty_result(response_id="resp-3"),
    ])
    stage = ResolveActorAliasesStage(agent)
    tb = _make_resolver_tb(n_actors=5)

    with caplog.at_level(logging.WARNING, logger="src.agent_stages"):
        tb_after = _run(stage, tb, _ro())

    assert tb_after.resolve_actor_aliases_n_attempts == 3
    assert len(agent.calls) == 3
    # No merges → canonical_actors equals the pre-resolution actor set
    # (each entry gets sanitized into a canonical_record shape but no
    # alias was applied).
    assert len(tb_after.canonical_actors) == 5
    assert tb_after.actor_alias_mapping == []
    assert all(not a.get("is_anonymous") for a in tb_after.canonical_actors)

    warns = [r for r in caplog.records if r.levelno == logging.WARNING]
    errs = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(warns) == 2
    assert len(errs) == 2          # exhaustion, then the degradation marker
    assert "all 3 attempts" in errs[0].getMessage()
    assert "ResolveActorAliasesStage" in errs[0].getMessage()
    # This fake agent is a bare Agent, so the escalation step has no rung to
    # reach for and says so rather than failing silently.
    assert "no fallback rung" in errs[0].getMessage()

    # The part that was missing on 2026-09-14: a machine-readable report.
    assert stage.last_degraded is True
    assert "no aliases resolved across 5 actors" in stage.last_degraded_reason
    # And the announcement is no longer a dead promise.
    joined = " ".join(r.getMessage() for r in caplog.records)
    assert "downstream gate will fire loud" not in joined


def test_resolver_retry_non_empty_first_call_no_retry(caplog):
    import logging

    agent = _SequencedResolverAgent([
        _resolver_nonempty_result(response_id="resp-ok"),
    ])
    stage = ResolveActorAliasesStage(agent)
    tb = _make_resolver_tb(n_actors=4)

    with caplog.at_level(logging.WARNING, logger="src.agent_stages"):
        tb_after = _run(stage, tb, _ro())

    assert tb_after.resolve_actor_aliases_n_attempts == 1
    assert len(agent.calls) == 1

    warns = [r for r in caplog.records if r.levelno == logging.WARNING]
    errs = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert warns == []
    assert errs == []


def test_resolver_does_not_mutate_final_actors():
    """``ResolveActorAliasesStage`` is non-destructive on
    ``final_actors[]``. The pre-resolution snapshot survives the
    stage byte-identical so it remains usable as the audit artifact."""
    fake = FakeAgent(
        structured={
            "aliases": [
                {"alias_id": "actor-002", "canonical_id": "actor-001"},
            ],
            "anonymous_flags": [],
        }
    )
    tb = TopicBus()
    tb.final_actors = [
        {"id": "actor-001", "name": "Russian Defense Ministry",
         "role": "Government Ministry", "type": "government",
         "source_ids": ["src-001"],
         "quotes": [{"source_id": "src-001", "position": "p", "verbatim": None}]},
        {"id": "actor-002", "name": "Russia's Defense Ministry",
         "role": "Government Ministry", "type": "government",
         "source_ids": ["src-002"],
         "quotes": [{"source_id": "src-002", "position": "p", "verbatim": None}]},
    ]
    pre = [dict(a) for a in tb.final_actors]
    pre = [
        {**a, "source_ids": list(a["source_ids"]),
         "quotes": [dict(q) for q in a["quotes"]]}
        for a in tb.final_actors
    ]

    stage = ResolveActorAliasesStage(fake)
    tb_after = _run(stage, tb, _ro())

    assert tb_after.final_actors == pre, (
        "final_actors[] must be byte-identical to the pre-resolution "
        "snapshot — the resolver is non-destructive."
    )
    # The merge happened on canonical_actors, not on final_actors.
    assert len(tb_after.canonical_actors) == 1
    assert len(tb_after.actor_alias_mapping) == 1


# ---------------------------------------------------------------------------
# 8. Resolver Y-config: scripts/run.py registration
# ---------------------------------------------------------------------------


def test_resolver_agent_registration_carries_y_config():
    """Production registration ships the post-swap config on the PRIMARY:
    channel A via ``_flash_primary``, ``reasoning="low"``,
    ``max_tokens=16000`` (TASK-FLASH-0731-SWAP, 2026-08-24; 16000 replaced a
    first-draft 8000 on review — that value was 1.19x this stage's observed
    worst completion and the only row under the repo's 2x convention).

    History this guard has tracked: the pre-Wave-2 Gemini Y-config
    (``temperature=1.0`` + ``reasoning="medium"``) → Wave-2 Sweep #2's
    ``deepseek/deepseek-v4-flash`` + ``reasoning="none"`` (a7130dd) →
    ``max_tokens`` 160000 → 4000 (TASK-FLASH-PIN-REPAIR) → today's
    v4-flash-0731 on api.deepseek.com at ``low`` → the first-party
    ``deepseek/deepseek-v4.1-flash`` on OpenRouter at ``low``, with
    api.deepseek.com demoted to the transport rung (TASK-FLASH-CHANNEL-PIN,
    2026-09-18). The level string did not move with the channel: measured
    paired on frozen inputs, the literal level tracks the old channel-C spend
    on v4.1 while the T2d-era "equivalent" level does not
    (scratch/audit/flash-channel-pin/probe/probe.jsonl).

    ``reasoning`` moved "none" → "low" deliberately and against Wave-2's
    finding that this extraction-class role gains nothing from reasoning:
    that held for the OLD weights. On 0731, T2b §2.2 scored medium at +1.150
    per pair against control where "none" managed +0.500, and channel C's
    ``low`` is the calibrated equivalent of channel A's ``medium`` (T2d §1.3,
    9/9 inputs, ratio 1.10). So the guard now asserts ``reasoning="low"``, and
    still guards the *primary* sub-block against a revert to the Gemini
    Y-config, where such a revert would land."""
    run_py = (
        Path(__file__).resolve().parents[1] / "scripts" / "run.py"
    ).read_text(encoding="utf-8")
    # Locate the resolve_actor_aliases registration block (now wrapped).
    needle = '"resolve_actor_aliases": FlashStageWithFallback('
    start = run_py.find(needle)
    assert start != -1, "resolve_actor_aliases registration not found"
    # Slice to the next registration so we don't catch neighboring blocks
    # (the commented-out "perspective": Agent( sentinel is a stable anchor).
    after = run_py.find('"perspective": ', start)
    assert after > start
    block = run_py[start:after]

    # The primary sub-block carries the post-swap channel-A config. The model
    # id and the pin now live in the _flash_primary helper, so the per-stage
    # assertions are the ones the call site actually sets.
    primary = block[block.find("primary=_flash_primary("):block.find("fallback=")]
    assert "_flash_primary(" in block
    assert 'reasoning="low"' in primary
    assert "max_tokens=16000," in primary
    # ... and must NOT have reverted to the deprecated Gemini Y-config, nor to
    # the retired fp8 route.
    assert "google/gemini-3-flash-preview" not in primary
    assert "temperature=1.0" not in primary
    assert 'reasoning="medium"' not in primary
    assert "DEEPSEEK_V4_FLASH_FP8_ROUTING" not in primary

    # The fallback is the shared channel-C transport rung (built by
    # _flash_transport_fallback — the undated alias and the direct-API provider
    # live there), at this stage's own level.
    fallback = block[block.find("fallback="):]
    assert "_flash_transport_fallback(" in fallback
    assert 'reasoning="low"' in fallback
    assert "max_tokens=16000," in fallback
    assert 'fallback_marker_key="resolve_actor_aliases_fallback_used"' in block


def test_anonymous_flag_is_not_inherited_from_an_alias():
    """"Kremlin spokesman" (flagged) -> "Dmitry Peskov" (named)."""
    agent = _SequencedResolverAgent([AgentResult(
        content="",
        structured={"aliases": [{"alias_id": "actor-002", "canonical_id": "actor-001"}],
                    "anonymous_flags": ["actor-002", "actor-003"]},
        cost_usd=0.0, tokens_used=1, response_id="r", tool_calls=[])])
    tb_after = _run(ResolveActorAliasesStage(agent), _make_resolver_tb(n_actors=4), _ro())
    flags = {a["id"]: a["is_anonymous"] for a in tb_after.canonical_actors}
    assert flags == {"actor-001": False, "actor-003": True, "actor-004": False}
