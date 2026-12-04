#!/usr/bin/env python3
"""Independent Wire — Run the daily pipeline."""

import argparse
import asyncio
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

# Repo root for resolving paths
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.agent import Agent
from src.bias_composite import BiasComposite
from src.editor_fallback import EditorWithFallback
from src.hydration_phase2_fallback import HydrationPhase2WithFallback
from src.flash_stage_fallback import FlashStageWithFallback
from src.planner_fallback import PlannerWithFallbackLadder
from src.perspective_chain import PerspectiveDraftVerifyChain
# Retained import: the rollback path documented on the perspective entry
# reinstates the Sonnet-5 wrapper in a single edit, and its tests still run.
from src.perspective_fallback import PerspectiveWithFallback  # noqa: F401
from src.qa_fallback import QaAnalyzeWithFallback
from src.writer_fallback import WriterWithFallback
from src.runner.runner import PipelineRunner, degraded_stage_rows, lost_topic_rows
from src.runner.stage_lists import (
    build_hydrated_stages,
    build_production_stages,
    hydrated_stage_names,
    production_stage_names,
)
from src.schemas import (
    BIAS_CANDIDATES_SCHEMA,
    BIAS_JUDGE_SCHEMA,
    CLUSTER_ASSIGNMENT_SCHEMA,
    CONSOLIDATOR_SCHEMA,
    CURATOR_TOPIC_DISCOVERY_SCHEMA,
    EDITOR_SCHEMA,
    HYDRATION_PHASE1_SCHEMA,
    HYDRATION_PHASE2_SCHEMA,
    PERSPECTIVE_SCHEMA,
    QA_ANALYZE_SCHEMA,
    RESEARCHER_ASSEMBLE_SCHEMA,
    RESEARCHER_PLAN_SCHEMA,
    RESOLVE_ACTOR_ALIASES_SCHEMA,
    WRITER_SCHEMA,
)
from src.tools import web_search_tool


# --- DeepSeek fp8 quantization pin — RETIRED 2026-08-31 -----------------------
# DEEPSEEK_V4_PRO_FP8_ROUTING is GONE (TASK-DSV4-SWAPS-BUNDLE). It pinned the
# deepseek-v4-pro stages to fp8-verified providers because fp4 quantization
# causes fabrications in DeepSeek V4 (QA-stage eval;
# docs/DEEPSEEK-FP8-PIN-2026-07.md). Its last three users —
# `consolidator`, `hydration_aggregator_phase1` and the bias
# `bias_candidate_extractor` — moved to v4-flash-0731 on 2026-08-31, which
# runs full precision on the vendor's own endpoint and on OpenRouter's pin to
# that endpoint. No stage runs deepseek-v4-pro any more, so the constant was
# deleted rather than left to rot; the fp4 hazard it guarded is not reachable
# from a route that never leaves DeepSeek. tests/test_agent_provider_routing.py
# asserts it stays gone — a reintroduced pro fp8 pin would mean a swap was
# partially reverted.
#
# --- DeepSeek-flash channel routing (TASK-FLASH-CHANNEL-PIN) -----------------
# DEEPSEEK_V4_FLASH_FP8_ROUTING is GONE since 2026-08-24: the six flash stages
# run full precision on the vendor's own flash line, reached two ways.
# Evidence for the channel work: docs/evals/dsv4-0731/{T2,T2B,T2D}-REPORT.md.
#
# The two rungs SWAPPED ROLES on 2026-09-18 (TASK-FLASH-CHANNEL-PIN):
#
#   primary  channel A — OpenRouter pinned to the vendor's own endpoint, on
#            `deepseek/deepseek-v4.1-flash`. Pinned identity, measured cost.
#   rung 2   channel C — api.deepseek.com direct, on the vendor's single
#            undated flash alias. Different transport, unpriced.
#
# Why. Channel C's flash id is an ALIAS, and the vendor rolled it between the
# 2026-09-09 and 2026-09-10 production runs (server echo `deepseek-v4-flash` ->
# `deepseek-flash`). From then until 2026-09-18 every one of the ~27-30 flash
# calls a run makes ran an unverified build — probably v4.1 — and booked $0.00,
# because the served alias is absent from DEEPSEEK_DIRECT_PRICES; the price
# tripwire in src/agent.py fired on every call. Moving the primary to the
# first-party OpenRouter endpoint names the build the vendor already rolled and
# restores both pinned identity and per-call cost. It is a named substitution,
# not a model choice — see `_flash_primary`.
#
# Keeping channel C as rung 2 is the other half of the change: with the primary
# on channel A, the OLD rung 2 (also channel A, same id, same pin) would have
# made the ladder two rungs on one route, which protects against nothing.
#
# Channel A pin. Shared with the planner ladder's rung 2
# (`deepseek/deepseek-v4-pro-0813`, whose vendor endpoint is still listed).
# Two deliberate departures from every other pin in this file:
#   * NO `quantizations` filter. The DeepSeek endpoint reports quantization
#     "unknown"; an fp8 (or any) filter excludes it and the call 404s with
#     "No endpoints found" (T2b 1.1).
#   * The agents carry `structured_output_mode="json_object"`. This endpoint
#     declares no `structured_outputs`, so Agent's default strict-schema path
#     would send a `json_schema` response_format AND set
#     `require_parameters: true` — and the combination filters this very
#     endpoint out of the route (404, verified again 2026-08-31). It is the
#     unsupported PARAMETER that excludes it, not the flag: with
#     `json_object`, `require_parameters: true` routes and answers normally.
#     Schema conformance is enforced locally instead, by
#     FlashStageWithFallback.
# `allow_fallbacks: false` keeps the fail-loud contract: this is the vendor's
# own endpoint or nothing, never a third-party host of the same id. Note what
# that contract cost on 2026-09-10 and why it is still right: when the vendor
# retired its 0731 endpoint the pin resolved to the empty set and 404'd rather
# than quietly dropping to one of the 28 surviving third-party hosts. The fix
# for that is naming the live id here — not loosening the pin. That contract
# now guards the PRIMARY path, where it matters most.
DEEPSEEK_NATIVE_ROUTING = {
    "order": ["deepseek"],
    "allow_fallbacks": False,
}

# max_tokens for the three stages TASK-FLASH-0731-SWAP moved (the sibling
# stages added later by TASK-DSV4-SWAPS-BUNDLE carry their own values at their
# registrations; all six share the helpers below) (TASK-FLASH-0731-SWAP,
# superseding the fp8-era table from TASK-FLASH-PIN-REPAIR). The old ceiling
# arithmetic is gone with the pin: channel C's ceiling is 393 216 and channel
# A's is 384 000, so no pinned provider constrains these values any more. What
# remains is the >= 2x-worst-observed rule, measured on the SAME captured
# production inputs at the SAME operating point (T2d Part B, n = 6..18 real
# calls per row; T2b dsn-med for the channel-A column):
#
#   stage                    channel  effort  worst obs.  set to    headroom
#   curator_topic_discovery  C        medium      27 504  128 000     4.65x
#   researcher_assemble      C        low         61 573* 128 000     2.08x
#   resolve_actor_aliases    C        low          6 719   16 000     2.38x
#   curator (A fallback)     A        medium      38 949  128 000     3.29x
#   assemble (A fallback)    A        medium      38 418  128 000     3.33x
#   resolve  (A fallback)    A        medium       6 701   16 000     2.39x
#
#   * assemble's worst is measured at `medium`, the higher of the two shadow
#     arms, so 128 000 covers whichever effort the shadow phase selects.
#
# resolve shipped at 8 000 in the first draft of this change — the swap task's
# specified value, and the one row that fell BELOW the 2x convention at 1.19x
# over a 9-call worst of 6 719. Raised to 16 000 (2.38x) on review, which also
# makes the primary and its channel-A fallback agree. The failure mode it
# removes is cheap but real and self-inflicted: an overrun truncates, fails
# local validation, and burns a fallback call rather than dropping the topic,
# so the old value traded a fallback's cost and latency against tokens that
# are only billed if generated. `resolve_actor_aliases_fallback_used` in
# run_stage_log.jsonl remains the instrument if the tail turns out longer than
# 9 calls could show.
#
# Tight caps remain worth having for a second reason, unchanged from the fp8
# era: the 2026-08-23 probes caught a degenerate repetition runaway (one source
# emitted 127x, finish_reason "length"). A runaway produces no usable output at
# ANY ceiling, so the cap's job is to end it quickly and loudly.
#
# The values are set inline at each of the three registrations below.

# --- GLM-5.2 fp8 pin for writer (TASK-WRITER-SWAP-GLM) -----------------------
# The writer eval (docs/WRITER-STAGE-MODEL-EVAL-2026-07.md, FINAL section) ran
# GLM-5.2 @ xhigh under exactly this pin — the same three fp8 providers verified
# for GLM strict structured outputs with >= the 120000 completion-budget floor
# (docs/GLM-PROVIDER-VERIFICATION-2026-07.md). Kept as a separate named constant
# so stages can diverge independently — which is exactly what happened: the qa
# and hydration-phase-2 pins that used to sit beside this one are gone with
# their glm-5.2 primaries (TASK-SWAP-FM-BUNDLE). Writer and editor stay on
# glm-5.2 and keep theirs.
# ``allow_fallbacks:false`` + ``quantizations:["fp8"]`` fail LOUD rather than
# dropping to an unverified/fp4 provider.
GLM_5_2_WRITER_FP8_ROUTING = {
    "order": ["baidu/fp8", "venice/fp8"],
    "allow_fallbacks": False,
    "quantizations": ["fp8"],
}

# Editor GLM-5.2 fp8 pin (TASK-EDITOR-SWAP-GLM). Same three providers as the
# writer pin — all re-probed under EDITOR_SCHEMA in the eval — but named
# separately so a per-stage divergence never requires editing another stage's
# routing.
GLM_5_2_EDITOR_FP8_ROUTING = {
    "order": ["baidu/fp8", "venice/fp8"],
    "allow_fallbacks": False,
    "quantizations": ["fp8"],
}

# --- Z.AI pin for the perspective chain (TASK-PERSPECTIVE-SWAP) --------------
# Both legs of the perspective chain (glm-5.3 draft, glm-5.3-flash verify) run
# under this pin, which is the pin every T4 arm ran under from Phase A onward:
# ``order: ["z-ai"]`` + ``allow_fallbacks: false``. Deliberately NO
# ``quantizations`` filter and NO ``require_parameters`` — unlike the GLM-5.2
# fp8 pins above, this is a first-party vendor route, and Phase A established
# empirically that the Z.AI endpoint exposes no strict ``json_schema``
# (`scratch/eval/t4-perspective/REPORT.md` Phase 0: "strict json_schema: no" for
# both models). Both agents therefore run at ``structured_output_mode=
# "json_object"``, which is also what keeps ``require_parameters: true`` off the
# wire — that flag is exactly what would filter this schema-less endpoint out of
# its own route. The schema is enforced locally instead, by the parser chain and
# then by PerspectiveDraftVerifyChain's validity check on every leg.
# ``allow_fallbacks: false`` fails LOUD into the chain's ladder rather than
# silently serving glm-5.3 from an unverified third-party host.
GLM_5_3_PERSPECTIVE_ZAI_ROUTING = {
    "order": ["z-ai"],
    "allow_fallbacks": False,
}

# Same pin, same reasoning, for the bias judge (TASK-BIASJUDGE-SWAP). Kept as a
# SEPARATE constant rather than shared with the perspective chain: the two
# stages were evaluated independently (T4 vs T5b) and either may be repinned
# without dragging the other along. Contents are identical today by
# coincidence of both landing on the same vendor endpoint, not by dependency.
GLM_5_3_BIAS_JUDGE_ZAI_ROUTING = {
    "order": ["z-ai"],
    "allow_fallbacks": False,
}

# --- Z.AI pins for the glm-5.3-flash stages (TASK-SWAP-FM-BUNDLE) ------------
# Same first-party vendor route as the perspective and bias-judge pins above,
# and for the same reasons: no ``quantizations`` filter and no
# ``require_parameters`` (both agents run ``structured_output_mode=
# "json_object"``, which is what keeps that flag off the wire — it is exactly
# what would filter this schema-less endpoint out of its own route).
#
# This replaces an fp8 pin across THIRD-PARTY hosts (Baidu/Ambient/Venice for
# qa, Baidu/Venice/StreamLake for phase2) with the vendor's own endpoint, so the
# strict-json_schema decoding those hosts provided is gone. That is safe here
# and not an oversight: QaAnalyzeWithFallback and HydrationPhase2WithFallback
# both validate every response against the LIVE output_schema
# (src/qa_fallback.py::qa_output_is_schema_valid) and fall back on a miss, and
# every eval arm behind this swap ran at exactly this operating point.
#
# Separate constants per stage, following the convention above: the two were
# evaluated separately and either may be repinned without dragging the other.
GLM_5_3_FLASH_QA_ZAI_ROUTING = {
    "order": ["z-ai"],
    "allow_fallbacks": False,
}

GLM_5_3_FLASH_HYDRATION_P2_ZAI_ROUTING = {
    "order": ["z-ai"],
    "allow_fallbacks": False,
}


def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _flash_primary(
    *,
    name: str,
    system_prompt_path: str,
    instructions_path: str,
    reasoning: str,
    max_tokens: int,
    output_schema: dict,
    temperature: float = 0.5,
) -> Agent:
    """Channel A — the PRIMARY for a flash stage: OpenRouter pinned to the
    vendor's own endpoint, on ``deepseek/deepseek-v4.1-flash``
    (TASK-FLASH-CHANNEL-PIN, 2026-09-18).

    **This is a named substitution, not a model choice.** Until now these six
    stages ran channel C (``api.deepseek.com`` direct) on the vendor's single
    undated flash alias. The vendor ROLLED that alias between the 2026-09-09
    and 2026-09-10 runs (server echo ``deepseek-v4-flash`` -> ``deepseek-flash``)
    and has served an unverified build behind it ever since — probably v4.1,
    unpinnable by construction, and absent from the direct-API price table, so
    every one of the ~27-30 flash calls a run makes booked $0.00 and tripped the
    price tripwire. Naming ``deepseek/deepseek-v4.1-flash`` here does not change
    what serves the pipeline; it states in the config what the vendor already
    rolled, and restores two things the alias took away: a PINNED IDENTITY that
    ``model_used`` can be checked against, and a MEASURED cost on every call.

    What this does not do: it is not backed by a quality eval for these six
    stages. The five-stage probe on frozen 2026-09-18 inputs
    (``scratch/audit/flash-channel-pin/probe/probe.jsonl``) shows same-shaped,
    schema-valid output at each stage's own level, which establishes parity of
    plumbing, not of judgement.

    ``reasoning`` stays each stage's CURRENT level string, unchanged, and is
    passed per stage. The T2d-era note that channel A and channel C levels are
    not interchangeable (``A-medium`` == ``C-low``) was measured on the 0731
    build and does NOT reproduce on v4.1: paired on identical frozen inputs the
    literal level tracks today's channel-C spend at every stage measured, while
    the "equivalent" level moves it (curator 103.5k -> 91.2k at ``high``,
    phase1 58.3k -> 96.6k at ``high``). Same string, same operating point, so
    the swap re-tunes nothing.

    ``structured_output_mode="json_object"`` is mandatory, not stylistic: this
    endpoint declares no ``structured_outputs``, so the strict-schema path would
    inject ``require_parameters: true`` and 404 the endpoint out of its own
    route. Schema conformance is enforced locally by FlashStageWithFallback."""
    return Agent(
        name=name,
        model="deepseek/deepseek-v4.1-flash",
        system_prompt_path=system_prompt_path,
        instructions_path=instructions_path,
        tools=[],
        temperature=temperature,
        max_tokens=max_tokens,
        provider="openrouter",
        reasoning=reasoning,
        provider_routing=DEEPSEEK_NATIVE_ROUTING,
        output_schema=output_schema,
        structured_output_mode="json_object",
    )


def _flash_transport_fallback(
    *,
    name: str,
    system_prompt_path: str,
    instructions_path: str,
    reasoning: str,
    max_tokens: int,
    output_schema: dict,
    temperature: float = 0.5,
) -> Agent:
    """Channel C — the one-shot TRANSPORT fallback: ``api.deepseek.com`` direct
    on the vendor's undated flash alias (TASK-FLASH-CHANNEL-PIN).

    This rung is literally what the primary was until 2026-09-18, demoted
    unchanged — same channel, same alias, same per-stage level. That is the
    whole point of the swap's ladder half: with the primary moved to channel A,
    leaving the OLD rung 2 in place would have pointed both rungs at the same id
    on the same route, and a ladder whose two rungs share a route protects
    against nothing. Rung 2 is now a DIFFERENT TRANSPORT to the vendor: probably
    the same weights the primary reaches (the alias is unverifiable by
    construction — that is why it stopped being the primary), but a separate
    endpoint, separate auth and separate failure surface. It answers the failure
    this ladder has actually seen twice: one endpoint 404ing or erroring while
    the vendor itself was up.

    Cost on this rung stays UNPRICED — the served alias is absent from
    ``DEEPSEEK_DIRECT_PRICES``, so its calls book $0.00 and log the price
    tripwire. That is now a rare-event property rather than a daily one: the
    primary path reports measured cost, and this rung is reached only when the
    primary finally fails. A ``<stage>_fallback_used`` marker is therefore also
    the explanation for any $0.00 flash call in a stage row.

    ``reasoning`` is passed per stage rather than fixed, so the rung runs the
    level that stage has always run on this channel.

    ``structured_output_mode`` is coerced to json_object by Agent for this
    provider; schema conformance is enforced by FlashStageWithFallback."""
    return Agent(
        name=name,
        model="deepseek-v4-flash",
        system_prompt_path=system_prompt_path,
        instructions_path=instructions_path,
        tools=[],
        temperature=temperature,
        max_tokens=max_tokens,
        provider="deepseek_direct",
        reasoning=reasoning,
        output_schema=output_schema,
        structured_output_mode="json_object",
    )


def create_agents() -> dict[str, Agent]:
    """Create all pipeline agents with their configurations.

    As of 2026-05-19, the non-hydrated path is legacy. The hydrated
    pipeline (``--hydrated`` flag) is canonical for daily production.
    The base agent configs below are inherited by
    :func:`create_agents_hydrated` and are the production source of truth.

    Model/provider assignments: the return dict below is the single source
    of truth. Do not duplicate model names here (duplicated truth drifts);
    see also the docs/ARCHITECTURE.md model table. Historical migration
    notes live in git history.
    """
    agents_dir = ROOT / "agents"

    return {
        # DISABLED: Collector deactivated — RSS feeds provide sufficient coverage.
        # Reactivate when scaling to 200+ feeds as pre-filter for the Curator.
        # "collector_plan": Agent(
        #     name="collector_plan",
        #     model="z-ai/glm-5",
        #     system_prompt_path=str(agents_dir / "collector" / "PLAN-SYSTEM.md"),
        #     instructions_path=str(agents_dir / "collector" / "PLAN-INSTRUCTIONS.md"),
        #     tools=[],
        #     temperature=0.5,
        #     provider="openrouter",
        # ),
        # "collector_assemble": Agent(
        #     name="collector_assemble",
        #     model="minimax/minimax-m2.7",
        #     system_prompt_path=str(agents_dir / "collector" / "ASSEMBLE-SYSTEM.md"),
        #     instructions_path=str(agents_dir / "collector" / "ASSEMBLE-INSTRUCTIONS.md"),
        #     tools=[],
        #     temperature=0.2,
        #     provider="openrouter",
        # ),
        # Triple-stage Curator — Brief 5 cutover removed the legacy
        # single-pass "curator" agent. "curator_topic_discovery" is
        # the only Curator-side LLM in the new architecture; the
        # gravitational-assign and assemble stages are deterministic
        # Python and need no agent.
        # v4-flash-0731 since 2026-08-24 (TASK-FLASH-0731-SWAP); before that,
        # deepseek-v4-flash fp8-pinned since the Wave-2 curator-variance smoke
        # (docs/curator-variance-2026-05-19/). Channel A (OpenRouter,
        # first-party v4.1-flash) primary since 2026-09-18, channel C transport
        # rung 2 — see _flash_primary / _flash_transport_fallback.
        #
        # `medium` on BOTH channels here, unlike the other two stages: T2d §1.3
        # found the effort mismatch is stage-dependent and the curator's two
        # mediums already agree (C 23 110 vs A 25 388 reasoning tokens), so no
        # translation is needed. `none` is not an option at all — T2b §2.2
        # scored it BELOW control on both channels through wholesale topic
        # repetition (29 and 24 duplicate titles, against 0 at medium).
        #
        # curator_topic_discovery is RUN-LEVEL: a failure kills the whole day's
        # run (no per-topic isolation), so the fallback matters most here. Loud
        # marker curator_topic_discovery_fallback_used. See
        # src/flash_stage_fallback.py.
        "curator_topic_discovery": FlashStageWithFallback(
            primary=_flash_primary(
                name="curator_topic_discovery",
                system_prompt_path=str(agents_dir / "curator" / "SYSTEM.md"),
                instructions_path=str(agents_dir / "curator" / "INSTRUCTIONS.md"),
                reasoning="medium",
                max_tokens=128000,   # 3.29x worst observed on channel A (now primary)
                output_schema=CURATOR_TOPIC_DISCOVERY_SCHEMA,
            ),
            fallback=_flash_transport_fallback(
                name="curator_topic_discovery_fallback",
                reasoning="medium",   # the level this stage has always run on channel C
                system_prompt_path=str(agents_dir / "curator" / "SYSTEM.md"),
                instructions_path=str(agents_dir / "curator" / "INSTRUCTIONS.md"),
                max_tokens=128000,   # 4.65x worst observed on channel C (now rung 2)
                output_schema=CURATOR_TOPIC_DISCOVERY_SCHEMA,
            ),
            output_schema=CURATOR_TOPIC_DISCOVERY_SCHEMA,
            name="curator_topic_discovery",
            fallback_marker_key="curator_topic_discovery_fallback_used",
        ),
        # Hypothesis 2 LLM-based cluster→topic assignment — TASK-CLUSTER-
        # LLM-ASSIGNMENT. Not wired into build_production_stages /
        # build_hydrated_stages; only the opt-in
        # build_production_stages_llm_assignment() constructor uses it.
        # Temperature 1.0 by architect's choice — the cluster-to-topic
        # judgement benefits from full reasoning latitude; the prompt's
        # conservative borderline rule absorbs the spread. max_tokens
        # cushion for ~200 entries × ~30 tokens ≈ 6K plus reasoning room.
        "assign_clusters": Agent(
            name="assign_clusters",
            model="google/gemini-3-flash-preview",
            system_prompt_path=str(agents_dir / "assign_clusters" / "SYSTEM.md"),
            instructions_path=str(agents_dir / "assign_clusters" / "INSTRUCTIONS.md"),
            tools=[],
            temperature=1.0,
            max_tokens=8000,
            provider="openrouter",
            reasoning="none",
            output_schema=CLUSTER_ASSIGNMENT_SCHEMA,
        ),
        # editor — swapped to GLM-5.2 @ xhigh (TASK-EDITOR-SWAP-GLM). The
        # editor-stage eval made this operating point binding (GLM won the blind
        # Architect tally 13/20 and is the cheapest arm — docs/EDITOR-STAGE-MODEL-
        # EVAL-2026-07.md, FINAL). GLM is retry-fragile under the strict
        # EDITOR_SCHEMA at xhigh (55% first-attempt valid, 22/22 after retries),
        # and the editor runs once per day with no native fallback, so it is
        # wrapped in EditorWithFallback: primary GLM-5.2 (fp8-pinned), and exactly
        # one Sonnet-5 fallback if GLM finally fails (transport across all pinned
        # providers, or a schema-invalid/structured=None output) — loud, never
        # silent (model_used/provider_used/editor_fallback_used in
        # run_stage_log.jsonl). Sonnet-5 was the eval's 22/22 first-attempt arm
        # and editorial #2 — a validated known-good safety net.
        #
        # ROLLBACK (single-edit revert to the pre-swap production editor):
        #   "editor": Agent(
        #       name="editor", model="anthropic/claude-opus-4.6",
        #       system_prompt_path=str(agents_dir / "editor" / "SYSTEM.md"),
        #       instructions_path=str(agents_dir / "editor" / "INSTRUCTIONS.md"),
        #       tools=[], temperature=0.3, provider="openrouter",
        #       reasoning="none", output_schema=EDITOR_SCHEMA),
        "editor": EditorWithFallback(
            primary=Agent(
                name="editor",
                model="z-ai/glm-5.2",
                system_prompt_path=str(agents_dir / "editor" / "SYSTEM.md"),
                instructions_path=str(agents_dir / "editor" / "INSTRUCTIONS.md"),
                tools=[],
                temperature=0.3,
                max_tokens=120000,
                provider="openrouter",
                reasoning="xhigh",
                provider_routing=GLM_5_2_EDITOR_FP8_ROUTING,
                output_schema=EDITOR_SCHEMA,
            ),
            # 4th line of defence. Sonnet-5 (Claude 5 family): adaptive thinking
            # via reasoning {enabled:true, effort:high} — the eval's exact 22/22
            # first-attempt operating point — and NO temperature (the 5 family
            # 400s on any non-default temperature). Deliberately Sonnet-5, not
            # the pre-swap Opus-4.6 incumbent: Sonnet-5 is the validated
            # known-good reliability net for this stage.
            fallback=Agent(
                name="editor_fallback",
                model="anthropic/claude-sonnet-5",
                system_prompt_path=str(agents_dir / "editor" / "SYSTEM.md"),
                instructions_path=str(agents_dir / "editor" / "INSTRUCTIONS.md"),
                tools=[],
                temperature=None,
                max_tokens=64000,
                provider="openrouter",
                reasoning={"enabled": True, "effort": "high"},
                output_schema=EDITOR_SCHEMA,
            ),
            output_schema=EDITOR_SCHEMA,
        ),
        "researcher_plan": Agent(
            name="researcher_plan",
            model="anthropic/claude-opus-4.6",
            system_prompt_path=str(agents_dir / "researcher" / "PLAN-SYSTEM.md"),
            instructions_path=str(agents_dir / "researcher" / "PLAN-INSTRUCTIONS.md"),
            tools=[],
            temperature=0.5,
            provider="openrouter",
            reasoning="none",
            output_schema=RESEARCHER_PLAN_SCHEMA,
        ),
        # v4-flash-0731 since 2026-08-24 (TASK-FLASH-0731-SWAP); DeepSeek V4
        # Flash before that, per Wave-1 Sweep #3
        # (docs/cost-efficiency-sweep-2026-05-18/researcher_assemble-report.md).
        # This is the stage the eval programme recommended swapping FIRST:
        # 18/18 judged better than control on channel A · medium, +0.750 per
        # pair (T2b §2.2).
        #
        # Effort `low`, not `medium`: T2d §1.3 measured C·medium at 1.51x
        # A·medium's reasoning here, so `low` is the parity setting and the
        # cheaper of the two. That mapping was calibrated on `resolve`, not on
        # this stage, so the swap's shadow phase ran both arms on identical
        # inputs (2026-08-23, 3 topics). Result: `low` was clean 3/3 at
        # $0.1467; `medium` cost $0.1869 (+27%) and produced a schema-invalid
        # body on 1 of 3 topics, which burned a channel-A fallback. `medium`
        # did extract ~9% more canonical actors after dedup — but it sits
        # ABOVE the operating point any quality eval validated, and it failed
        # once. Lower effort wins, and here it does not even need the
        # tie-break.
        #
        # A topic dies if this stage fails, so the one-shot channel-A fallback
        # is the difference between a thin day and a missing package. Loud,
        # never silent (researcher_assemble_fallback_used in
        # run_stage_log.jsonl). See src/flash_stage_fallback.py.
        "researcher_assemble": FlashStageWithFallback(
            primary=_flash_primary(
                name="researcher_assemble",
                system_prompt_path=str(agents_dir / "researcher" / "ASSEMBLE-SYSTEM.md"),
                instructions_path=str(agents_dir / "researcher" / "ASSEMBLE-INSTRUCTIONS.md"),
                reasoning="low",
                max_tokens=128000,   # 3.33x worst observed on channel A (now primary)
                output_schema=RESEARCHER_ASSEMBLE_SCHEMA,
            ),
            fallback=_flash_transport_fallback(
                name="researcher_assemble_fallback",
                reasoning="low",   # the level this stage has always run on channel C
                system_prompt_path=str(agents_dir / "researcher" / "ASSEMBLE-SYSTEM.md"),
                instructions_path=str(agents_dir / "researcher" / "ASSEMBLE-INSTRUCTIONS.md"),
                max_tokens=128000,   # 2.08x worst observed on channel C (now rung 2)
                output_schema=RESEARCHER_ASSEMBLE_SCHEMA,
            ),
            output_schema=RESEARCHER_ASSEMBLE_SCHEMA,
            name="researcher_assemble",
            fallback_marker_key="researcher_assemble_fallback_used",
        ),
        # v4-flash-0731 since 2026-08-24 (TASK-FLASH-0731-SWAP); DeepSeek V4
        # Flash before that, per Wave-2 Sweep #2
        # (docs/cost-efficiency-sweep-wave-2-2026-05-18/resolve_actor_aliases-report.md).
        #
        # Effort `low`, up from `none`. Wave-2 concluded this extraction-class
        # role gained nothing from reasoning, but that was measured on the old
        # weights: on 0731, T2b §2.2 scored medium at +1.150 per pair against
        # control while `none` managed +0.500, and reproducibility roughly
        # doubled (Jaccard 0.47 -> 0.84). `low` on channel C is the calibrated
        # equivalent of channel A's `medium` — the pairing is measured on THIS
        # stage, 9/9 inputs, ratio 1.10 (T2d §1.3).
        #
        # max_tokens 16 000 is 2.38x the observed worst, and the same value
        # the channel-A fallback carries. It replaces a first-draft 8 000
        # (1.19x) — see the note above the routing constant for why that was a
        # fallback-burn risk rather than a data-loss one, and which counter to
        # watch.
        #
        # Per-topic; loud marker resolve_actor_aliases_fallback_used. See
        # src/flash_stage_fallback.py.
        "resolve_actor_aliases": FlashStageWithFallback(
            primary=_flash_primary(
                name="resolve_actor_aliases",
                system_prompt_path=str(agents_dir / "resolve_actor_aliases" / "SYSTEM.md"),
                instructions_path=str(agents_dir / "resolve_actor_aliases" / "INSTRUCTIONS.md"),
                reasoning="low",
                max_tokens=16000,    # 2.39x worst observed on channel A (now primary)
                output_schema=RESOLVE_ACTOR_ALIASES_SCHEMA,
            ),
            fallback=_flash_transport_fallback(
                name="resolve_actor_aliases_fallback",
                reasoning="low",   # the level this stage has always run on channel C
                system_prompt_path=str(agents_dir / "resolve_actor_aliases" / "SYSTEM.md"),
                instructions_path=str(agents_dir / "resolve_actor_aliases" / "INSTRUCTIONS.md"),
                max_tokens=16000,    # 2.38x worst observed on channel C (now rung 2)
                output_schema=RESOLVE_ACTOR_ALIASES_SCHEMA,
            ),
            output_schema=RESOLVE_ACTOR_ALIASES_SCHEMA,
            name="resolve_actor_aliases",
            fallback_marker_key="resolve_actor_aliases_fallback_used",
        ),
        # perspective — swapped to the glm-5.3 draft -> glm-5.3-flash verify
        # CHAIN (TASK-PERSPECTIVE-SWAP). The T4 evaluation series made this
        # operating point binding; the evidence chain is four reports, and each
        # one settles a different question:
        #
        #   * Phase A (scratch/eval/t4-perspective/REPORT.md) — the endpoint
        #     facts and both operating points. Neither Z.AI model exposes strict
        #     `json_schema`, so both legs run `json_object`; glm-5.3 publishes no
        #     sampling guidance (temp/top_p OMITTED) while glm-5.3-flash
        #     publishes temp 1.0 / top_p 0.95; both at reasoning `high`, which is
        #     the owner ceiling and the vendor max short of `max`.
        #   * Phase B + T4C — glm-5.3 ALONE is non-inferior to Sonnet-5 at n=15.
        #     This is what licenses rung (b) of the ladder: a broken verify pass
        #     ships the draft rather than failing the run.
        #   * T4E (scratch/eval/t4e-verify-variants/REPORT.md) — WHICH verify
        #     architecture. Cheap verifier over strong draft (this chain) beat
        #     strong verifier over cheap draft, and the reason generalises:
        #     breadth is set by the draft (D1 -0.556 on the mirror arm) and
        #     verification cannot put back a position the draft never had. On
        #     this chain the verify pass bought D4 fidelity +0.389, cut confirmed
        #     fabrications 2 -> 1, and cost 4.6% of the draft it checks.
        #
        # Cost: ~$0.38/run against the champion's ~$1.00 (measured, 15 dossiers).
        #
        # max_tokens are explicit and measured, not inherited: worst observed
        # completion over the 15 evaluated dossiers was 19 389 for the draft and
        # 10 785 for the verify, so 40 000 (2.06x) and 24 000 (2.23x) hold the
        # >=2x convention every other stage here uses. Both are well under the
        # 64 000 the eval ran at — a cap only binds on a runaway, and a runaway
        # produces no usable output at any ceiling. A truncated DRAFT costs a
        # Sonnet-5 fallback; a truncated VERIFY costs only the repair attempt and
        # then ships the draft.
        #
        # Wrapped in PerspectiveDraftVerifyChain, whose ladder is pre-registered:
        #   (a) draft failure (transport after retries, OR schema-invalid) ->
        #       ONE full single-call Sonnet-5 attempt at the champion operating
        #       point, and the verify pass is SKIPPED (Sonnet-5 is the incumbent
        #       as it shipped; the verify prompt exists to correct glm-5.3).
        #       Marker perspective_fallback_used.
        #   (b) verify failure -> one logged repair, then ship the UNVERIFIED
        #       draft. Markers perspective_verify_skipped +
        #       perspective_verify_skip_reason. Never fails the run for a filter.
        # Both rungs are loud (WARNING + persisted markers in
        # run_stage_log.jsonl); every successful verify additionally logs what it
        # removed and how many misfilings it corrected, so a pass that decays
        # into a no-op is visible in the run log.
        #
        # Prompts: the DRAFT prompts (agents/perspective/) are untouched by this
        # swap. The verify prompts are new (agents/perspective_verify/), copied
        # byte-identical from the Architect-approved staging pair the eval ran.
        # PERSPECTIVE_SCHEMA and both bus slots are unchanged — the verify pass
        # emits the same object shape — so downstream deterministic enrichment
        # (enrich_perspective_clusters) is untouched.
        #
        # ROLLBACK (single-edit revert to the pre-swap Sonnet-5 perspective;
        # PerspectiveWithFallback is still imported and tested for exactly this):
        #   "perspective": PerspectiveWithFallback(
        #       primary=Agent(
        #           name="perspective", model="anthropic/claude-sonnet-5",
        #           system_prompt_path=str(agents_dir / "perspective" / "SYSTEM.md"),
        #           instructions_path=str(agents_dir / "perspective" / "INSTRUCTIONS.md"),
        #           tools=[], temperature=None, max_tokens=64000,
        #           provider="openrouter",
        #           reasoning={"enabled": True, "effort": "high"},
        #           output_schema=PERSPECTIVE_SCHEMA),
        #       fallback=Agent(
        #           name="perspective_fallback", model="anthropic/claude-opus-4.6",
        #           system_prompt_path=str(agents_dir / "perspective" / "SYSTEM.md"),
        #           instructions_path=str(agents_dir / "perspective" / "INSTRUCTIONS.md"),
        #           tools=[], temperature=0.1, provider="openrouter",
        #           reasoning="none", output_schema=PERSPECTIVE_SCHEMA),
        #       output_schema=PERSPECTIVE_SCHEMA),
        "perspective": PerspectiveDraftVerifyChain(
            # Draft — glm-5.3 at the Phase-A operating point: reasoning `high`,
            # temperature AND top_p omitted entirely (the vendor documents
            # neither for this model, and Phase A ran it that way), json_object
            # because the Z.AI endpoint has no strict json_schema.
            draft=Agent(
                name="perspective",
                model="z-ai/glm-5.3",
                system_prompt_path=str(agents_dir / "perspective" / "SYSTEM.md"),
                instructions_path=str(agents_dir / "perspective" / "INSTRUCTIONS.md"),
                tools=[],
                temperature=None,          # vendor publishes none -> omit
                max_tokens=40000,          # 2.06x worst observed (19 389)
                provider="openrouter",
                provider_routing=GLM_5_3_PERSPECTIVE_ZAI_ROUTING,
                reasoning="high",
                output_schema=PERSPECTIVE_SCHEMA,
                structured_output_mode="json_object",
            ),
            # Verify — glm-5.3-flash at ITS Phase-A operating point, which
            # differs from the draft's: the vendor DOES publish "Recommended
            # Settings" for this model (temp 1.0 / top_p 0.95) and the eval ran
            # them. `top_p` has no Agent parameter, so it goes through
            # extra_body_override, which reaches the request body verbatim.
            verify=Agent(
                name="perspective_verify",
                model="z-ai/glm-5.3-flash",
                system_prompt_path=str(agents_dir / "perspective_verify" / "SYSTEM.md"),
                instructions_path=str(agents_dir / "perspective_verify" / "INSTRUCTIONS.md"),
                tools=[],
                temperature=1.0,           # docs.z.ai "Recommended Settings"
                max_tokens=24000,          # 2.23x worst observed (10 785)
                provider="openrouter",
                provider_routing=GLM_5_3_PERSPECTIVE_ZAI_ROUTING,
                reasoning="high",
                extra_body_override={"top_p": 0.95},   # docs.z.ai; no Agent param
                output_schema=PERSPECTIVE_SCHEMA,
                structured_output_mode="json_object",
            ),
            # Safety net — the PRE-SWAP production perspective VERBATIM: the
            # Sonnet-5 champion at its own operating point (temperature omitted,
            # reasoning {enabled, effort:"high"}, max_tokens 64000, no provider
            # pin, strict json_schema), on the UNCHANGED draft prompts. Its
            # output is never verified. Only the name differs, for log clarity.
            fallback=Agent(
                name="perspective_fallback",
                model="anthropic/claude-sonnet-5",
                system_prompt_path=str(agents_dir / "perspective" / "SYSTEM.md"),
                instructions_path=str(agents_dir / "perspective" / "INSTRUCTIONS.md"),
                tools=[],
                # 5-family rejects non-default temperature -> omit it entirely.
                temperature=None,
                max_tokens=64000,
                provider="openrouter",
                reasoning={"enabled": True, "effort": "high"},
                output_schema=PERSPECTIVE_SCHEMA,
            ),
            output_schema=PERSPECTIVE_SCHEMA,
        ),
        # writer — swapped to GLM-5.2 @ xhigh (TASK-WRITER-SWAP-GLM). The
        # authoritative full-21 eval (docs/WRITER-STAGE-MODEL-EVAL-2026-07.md,
        # FINAL section) made this operating point binding: GLM leads pooled
        # correctness (3.75 vs incumbent 3.30) and rubric, is deterministically
        # clean 21/21 (0 invented/phantom/orphan ids), and is the cheapest arm
        # (~$0.049/topic). Wrapped in WriterWithFallback: primary GLM-5.2
        # (fp8-pinned), and exactly ONE fallback attempt if GLM finally fails
        # (transport across all pinned providers after retries, OR schema-
        # invalid/truncated output) — loud, never silent.
        #
        # Deliberate difference from qa_analyze: the writer fallback is the
        # PRE-SWAP incumbent (Opus 4.6, reasoning=none), NOT Sonnet-5. Sonnet-5's
        # citation hygiene proved unstable twice in the eval (empty sources[]
        # with inline cites on 1/3 of the completion window), so it is not a safe
        # last resort for the writer.
        #
        # ROLLBACK (single revert): replace this whole entry with the incumbent
        #   "writer": Agent(
        #       name="writer", model="anthropic/claude-opus-4.6",
        #       system_prompt_path=str(agents_dir / "writer" / "SYSTEM.md"),
        #       instructions_path=str(agents_dir / "writer" / "INSTRUCTIONS.md"),
        #       tools=[], temperature=0.3, provider="openrouter",
        #       reasoning="none", output_schema=WRITER_SCHEMA),
        "writer": WriterWithFallback(
            primary=Agent(
                name="writer",
                model="z-ai/glm-5.2",
                system_prompt_path=str(agents_dir / "writer" / "SYSTEM.md"),
                instructions_path=str(agents_dir / "writer" / "INSTRUCTIONS.md"),
                tools=[],
                temperature=0.3,
                max_tokens=120000,
                provider="openrouter",
                reasoning="xhigh",
                provider_routing=GLM_5_2_WRITER_FP8_ROUTING,
                output_schema=WRITER_SCHEMA,
            ),
            # 4th line of defence — the PRE-SWAP production writer VERBATIM:
            # Opus 4.6, temperature 0.3, reasoning="none", the current default
            # max_tokens (32000, unset on the pre-swap entry), same prompts +
            # WRITER_SCHEMA. Only the name differs (for log/metric clarity).
            fallback=Agent(
                name="writer_fallback",
                model="anthropic/claude-opus-4.6",
                system_prompt_path=str(agents_dir / "writer" / "SYSTEM.md"),
                instructions_path=str(agents_dir / "writer" / "INSTRUCTIONS.md"),
                tools=[],
                temperature=0.3,
                provider="openrouter",
                reasoning="none",
                output_schema=WRITER_SCHEMA,
            ),
            output_schema=WRITER_SCHEMA,
        ),
        # qa_analyze — swapped to GLM-5.2 @ xhigh (TASK-QA-SWAP-GLM). The
        # shadow eval made this operating point binding (GLM beats the
        # incumbent 19/21, 1 vs 11 confirmed fabrications, plays at the golden
        # ceiling — docs/QA-STAGE-MODEL-EVAL-SHADOW-BACKFILL.md v2). Wrapped in
        # QaAnalyzeWithFallback: primary GLM-5.2 (fp8-pinned), and exactly one
        # Sonnet-5 fallback if GLM finally fails (transport across all pinned
        # providers, or schema-invalid/truncated output) — loud, never silent.
        #
        # ROLLBACK (single revert): replace this whole entry with the incumbent
        #   "qa_analyze": Agent(
        #       name="qa_analyze", model="anthropic/claude-sonnet-4.6",
        #       system_prompt_path=..., instructions_path=..., tools=[],
        #       temperature=0.1, max_tokens=64000, provider="openrouter",
        #       reasoning="none", output_schema=QA_ANALYZE_SCHEMA),
        "qa_analyze": QaAnalyzeWithFallback(
            # glm-5.3-flash @ max since TASK-SWAP-FM-BUNDLE (2026-09-16).
            #
            # This swap is COST-LED and the record says so. Two pre-registered
            # confirmations FAILED: 09-09/10/11 gave D +0.656 CI [-0.093,
            # +1.405] at n=8, and 09-13/14/15 gave D +0.444 CI [-0.146, +1.035]
            # at n=9 — positive both times, interval crossing zero both times,
            # and the point estimate drifting DOWN across three batches
            # (+0.667 -> +0.656 -> +0.444). The pooled secondary reading over
            # all three, n=26, is D +0.587 CI [+0.300, +0.874].
            #
            # So: quality at least level, probably modestly better, at -88%
            # stage cost ($1.5372 -> $0.1889 over nine cases). NOT "confirmed
            # better" — that claim was tested twice and did not survive.
            # Fabrications were level 1-1 on the last batch, and R4/R5 were 9/9
            # on both arms. Evidence:
            # scratch/eval/glm53-prose/{flashm,confirm,confirm-qa2}/reports/.
            #
            # temperature 1.0 / top_p 0.95 is the vendor's published pair for
            # this model and the pair every eval arm ran; top_p has no Agent
            # parameter, hence extra_body_override.
            primary=Agent(
                name="qa_analyze",
                model="z-ai/glm-5.3-flash",
                system_prompt_path=str(agents_dir / "qa_analyze" / "SYSTEM.md"),
                instructions_path=str(agents_dir / "qa_analyze" / "INSTRUCTIONS.md"),
                tools=[],
                temperature=1.0,
                extra_body_override={"top_p": 0.95},
                max_tokens=120000,
                provider="openrouter",
                reasoning="max",
                provider_routing=GLM_5_3_FLASH_QA_ZAI_ROUTING,
                output_schema=QA_ANALYZE_SCHEMA,
                structured_output_mode="json_object",
            ),
            # 4th line of defence. Sonnet-5 (Claude 5 family): adaptive thinking
            # via reasoning.enabled=true (effort:none would be a no-op), and NO
            # temperature — the 4.7/5 family 400s on any non-default temperature.
            fallback=Agent(
                name="qa_analyze_fallback",
                model="anthropic/claude-sonnet-5",
                system_prompt_path=str(agents_dir / "qa_analyze" / "SYSTEM.md"),
                instructions_path=str(agents_dir / "qa_analyze" / "INSTRUCTIONS.md"),
                tools=[],
                temperature=None,
                max_tokens=64000,
                provider="openrouter",
                reasoning={"enabled": True},
                output_schema=QA_ANALYZE_SCHEMA,
            ),
            output_schema=QA_ANALYZE_SCHEMA,
        ),
        # bias_language — extract -> union -> judge composite (TASK-BIAS-STAGE-SPLIT).
        # Replaces the single-call bias_detector agent, whose emit-then-retract
        # verdict reproduced only ~51% of its spans cross-run
        # (docs/BIAS-STAGE-MODEL-EVAL-2026-07.md). The composite presents itself
        # as a single agent (same output shape) so BiasLanguageStage + every
        # downstream consumer are untouched. ROLLBACK = revert this commit (the
        # single-call Agent above + agents/bias_detector/ prompts return together).
        #   Phase A: v4-flash-0731 @ minimal since 2026-08-31
        #     (TASK-DSV4-SWAPS-BUNDLE, component TASK-BIAS-EXTRACTOR-COUPLED),
        #     temperature 0.8 on every pass (natural variance = coverage),
        #     channel C primary + channel A one-shot fallback,
        #     max_tokens 32 000 (caps.json bias_extractor@minimal).
        #   Phase B: glm-5.3 @ high since 2026-09-08 (TASK-BIASJUDGE-SWAP),
        #     temperature omitted, json_object, one-shot Opus-4.6 rung on
        #     failure; opus-4.6 @ temp 0.1 / reasoning none before that. Closed
        #     per-candidate judgment (BIAS_JUDGE_SCHEMA field order is
        #     load-bearing).
        #
        # The model swap and the own-voice prompt fix landed TOGETHER, and the
        # coupling is not stylistic. The prompt fix drives quote-harvest to
        # 0.000 and D3 1.42 -> 5.00 on the 0813/0731 builds, but on the April
        # v4-pro build production was running it is the WORST cell measured
        # (judged 2.60 against flash's 4.30 — spans inflate to whole
        # sentences). Landing the prompt alone would have made the stage worse.
        # Either both, or neither.
        #
        # The extractor is the only agent in the pipeline deliberately run at
        # high temperature and repeated: three passes' disagreement IS the
        # recall mechanism, unioned deterministically in src/bias_composite.py.
        # A pass that comes back thin therefore costs coverage, which is what
        # the adaptive 4th pass in that module addresses.
        #
        # Loud marker extractor_fallback_used, surfaced through the composite's
        # extra_log_fields (BiasComposite is the stage's agent, so the runner
        # reads the composite, not this wrapper). See
        # src/flash_stage_fallback.py.
        "bias_language": BiasComposite(
            extractor=FlashStageWithFallback(
                primary=_flash_primary(
                    name="bias_candidate_extractor",
                    system_prompt_path=str(
                        agents_dir / "bias_candidate_extractor" / "SYSTEM.md"),
                    instructions_path=str(
                        agents_dir / "bias_candidate_extractor" / "INSTRUCTIONS.md"),
                    reasoning="minimal",
                    temperature=0.8,
                    max_tokens=32000,   # caps.json bias_extractor@minimal
                    output_schema=BIAS_CANDIDATES_SCHEMA,
                ),
                fallback=_flash_transport_fallback(
                    name="bias_candidate_extractor_fallback",
                    reasoning="minimal",   # the level this stage has always run on channel C
                    system_prompt_path=str(
                        agents_dir / "bias_candidate_extractor" / "SYSTEM.md"),
                    instructions_path=str(
                        agents_dir / "bias_candidate_extractor" / "INSTRUCTIONS.md"),
                    temperature=0.8,
                    max_tokens=32000,   # caps.json bias_extractor@minimal (rung 2 = channel C)
                    output_schema=BIAS_CANDIDATES_SCHEMA,
                ),
                output_schema=BIAS_CANDIDATES_SCHEMA,
                name="bias_candidate_extractor",
                fallback_marker_key="extractor_fallback_used",
            ),
            # Phase B judge — swapped Opus-4.6 -> glm-5.3 @ high on
            # 2026-09-08 (TASK-BIASJUDGE-SWAP; owner Go on the T5b verdict).
            # $0.333/run -> $0.075/run, -77%.
            #
            # T5b Round 1 (scratch/eval/t5b-bias-judge/) measured this arm
            # against the incumbent on 9 topics with blinded Opus-5 meta-judges
            # and a RAISED bar (the incumbent wins ties). Every condition
            # passed, two of them thinly, and both thin margins are on record
            # here rather than in the eval only:
            #   paired delta +0.1222, CI95 lower bound -0.0779 against a
            #     -0.10 floor        -> margin 0.022
            #   false-discard 9.3% against champion + 10pp = 10.0%
            #                        -> margin 0.7pp
            # What the swap buys, beyond cost: highest agreement with the
            # meta-judges' own independent readings in the field (0.836, vs the
            # incumbent's 0.672 — the LOWEST of the four arms), zero
            # false-accepts, and half the incumbent's cross-run flip rate
            # (0.025 vs 0.050). What it costs: D2 (false-discard) 4.182 vs the
            # incumbent's 4.818 — this judge clears more genuine bias than Opus
            # did. Fewer wrong publications, more misses. That trade is the
            # swap, and it is deliberate.
            #
            # Operating point is the eval's, verbatim: reasoning `high` (a
            # documented level for this family — low/high/max), temperature AND
            # top_p omitted entirely (the vendor publishes neither for
            # glm-5.3), `json_object` because the Z.AI endpoint has no strict
            # json_schema and `require_parameters: true` would filter it off
            # its own pin, max_tokens 32 000 as run in the eval (5.4x the worst
            # completion observed over 30 calls, zero truncations) and equal to
            # the incumbent's default ceiling.
            #
            # Judge PROMPTS (agents/bias_judge/) are untouched — the eval ran
            # them byte-for-byte, so the swap is model-only. BIAS_JUDGE_SCHEMA
            # field order stays load-bearing: the explanation precedes the
            # verdict, and Phase 0-light re-verified declaration order on the
            # wire for this model (0 violations).
            #
            # ROLLBACK (single-edit revert to the incumbent):
            #   judge=Agent(
            #       name="bias_judge", model="anthropic/claude-opus-4.6",
            #       system_prompt_path=str(agents_dir / "bias_judge" / "SYSTEM.md"),
            #       instructions_path=str(agents_dir / "bias_judge" / "INSTRUCTIONS.md"),
            #       tools=[], temperature=0.1, provider="openrouter",
            #       reasoning="none", output_schema=BIAS_JUDGE_SCHEMA),
            judge=FlashStageWithFallback(
                primary=Agent(
                    name="bias_judge",
                    model="z-ai/glm-5.3",
                    system_prompt_path=str(
                        agents_dir / "bias_judge" / "SYSTEM.md"),
                    instructions_path=str(
                        agents_dir / "bias_judge" / "INSTRUCTIONS.md"),
                    tools=[],
                    temperature=None,      # vendor publishes none -> omit
                    max_tokens=32000,      # eval value; worst observed 5 922
                    provider="openrouter",
                    provider_routing=GLM_5_3_BIAS_JUDGE_ZAI_ROUTING,
                    reasoning="high",
                    output_schema=BIAS_JUDGE_SCHEMA,
                    structured_output_mode="json_object",
                ),
                # Rung, never a shadow (owner directive: no parallel running).
                # Fires only after the primary has finally failed — transport
                # across the pin, or an output the local schema check rejects
                # after Agent's own parse repair. The PRE-SWAP production judge
                # VERBATIM: Opus 4.6, temperature 0.1, reasoning "none", the
                # default max_tokens the pre-swap entry left unset, same
                # prompts, same schema. Only the name differs, for log clarity.
                fallback=Agent(
                    name="bias_judge_fallback",
                    model="anthropic/claude-opus-4.6",
                    system_prompt_path=str(
                        agents_dir / "bias_judge" / "SYSTEM.md"),
                    instructions_path=str(
                        agents_dir / "bias_judge" / "INSTRUCTIONS.md"),
                    tools=[],
                    temperature=0.1,
                    provider="openrouter",
                    reasoning="none",
                    output_schema=BIAS_JUDGE_SCHEMA,
                ),
                output_schema=BIAS_JUDGE_SCHEMA,
                name="bias_judge",
                fallback_marker_key="bias_judge_fallback_used",
            ),
            name="bias_language",
        ),
        # Consolidator — replaces the legacy PerspectiveSyncStage,
        # validate_coverage_gaps_stage, and consolidate_missing_coverage
        # trio with a single LLM call that classifies + dedupes the
        # dossier's "what is missing" output. Inputs are small
        # (perspective_missing_positions ~5-15 entries +
        # merged_coverage_gaps ~3-10 entries); output is two arrays of
        # short English strings.
        #
        # v4-flash-0731 since 2026-08-31 (TASK-DSV4-SWAPS-BUNDLE, component
        # TASK-CONSOLIDATOR-SWAP-FLASH0731); deepseek-v4-pro on the OpenRouter
        # fp8 pin before that. Channel A primary, channel C transport rung 2
        # since TASK-FLASH-CHANNEL-PIN — the same two-route wiring as the three
        # stages swapped on 2026-08-24, via _flash_primary /
        # _flash_transport_fallback.
        #
        # Effort `minimal`, the T3b operating point: T3B-REPORT §7.1 judged
        # flash@minimal at 4.75 against the v4-pro baseline's 4.48, with
        # candidate counts inside each other's noise, at the lowest cost of the
        # arms measured. This is a classify-and-dedupe task over a handful of
        # short strings — the reasoning budget buys nothing above triage level,
        # and `minimal` is where the eval put it.
        #
        # temperature 0.3 and max_tokens 32000 are UNCHANGED across the swap
        # (32000 is also scratch/eval/t3b/caps.json consolidator@minimal —
        # >= 2x the worst observed completion for the cell). A model swap is
        # not licence to re-tune decode parameters the eval held fixed.
        #
        # The empty-emission guard in ConsolidatorStage
        # (_CONSOLIDATOR_EMPTY_MAX_ATTEMPTS, merged 2026-08-31) sits ABOVE this
        # wrapper and is untouched: each of its retries is a fresh wrapper call,
        # so a retry re-rolls the primary and can itself fall back. Loud marker
        # consolidator_fallback_used. See src/flash_stage_fallback.py.
        "consolidator": FlashStageWithFallback(
            primary=_flash_primary(
                name="consolidator",
                system_prompt_path=str(agents_dir / "consolidator" / "SYSTEM.md"),
                instructions_path=str(agents_dir / "consolidator" / "INSTRUCTIONS.md"),
                reasoning="minimal",
                temperature=0.3,
                max_tokens=32000,   # caps.json consolidator@minimal
                output_schema=CONSOLIDATOR_SCHEMA,
            ),
            fallback=_flash_transport_fallback(
                name="consolidator_fallback",
                reasoning="minimal",   # the level this stage has always run on channel C
                system_prompt_path=str(agents_dir / "consolidator" / "SYSTEM.md"),
                instructions_path=str(agents_dir / "consolidator" / "INSTRUCTIONS.md"),
                temperature=0.3,
                max_tokens=32000,   # caps.json consolidator@minimal (rung 2 = channel C)
                output_schema=CONSOLIDATOR_SCHEMA,
            ),
            output_schema=CONSOLIDATOR_SCHEMA,
            name="consolidator",
            fallback_marker_key="consolidator_fallback_used",
        ),
    }


def create_agents_hydrated() -> dict[str, Agent]:
    """Agents for the hydrated pipeline.

    Mirrors :func:`create_agents` for the agents shared with production,
    and adds the three hydrated-only agents (``researcher_hydrated_plan``,
    ``hydration_aggregator_phase1``, ``hydration_aggregator_phase2``).
    All agents carry their ``output_schema`` so strict-mode JSON
    enforcement applies on every LLM call.
    """
    agents_dir = ROOT / "agents"
    base = create_agents()
    base.update({
        # researcher_hydrated_plan: DeepSeek V4-Pro-0813 @ reasoning_effort
        # `low` since 2026-09-05 (TASK-PLANNER-SWAP, owner decision), replacing
        # anthropic/claude-opus-4.6 at $0.22/run. Evidence: T5a Phase A +
        # Round 1 — +0.232 paired against the incumbent (better on 6 of 9
        # topics), the cleanest presupposition record in the field
        # (0.11/output vs the incumbent's 0.56), zero confirmed fabrications
        # under symmetric scrutiny, and $0.038/run (-83%).
        #
        # The non-hydrated `researcher_plan` is deliberately NOT swapped: that
        # variant was never evaluated.
        #
        # ALIAS IDENTITY, re-verified 2026-09-05 (required by the task; T3a
        # pinned alias->0813 on 2026-08-25 and 11 days is long enough for a
        # vendor roll). api.deepseek.com exposes only the undated
        # `deepseek-v4-pro`, so identity is established the T2d a4 way, by
        # which OpenRouter endpoints carry the vendor's own `deepseek`
        # provider: it is present on `deepseek/deepseek-v4-pro-0813` and
        # ABSENT from the undated `deepseek/deepseek-v4-pro` (whose hosts are
        # all third parties serving the older build, T3a). The vendor
        # therefore serves 0813 by alias. A token-for-token check is NOT
        # available on this model: V4-Pro's reasoning enum is low/high/max
        # with no off switch and temperature is ignored while thinking is
        # active — the alias diverges from ITSELF at temperature 0 (0-char
        # common prefix over two calls), so a cross-route divergence proves
        # nothing either way. The per-call log records the server-echoed
        # model id so a future alias roll is visible.
        "researcher_hydrated_plan": PlannerWithFallbackLadder(
            primary=Agent(
                name="researcher_hydrated_plan",
                model="deepseek-v4-pro",
                system_prompt_path=str(agents_dir / "researcher_hydrated" / "PLAN-SYSTEM.md"),
                instructions_path=str(agents_dir / "researcher_hydrated" / "PLAN-INSTRUCTIONS.md"),
                tools=[],
                # T5a operating point: temperature and top_p OMITTED. The
                # vendor documents both as accepted-but-ignored while thinking
                # is active, and every T5a number was measured with them
                # absent. Sending 0.5 here would be an unmeasured config.
                temperature=None,
                # >= 4x the worst observed. Across 15 T5a calls at this exact
                # operating point the largest completion was 5 267 tokens
                # (reasoning billed inside it) against a 40 000 harness cap
                # with zero truncations.
                max_tokens=24000,
                provider="deepseek_direct",
                reasoning="low",
                output_schema=RESEARCHER_PLAN_SCHEMA,
                structured_output_mode="json_object",
            ),
            # Rung 2 — same weights, different route. Survives a direct-API
            # outage or rate-limit without changing the model.
            fallback_dated=Agent(
                name="researcher_hydrated_plan_dated",
                model="deepseek/deepseek-v4-pro-0813",
                system_prompt_path=str(agents_dir / "researcher_hydrated" / "PLAN-SYSTEM.md"),
                instructions_path=str(agents_dir / "researcher_hydrated" / "PLAN-INSTRUCTIONS.md"),
                tools=[],
                temperature=None,
                max_tokens=24000,
                provider="openrouter",
                reasoning="low",
                provider_routing=DEEPSEEK_NATIVE_ROUTING,
                output_schema=RESEARCHER_PLAN_SCHEMA,
                # Mandatory, not stylistic: the strict-schema path injects
                # `require_parameters: true`, which filters this very endpoint
                # out of its own route (404).
                structured_output_mode="json_object",
            ),
            # Rung 3 — the incumbent as safety net, at the operating point it
            # ran in production up to this swap. Reached only when BOTH
            # DeepSeek routes fail, and loud when it is.
            fallback_incumbent=Agent(
                name="researcher_hydrated_plan_incumbent",
                model="anthropic/claude-opus-4.6",
                system_prompt_path=str(agents_dir / "researcher_hydrated" / "PLAN-SYSTEM.md"),
                instructions_path=str(agents_dir / "researcher_hydrated" / "PLAN-INSTRUCTIONS.md"),
                tools=[],
                temperature=0.5,
                max_tokens=16384,
                provider="openrouter",
                reasoning="none",
                output_schema=RESEARCHER_PLAN_SCHEMA,
            ),
            output_schema=RESEARCHER_PLAN_SCHEMA,
            name="researcher_hydrated_plan",
        ),
        # Hydration-Phase-1 model: production default is Gemini-3-Flash.
        # Hydration-Phase-1 model: v4-flash-0731 @ medium since 2026-08-31
        # (TASK-DSV4-SWAPS-BUNDLE, component TASK-P1-SWAP-FLASH0731);
        # deepseek-v4-pro on the OpenRouter fp8 pin before that, and
        # Gemini-3-Flash before THAT (the evidence-type-classification
        # dual-model smoke, TASK-EVIDENCE-TYPE-MIGRATION A3 — the
        # comment-toggleable Gemini alternative that lived here went with the
        # swap: a third model behind a comment is not a fallback, it is a trap,
        # and the stage now has a real one).
        #
        # Effort `medium`, not the consolidator's `minimal`: T3b §7.2 plus
        # docs/evals/t3b-p1-confirm/REPORT.md measured 4.23 against the v4-pro
        # baseline's 3.80 across all 27 chunks (t = 5.56, +0.435 paired, better
        # on 24 of 27), driven by D2 actor recall 2.31 -> 3.60, with no
        # dimension regressing. Phase 1 reads whole fetched articles and has to
        # find the actors in them — this is the one stage in the bundle where
        # the reasoning budget buys measured recall.
        #
        # max_tokens 160 000 is caps.json phase1@medium, and the reason phase1
        # has its own row there: medium spends reasoning INSIDE the total
        # budget and its spend explodes with effort (flash/minimal 20 727
        # completion vs flash/medium 57 460 on the same chunk). Carrying the
        # minimal cap would truncate. temperature 0.3 unchanged.
        #
        # Chunking is untouched by the swap: ceil(N/10) distribution,
        # asyncio.gather parallelism, the missing-indices retry and the
        # cache-cold empty-retry wrapper all still sit ABOVE this agent, so a
        # per-chunk empty re-rolls the primary and can itself fall back. Loud
        # marker hydration_phase1_fallback_used (the sibling naming of
        # hydration_phase2_fallback_used). See src/flash_stage_fallback.py.
        "hydration_aggregator_phase1": FlashStageWithFallback(
            primary=_flash_primary(
                name="hydration_aggregator_phase1",
                system_prompt_path=str(agents_dir / "hydration_aggregator" / "PHASE1-SYSTEM.md"),
                instructions_path=str(agents_dir / "hydration_aggregator" / "PHASE1-INSTRUCTIONS.md"),
                reasoning="medium",
                temperature=0.3,
                max_tokens=160000,   # caps.json phase1@medium
                output_schema=HYDRATION_PHASE1_SCHEMA,
            ),
            fallback=_flash_transport_fallback(
                name="hydration_aggregator_phase1_fallback",
                reasoning="medium",   # the level this stage has always run on channel C
                system_prompt_path=str(agents_dir / "hydration_aggregator" / "PHASE1-SYSTEM.md"),
                instructions_path=str(agents_dir / "hydration_aggregator" / "PHASE1-INSTRUCTIONS.md"),
                temperature=0.3,
                max_tokens=160000,   # caps.json phase1@medium
                output_schema=HYDRATION_PHASE1_SCHEMA,
            ),
            output_schema=HYDRATION_PHASE1_SCHEMA,
            name="hydration_aggregator_phase1",
            fallback_marker_key="hydration_phase1_fallback_used",
        ),
        # hydration_aggregator_phase2 — swapped to GLM-5.2 @ xhigh
        # (TASK-HYDRATION-P2-GLM-SWAP). The phase-2 model eval made this operating
        # point binding (docs/HYDRATION-P2-MODEL-EVAL-2026-07.md): GLM-5.2 ties the
        # Opus-4.8 golden ceiling at overall 4.46, halves fabrications vs the
        # pre-swap Opus-4.6 incumbent (8 vs 14 across 21 topics — the incumbent
        # itself fabricated on 10/21), and is 2.7x cheaper (~$0.019/topic).
        # Wrapped in HydrationPhase2WithFallback: primary GLM-5.2 (fp8-pinned), and
        # exactly ONE fallback attempt if GLM finally fails (transport across all
        # pinned providers after retries, OR schema-invalid/structured=None
        # output) — loud, never silent (model_used/provider_used/
        # hydration_phase2_fallback_used in run_stage_log.jsonl).
        #
        # The fallback is the PRE-SWAP production incumbent VERBATIM (Opus 4.6,
        # temperature 0.1, reasoning=none, max_tokens 32000), so the worst case
        # degrades to the exact prior behaviour — same rationale as the writer swap.
        #
        # ROLLBACK (single-edit revert to the pre-swap production reducer):
        #   "hydration_aggregator_phase2": Agent(
        #       name="hydration_aggregator_phase2",
        #       model="anthropic/claude-opus-4.6",
        #       system_prompt_path=str(agents_dir / "hydration_aggregator" / "PHASE2-SYSTEM.md"),
        #       instructions_path=str(agents_dir / "hydration_aggregator" / "PHASE2-INSTRUCTIONS.md"),
        #       tools=[], temperature=0.1, max_tokens=32000, provider="openrouter",
        #       reasoning="none", output_schema=HYDRATION_PHASE2_SCHEMA),
        "hydration_aggregator_phase2": HydrationPhase2WithFallback(
            # glm-5.3-flash @ max since TASK-SWAP-FM-BUNDLE (2026-09-16).
            #
            # Unlike qa_analyze below^above, this one IS confirmed. The addendum
            # batch (09-06/07/08) measured D +1.056 CI [+0.607, +1.504]; the
            # pre-registered fresh confirmation (09-09/10/11) measured D +0.889
            # CI [+0.633, +1.145] — a TIGHTER interval at the same n — with
            # W/T/L 8/1/0, 17 of 18 judge firsts, and confirmed fabrications 8
            # vs the champion's 15. Across both batches, 18 instances, the
            # champion never won a single case. Evidence:
            # scratch/eval/glm53-prose/{flashm,confirm}/reports/.
            #
            # Same operating point as qa_analyze by design (T3-bundle
            # precedent): one model, one point, one bundled change.
            primary=Agent(
                name="hydration_aggregator_phase2",
                model="z-ai/glm-5.3-flash",
                system_prompt_path=str(agents_dir / "hydration_aggregator" / "PHASE2-SYSTEM.md"),
                instructions_path=str(agents_dir / "hydration_aggregator" / "PHASE2-INSTRUCTIONS.md"),
                tools=[],
                temperature=1.0,
                extra_body_override={"top_p": 0.95},
                max_tokens=120000,
                provider="openrouter",
                reasoning="max",
                provider_routing=GLM_5_3_FLASH_HYDRATION_P2_ZAI_ROUTING,
                output_schema=HYDRATION_PHASE2_SCHEMA,
                structured_output_mode="json_object",
            ),
            # 4th line of defence — the PRE-SWAP production reducer VERBATIM:
            # Opus 4.6, temperature 0.1, reasoning="none", max_tokens 32000, same
            # PHASE2 prompts + HYDRATION_PHASE2_SCHEMA. Only the name differs (for
            # log/metric clarity).
            fallback=Agent(
                name="hydration_aggregator_phase2_fallback",
                model="anthropic/claude-opus-4.6",
                system_prompt_path=str(agents_dir / "hydration_aggregator" / "PHASE2-SYSTEM.md"),
                instructions_path=str(agents_dir / "hydration_aggregator" / "PHASE2-INSTRUCTIONS.md"),
                tools=[],
                temperature=0.1,
                max_tokens=32000,
                provider="openrouter",
                reasoning="none",
                output_schema=HYDRATION_PHASE2_SCHEMA,
            ),
            output_schema=HYDRATION_PHASE2_SCHEMA,
        ),
    })
    return base


def parse_args():
    parser = argparse.ArgumentParser(description="Independent Wire pipeline")
    parser.add_argument(
        "--from", dest="from_step", default=None,
        help=(
            "Start from this V2 stage (resume from on-disk snapshot). Stage "
            "names match the V2 stage list — see --help-stages for the full "
            "set per variant. Requires --reuse."
        ),
    )
    parser.add_argument(
        "--to", dest="to_step", default=None,
        help="Stop after this V2 stage (inclusive). Default: run to the end.",
    )
    parser.add_argument(
        "--topic", type=int, default=None,
        help=(
            "Only process the Nth selected topic (1-based index). "
            "Other topics are marked 'skipped' and excluded from render."
        ),
    )
    parser.add_argument(
        "--reuse", type=str, default=None,
        help=(
            "Reuse a prior run's snapshots. Accepts 'YYYY-MM-DD' (auto-resolves "
            "to the latest run_id under output/{date}/_state/) or "
            "'YYYY-MM-DD/run-YYYY-MM-DD-xxxxxxxx' for an exact run_id."
        ),
    )
    parser.add_argument(
        "--max-produce", dest="max_produce", type=int, default=3,
        help="Maximum number of topics to produce per run (default: 3).",
    )
    parser.add_argument(
        "--fetch", action="store_true",
        help="Run fetch_feeds.py before the pipeline",
    )
    parser.add_argument(
        "--publish", action="store_true",
        help="Run publish.py after the pipeline (if at least 1 topic succeeded)",
    )
    parser.add_argument(
        "--hydrated", action="store_true",
        help=(
            "Run the hydrated pipeline (canonical for daily production as of "
            "2026-05-19). Adds T1 fetch + Phase 1/2 aggregator + Perspective-"
            "Sync on top of the base stage list. The non-hydrated path is "
            "preserved for backwards compatibility but not actively "
            "maintained. From-scratch hydrated runs are supported."
        ),
    )
    parser.add_argument(
        "--help-stages", action="store_true",
        help="Print the production and hydrated stage names, then exit.",
    )
    parser.add_argument(
        "--force", action="store_true",
        help=(
            "Overwrite an existing run-state directory for --reuse {date} "
            "instead of aborting. Default behaviour without --force is to "
            "refuse to overwrite."
        ),
    )
    return parser.parse_args()


def _check_reuse_overwrite_safety(
    reuse_arg: str, output_dir: Path, force: bool
) -> None:
    """Refuse to overwrite prior --reuse snapshots without --force.

    --reuse {date} runs in-place against an existing state directory and
    overwrites per-stage snapshots. Without --force we abort early with an
    instructive error naming the conflicting paths.
    """
    if force:
        return
    run_date = reuse_arg.strip("/").split("/")[0]
    state_dir = output_dir / run_date / "_state"
    if not state_dir.is_dir():
        return
    existing = sorted(
        d for d in state_dir.iterdir()
        if d.is_dir() and d.name.startswith(f"run-{run_date}-")
    )
    if not existing:
        return
    paths = "\n".join(f"  {d}" for d in existing)
    sample = existing[-1]
    msg = (
        f"ERROR: Run-state for {run_date} already exists at:\n"
        f"{paths}\n\n"
        f"Re-running with --reuse {run_date} would overwrite the snapshots in\n"
        f"the run that minted the new run-id. To preserve the prior snapshots,\n"
        f"copy them first:\n"
        f"  cp -r {sample} {state_dir.parent}/_state-backup/\n\n"
        f"To proceed and overwrite, re-run with --force.\n"
    )
    print(msg, file=sys.stderr)
    raise SystemExit(1)


def _resolve_reuse(reuse_arg: str, output_dir: Path) -> tuple[str, str]:
    """Resolve --reuse argument to (run_date, run_id).

    Accepts:
    - "2026-04-30" → latest run_id under output_dir/{date}/_state/
    - "2026-04-30/run-2026-04-30-abc12345" → exact run_id
    """
    parts = reuse_arg.strip("/").split("/")
    run_date = parts[0]
    state_dir = output_dir / run_date / "_state"

    if len(parts) == 2:
        run_id = parts[1]
        if not (state_dir / run_id).is_dir():
            raise RuntimeError(
                f"--reuse: run_id {run_id!r} not found under {state_dir}"
            )
        return run_date, run_id

    if not state_dir.is_dir():
        raise RuntimeError(
            f"--reuse: no state directory at {state_dir}. Was a prior run "
            f"completed for this date?"
        )

    candidates = sorted(
        [d for d in state_dir.iterdir() if d.is_dir()],
        key=lambda d: d.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        raise RuntimeError(f"--reuse: no runs found under {state_dir}")
    return run_date, candidates[0].name


def _print_stage_help() -> None:
    print("V2 stage names (--from / --to choices)\n")
    print("  Production variant:")
    for n in production_stage_names():
        print(f"    {n}")
    print("\n  Hydrated variant:")
    for n in hydrated_stage_names():
        print(f"    {n}")


def _maybe_convert_to_ollama(agents, logger):
    """Sister pipeline switch (feat/ollama-sister): IW_LLM_BACKEND=ollama serves
    EVERY agent from Ollama Cloud (src/ollama_backend.py). Unset = production
    behaviour, byte-for-byte. Any other value aborts — no silent default."""
    backend = os.environ.get("IW_LLM_BACKEND", "").strip().lower()
    if not backend:
        return agents
    if backend != "ollama":
        raise SystemExit(f"IW_LLM_BACKEND={backend!r} is not supported (only 'ollama').")
    from src.ollama_backend import convert_agents_to_ollama
    logger.info("IW_LLM_BACKEND=ollama — converting all agents to Ollama Cloud")
    return convert_agents_to_ollama(agents)


async def main():
    args = parse_args()
    setup_logging()
    logger = logging.getLogger("independent_wire")

    if args.help_stages:
        _print_stage_help()
        return

    # Pre-pipeline: fetch feeds if requested
    if args.fetch:
        logger.info("Fetching feeds...")
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "fetch_feeds.py")],
        )
        if result.returncode != 0:
            logger.error("fetch_feeds.py failed (exit %d)", result.returncode)
            sys.exit(1)

    logger.info("Starting Independent Wire pipeline...")
    start = time.time()

    output_dir = ROOT / "output"
    if args.hydrated:
        agents = create_agents_hydrated()
        agents = _maybe_convert_to_ollama(agents, logger)
        run_stages, topic_stages, post_run_stages = build_hydrated_stages(
            agents,
            web_search_tool=web_search_tool,
            max_produce=args.max_produce,
            output_dir=output_dir,
        )
        valid_names = hydrated_stage_names()
    else:
        agents = create_agents()
        agents = _maybe_convert_to_ollama(agents, logger)
        run_stages, topic_stages, post_run_stages = build_production_stages(
            agents,
            web_search_tool=web_search_tool,
            max_produce=args.max_produce,
            output_dir=output_dir,
        )
        valid_names = production_stage_names()

    # Validate --from / --to against the active variant's stage names
    if args.from_step and args.from_step not in valid_names:
        logger.error(
            "--from %r is not a valid stage. Run with --help-stages for the "
            "%s stage list.",
            args.from_step,
            "hydrated" if args.hydrated else "production",
        )
        sys.exit(1)
    if args.to_step and args.to_step not in valid_names:
        logger.error(
            "--to %r is not a valid stage. Run with --help-stages for the "
            "%s stage list.",
            args.to_step,
            "hydrated" if args.hydrated else "production",
        )
        sys.exit(1)
    if args.from_step and args.to_step:
        if valid_names.index(args.to_step) < valid_names.index(args.from_step):
            logger.error(
                "--to %r is before --from %r in the stage order.",
                args.to_step, args.from_step,
            )
            sys.exit(1)

    # Resolve --reuse
    reuse_run_id = None
    reuse_run_date = None
    if args.reuse:
        _check_reuse_overwrite_safety(args.reuse, output_dir, args.force)
        try:
            reuse_run_date, reuse_run_id = _resolve_reuse(args.reuse, output_dir)
        except RuntimeError as e:
            logger.error("%s", e)
            sys.exit(1)

    if args.from_step and not reuse_run_id:
        logger.error("--from requires --reuse so prior snapshots can be loaded.")
        sys.exit(1)

    runner = PipelineRunner(
        run_stages=run_stages,
        topic_stages=topic_stages,
        post_run_stages=post_run_stages,
        output_dir=output_dir,
        from_stage=args.from_step,
        to_stage=args.to_step,
        reuse_run_id=reuse_run_id,
        reuse_run_date=reuse_run_date,
        topic_filter=args.topic,
    )

    if args.from_step or args.to_step or args.topic or args.reuse:
        logger.info(
            "Partial run:%s%s%s%s",
            f" --from {args.from_step}" if args.from_step else "",
            f" --to {args.to_step}" if args.to_step else "",
            f" --topic {args.topic}" if args.topic else "",
            f" --reuse {args.reuse}" if args.reuse else "",
        )

    try:
        run_bus = await runner.run()
        elapsed = time.time() - start

        manifest = run_bus.run_topic_manifest or []
        completed = [m for m in manifest if m["status"] == "success"]
        skipped = [m for m in manifest if m["status"] == "skipped"]
        failed = [m for m in manifest if m["status"] == "failed"]
        logger.info("Pipeline finished in %.1f seconds", elapsed)
        logger.info(
            "  Topics: %d completed, %d skipped, %d failed",
            len(completed), len(skipped), len(failed),
        )
        for m in completed:
            logger.info("  completed %s: %s", m["topic_id"], m.get("topic_slug", ""))
        for m in skipped:
            logger.info("  skipped %s: %s", m["topic_id"], m.get("topic_slug", ""))
        for m in failed:
            logger.info("  failed %s: %s", m["topic_id"], m.get("topic_slug", ""))

        # Degraded stages are invisible in the manifest: the topic status is
        # still "success" because the topic produced a package, and that is
        # exactly how 2026-09-14 topic 3 shipped 0 of 63 actors merged without
        # anyone noticing until the dossier was read. Surface them next to the
        # topic tallies, at ERROR, so a glance at the tail of the runner log
        # answers "was this a clean run?" (TASK-ALIAS-EMPTY-GATE).
        degraded_rows = degraded_stage_rows(run_bus)
        if degraded_rows:
            logger.error(
                "  Degraded stages: %d — this run is NOT clean", len(degraded_rows)
            )
            for r in degraded_rows:
                where = (
                    f"topic {r['topic_index']}"
                    if r.get("topic_index") is not None else "run-level"
                )
                logger.error(
                    "    %s (%s): %s",
                    r.get("stage", "?"), where,
                    r.get("degraded_reason", "unspecified"),
                )

        # Lost topics: no Topic Package at all — strictly worse than degraded,
        # so at least as loud (TASK-SILENT-TOPIC-DEATH-FIX O2). The banner
        # policy is unchanged (SUCCESS while >= 1 topic ships); the loss is
        # counted here, at ERROR, with the stage and the reason.
        lost_rows = lost_topic_rows(run_bus)
        if lost_rows:
            logger.error(
                "  Lost topics: %d — this run is NOT clean", len(lost_rows)
            )
            for r in lost_rows:
                logger.error(
                    "    topic %s (%s) at %s: %s: %s",
                    r.get("topic_index", "?"), r.get("topic_slug", "?"),
                    r.get("failed_stage", "?"), r.get("error_type", "?"),
                    r.get("error", "unspecified"),
                )

        # Post-pipeline: publish if requested and at least 1 topic succeeded
        if args.publish and completed:
            logger.info("Publishing site...")
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "publish.py")],
            )
            if result.returncode == 0:
                logger.info("Deploying to GitHub Pages...")
                subprocess.run(
                    ["git", "add", "site/"],
                    cwd=str(ROOT),
                )
                date_str = run_bus.run_date or "unknown"
                commit_msg = f"Publish {date_str}: {len(completed)} dossier{'s' if len(completed) != 1 else ''}"
                commit_result = subprocess.run(
                    ["git", "commit", "-m", commit_msg],
                    cwd=str(ROOT),
                    capture_output=True,
                    text=True,
                )
                if commit_result.returncode == 0:
                    push_result = subprocess.run(
                        ["git", "push"],
                        cwd=str(ROOT),
                        capture_output=True,
                        text=True,
                    )
                    if push_result.returncode == 0:
                        logger.info("Deployed: %s", commit_msg)
                    else:
                        logger.error("Git push failed: %s", push_result.stderr)
                elif "nothing to commit" in commit_result.stdout:
                    logger.info("No site changes to deploy")
                else:
                    logger.error("Git commit failed: %s", commit_result.stderr)

    except KeyboardInterrupt:
        logger.info("Pipeline interrupted by user.")
        sys.exit(1)
    except Exception as e:
        logger.error("Pipeline failed: %s", e, exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
