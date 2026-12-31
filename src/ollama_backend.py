"""Ollama-Cloud backend for the whole pipeline (built and proven as the sister pipeline).

Activated only by ``IW_LLM_BACKEND=ollama`` (see scripts/run.py). Production
(OpenRouter / DeepSeek direct) is untouched when the variable is unset.

Why a separate agent class instead of ``provider="ollama_cloud"``
-------------------------------------------------------------------
Probed against ollama.com on 2026-12-04 (all models we use):

* Ollama Cloud enforces NO output structure: neither ``format: <schema>`` /
  ``response_format: json_schema`` nor plain JSON mode (``format: "json"`` /
  ``json_object``) constrains decoding. Models prepend prose, emit illegal enum
  values and add forbidden keys. Every structural guarantee the OpenRouter
  strict-schema route gives for free must therefore be rebuilt in Python:
  extract JSON -> validate against the FULL production schema -> targeted
  corrective retry quoting the concrete violations -> ``structured=None`` (the
  existing fallback wrappers then engage, loudly). The Pydantic bus
  (``extra="forbid"``) stays as the second line behind this.
* Invalid ``think`` values (``"xhigh"``, even ``"bogus"``) are accepted
  silently. The allowed tiers are therefore whitelisted here and checked at
  conversion time — an unknown tier aborts the run before any call.
* Pro plan = 3 concurrent requests per ACCOUNT; extra requests queue and are
  rejected once the queue is full. One process-wide semaphore caps this
  process at ``IW_OLLAMA_MAX_CONCURRENCY`` (default 3), across parallel
  Phase-1 chunks and the triple bias extraction alike; 429/5xx back off.
* Responses carry token counts but no price. Cost is computed from a
  versioned price table (ollama.com/pricing, fetched 2026-12-04), including
  the DeepSeek off-peak window, and capped per process
  (``IW_OLLAMA_RUN_BUDGET_USD``).

The native ``/api/chat`` endpoint is used (streamed NDJSON): it is the endpoint
whose ``think`` parameter is documented, it returns ``thinking`` separately
from ``content``, and streaming avoids idle-timeouts on long max-effort calls.
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging
import os
import random
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from src import ollama_ledger, ollama_models
from src.agent import Agent, AgentAPIError, AgentError, AgentResult

logger = logging.getLogger(__name__)

OLLAMA_CHAT_URL = os.environ.get("IW_OLLAMA_CHAT_URL", "https://ollama.com/api/chat")

# --- think tiers --------------------------------------------------------------
# Only these reach the wire. Ollama accepts ANY value without error, so the
# whitelist is the only thing standing between a typo and a silent default.
ALLOWED_THINK: frozenset = frozenset({False, True, "low", "medium", "high", "max"})

# Production reasoning vocabulary -> Ollama think tier. ``xhigh`` maps to ``max``
# (WP-OLLAMA-1b, 2026-07-05: Ollama's top tier is ``max``).
_REASONING_TO_THINK: dict[Any, Any] = {
    None: False,
    "none": False,
    "minimal": "low",
    "low": "low",
    "medium": "medium",
    "high": "high",
    "xhigh": "max",
    "max": "max",
    True: True,
    False: False,
}


def reasoning_to_think(reasoning: Any) -> Any:
    """Map a production ``reasoning`` setting to an Ollama ``think`` tier."""
    if isinstance(reasoning, dict):
        if "effort" in reasoning:
            return reasoning_to_think(reasoning["effort"])
        return bool(reasoning.get("enabled", True))
    if reasoning in _REASONING_TO_THINK:
        return _REASONING_TO_THINK[reasoning]
    raise AgentError(f"ollama_backend: no think mapping for reasoning={reasoning!r}")


# --- model assignment -----------------------------------------------------------
# Keyed by Agent.name so EVERY agent is mapped explicitly; an agent missing from
# this table aborts the conversion (no silent "default model"). Newest Ollama
# iteration per family (Deniz, 2026-12-04): glm-5.4 replaces glm-5.2/glm-5.3,
# glm-5.3-flash is the newest flash GLM. The DeepSeek builds are dated tags
# (deepseek-v4.1-flash:MMDD, deepseek-v4-pro:MMDD); the newest one is resolved
# each morning by scripts/ollama_gate.py and read here from the state file
# (src/ollama_models.py; pins 1017 / 0813 when no state exists).
# Fallbacks are cross-family so a model-specific failure does not repeat.
# Value: (model, think) — think None means "derive from the agent's reasoning".
GLM_FLAGSHIP = "glm-5.4"
GLM_FLASH = "glm-5.3-flash"
DS_FLASH = ollama_models.tag("deepseek-v4.1-flash")
DS_PRO = ollama_models.tag("deepseek-v4-pro")

MODEL_MAP: dict[str, tuple[str, Any]] = {
    # DeepSeek-flash stages (same build as production) + cross-family fallback
    "curator_topic_discovery": (DS_FLASH, None),
    "curator_topic_discovery_fallback": (GLM_FLASH, None),
    "researcher_assemble": (DS_FLASH, None),
    "researcher_assemble_fallback": (GLM_FLASH, None),
    "resolve_actor_aliases": (DS_FLASH, None),
    "resolve_actor_aliases_fallback": (GLM_FLASH, None),
    "bias_candidate_extractor": (DS_FLASH, None),
    "bias_candidate_extractor_fallback": (GLM_FLASH, None),
    "consolidator": (DS_FLASH, None),
    "consolidator_fallback": (GLM_FLASH, None),
    "hydration_aggregator_phase1": (DS_FLASH, None),
    "hydration_aggregator_phase1_fallback": (GLM_FLASH, None),
    # GLM flagship stages: glm-5.2 / glm-5.3 -> glm-5.4
    "editor": (GLM_FLAGSHIP, None),            # xhigh -> max
    "editor_fallback": (DS_PRO, "high"),
    "writer": (GLM_FLAGSHIP, None),            # xhigh -> max
    "writer_fallback": (DS_PRO, "high"),
    "perspective": (GLM_FLAGSHIP, None),       # high
    "perspective_repair": (GLM_FLAGSHIP, None),  # high
    "perspective_verify": (GLM_FLASH, None),   # high
    "perspective_verify_repair": (GLM_FLASH, None),  # high
    "perspective_verify_fallback": (DS_PRO, "high"),
    "perspective_fallback": (DS_PRO, "high"),
    "bias_judge": (GLM_FLAGSHIP, None),        # high
    "bias_judge_fallback": (DS_PRO, "high"),
    # GLM flash stages
    "qa_analyze": (GLM_FLASH, None),           # max
    "qa_analyze_second": (GLM_FLASH, None),    # max
    "qa_analyze_fallback": (DS_PRO, "high"),
    "hydration_aggregator_phase2": (GLM_FLASH, None),  # max
    "hydration_aggregator_phase2_second": (GLM_FLASH, None),  # max
    "hydration_aggregator_phase2_fallback": (DS_PRO, "high"),
    # Planner ladder: v4-pro -> glm-5.4 -> v4.1-flash
    "researcher_hydrated_plan": (DS_PRO, None),            # low
    "researcher_hydrated_plan_dated": (GLM_FLAGSHIP, "high"),
    "researcher_hydrated_plan_incumbent": (DS_FLASH, "medium"),
    # Not wired into the hydrated variant; mapped so nothing is left on OpenRouter.
    "assign_clusters": (DS_FLASH, False),
    "researcher_plan": (DS_PRO, "low"),
}

# --- pricing ---------------------------------------------------------------------
# USD per 1M tokens (input, output), ollama.com/pricing fetched 2026-12-04.
# Native /api/chat reports no cached-token count, so input is priced uncached:
# an upper bound, never an under-report.
OLLAMA_PRICING_VERSION = "ollama.com/pricing @ 2026-12-04"
OLLAMA_PRICES: dict[str, dict[str, tuple[float, float]]] = {
    "glm-5.4": {"peak": (1.40, 4.40)},
    "glm-5.3": {"peak": (1.40, 4.40)},
    "glm-5.2": {"peak": (1.40, 4.40)},
    "glm-5.3-flash": {"peak": (0.15, 0.50)},
    "deepseek-v4.1-flash": {"peak": (0.30, 1.20), "offpeak": (0.15, 0.60)},
    "deepseek-v4-pro": {"peak": (1.32, 3.96), "offpeak": (0.66, 1.98)},
}


def ollama_price_window(now: datetime | None = None) -> str:
    """Ollama off-peak: outside 12:00-18:00 UTC on weekdays, all weekend."""
    t = now or datetime.now(timezone.utc)
    if t.weekday() < 5 and 12 <= t.hour < 18:
        return "peak"
    return "offpeak"


def ollama_cost_usd(model: str, prompt_tokens: int, completion_tokens: int,
                    now: datetime | None = None) -> float:
    base = model.split(":")[0]
    table = OLLAMA_PRICES.get(base)
    if table is None:
        raise AgentError(
            f"ollama_backend: model {model!r} has no price in {OLLAMA_PRICING_VERSION}; "
            "refusing to run unpriced (the budget guard would be blind)."
        )
    window = ollama_price_window(now)
    p_in, p_out = table.get(window) or table["peak"]
    return (prompt_tokens * p_in + completion_tokens * p_out) / 1_000_000


# --- schema validation -------------------------------------------------------------
# Full validator over every keyword src/schemas.py uses. Unlike the boolean
# _matches in src/qa_fallback.py it returns the violations, because they are
# fed back to the model in the corrective retry. Any keyword it does not know
# is rejected at conversion time (assert_schema_supported), so a future schema
# change cannot silently weaken validation.
SUPPORTED_KEYWORDS = frozenset({
    "type", "properties", "required", "additionalProperties", "items",
    "enum", "minimum", "maximum", "minItems", "maxItems", "minLength",
    "maxLength", "description", "title",
})
_PY_TYPES: dict[str, Any] = {
    "object": dict, "array": list, "string": str, "boolean": bool,
    "integer": int, "number": (int, float), "null": type(None),
}


def assert_schema_supported(schema: Any, path: str = "$") -> None:
    if isinstance(schema, dict):
        for k, v in schema.items():
            if k == "properties":
                if not isinstance(v, dict):
                    raise AgentError(f"schema {path}: 'properties' must be an object")
                for pk, pv in v.items():
                    assert_schema_supported(pv, f"{path}.{pk}")
                continue
            if k not in SUPPORTED_KEYWORDS:
                raise AgentError(
                    f"ollama_backend: schema keyword {k!r} at {path} is not "
                    "validated locally — extend schema_errors() before using it."
                )
            if k == "items":
                assert_schema_supported(v, f"{path}[]")
            elif k == "additionalProperties" and isinstance(v, dict):
                assert_schema_supported(v, f"{path}.*")


def _type_ok(value: Any, t: str) -> bool:
    py = _PY_TYPES.get(t)
    if py is None:
        return True
    if t in ("integer", "number") and isinstance(value, bool):
        return False
    if t == "integer" and isinstance(value, float):
        return False  # JSON integers only
    if t != "boolean" and isinstance(value, bool):
        return False
    return isinstance(value, py)


def wrap_bare_array(value: Any, schema: dict | None) -> Any:
    """Lossless envelope repair: a bare JSON array where the schema declares an
    object whose ONLY property is an array becomes ``{<that property>: value}``.

    Several prompts end with "output only the JSON array" while their schema
    wraps that array in a one-key envelope purely to satisfy strict decoding
    (see RESEARCHER_PLAN_SCHEMA). Strict decoding forces the envelope on
    OpenRouter; Ollama Cloud decodes freely, so the model follows the prompt and
    the validator used to reject a perfectly good plan (14 of 24 planner calls in
    the 2026-12-05..12 comparison needed a corrective retry for exactly this).
    Anything else is returned untouched and judged by the validator as before.
    """
    if not isinstance(value, list) or not isinstance(schema, dict):
        return value
    props = schema.get("properties") or {}
    if schema.get("type") == "object" and len(props) == 1:
        (key, sub_schema), = props.items()
        if isinstance(sub_schema, dict) and sub_schema.get("type") == "array":
            return {key: value}
    return value


def schema_errors(value: Any, schema: dict, path: str = "$", limit: int = 40) -> list[str]:
    """Every violation of ``schema`` by ``value`` (capped at ``limit``)."""
    errs: list[str] = []

    def add(msg: str) -> None:
        if len(errs) < limit:
            errs.append(msg)

    def walk(v: Any, s: dict, p: str) -> None:
        if len(errs) >= limit:
            return
        declared = s.get("type")
        if declared is not None:
            types = declared if isinstance(declared, list) else [declared]
            if not any(_type_ok(v, t) for t in types):
                add(f"{p}: expected type {declared}, got {type(v).__name__}")
                return
        if "enum" in s and v not in s["enum"]:
            add(f"{p}: value {v!r} not in allowed values {s['enum']}")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            if "minimum" in s and v < s["minimum"]:
                add(f"{p}: {v} < minimum {s['minimum']}")
            if "maximum" in s and v > s["maximum"]:
                add(f"{p}: {v} > maximum {s['maximum']}")
        if isinstance(v, str):
            if "minLength" in s and len(v) < s["minLength"]:
                add(f"{p}: string shorter than {s['minLength']}")
            if "maxLength" in s and len(v) > s["maxLength"]:
                add(f"{p}: string longer than {s['maxLength']}")
        if isinstance(v, dict):
            props = s.get("properties", {})
            for key in s.get("required", []):
                if key not in v:
                    add(f"{p}: missing required field {key!r}")
            addl = s.get("additionalProperties", True)
            for key, sub in v.items():
                if key in props:
                    walk(sub, props[key], f"{p}.{key}")
                elif addl is False:
                    add(f"{p}: field {key!r} is not allowed (allowed: {sorted(props)})")
                elif isinstance(addl, dict):
                    walk(sub, addl, f"{p}.{key}")
        if isinstance(v, list):
            if "minItems" in s and len(v) < s["minItems"]:
                add(f"{p}: needs at least {s['minItems']} items, got {len(v)}")
            if "maxItems" in s and len(v) > s["maxItems"]:
                add(f"{p}: at most {s['maxItems']} items allowed, got {len(v)}")
            item_s = s.get("items")
            if isinstance(item_s, dict):
                for i, item in enumerate(v):
                    walk(item, item_s, f"{p}[{i}]")

    walk(value, schema, path)
    return errs


# --- process-wide orchestration ------------------------------------------------------
_SEMAPHORES: dict[int, asyncio.Semaphore] = {}
_SPEND = {"usd": 0.0}


def _semaphore() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    sem = _SEMAPHORES.get(id(loop))
    if sem is None:
        n = int(os.environ.get("IW_OLLAMA_MAX_CONCURRENCY", "3"))
        if n < 1:
            raise AgentError("IW_OLLAMA_MAX_CONCURRENCY must be >= 1")
        sem = asyncio.Semaphore(n)
        _SEMAPHORES[id(loop)] = sem
    return sem


def _budget_usd() -> float:
    return float(os.environ.get("IW_OLLAMA_RUN_BUDGET_USD", "3.0"))


def spent_usd() -> float:
    return _SPEND["usd"]


def _call_log_path() -> Path:
    override = os.environ.get("IW_OLLAMA_CALL_LOG")
    if override:
        return Path(override)
    return Path.home() / "iw-logs" / f"ollama-calls-{date.today().isoformat()}.jsonl"


def _log_call(entry: dict) -> None:
    try:
        p = _call_log_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as e:  # logging must never kill a run
        logger.warning("ollama_backend: call log not written: %s", e)


RETRYABLE = {408, 425, 429, 500, 502, 503, 504, 529}
MAX_TRANSPORT_RETRIES = 5
MAX_SCHEMA_RETRIES = 2
BASE_DELAY = 3.0

SCHEMA_APPENDIX = (
    "\n\n## Output format (mandatory)\n"
    "Respond with ONE JSON value and nothing else: no prose before or after, "
    "no markdown code fences, no comments. It must validate against this JSON "
    "Schema exactly — every required field present, no fields that are not "
    "listed, enum fields only with the listed values, correct types:\n"
)


class OllamaAgent(Agent):
    """An :class:`Agent` served by Ollama Cloud with Python-side structure guarantees.

    Built from an existing production Agent via :meth:`from_agent`, so prompts,
    temperature, max_tokens, schema and name stay exactly as configured; only
    model, think tier and transport change.
    """

    @classmethod
    def from_agent(cls, agent: Agent, model: str, think: Any) -> "OllamaAgent":
        if agent.tools:
            raise AgentError(
                f"ollama_backend: agent {agent.name!r} uses tools; the native "
                "Ollama path implements no tool loop."
            )
        if think not in ALLOWED_THINK:
            raise AgentError(
                f"ollama_backend: think={think!r} for agent {agent.name!r} is not "
                f"one of {sorted(map(str, ALLOWED_THINK))} — Ollama would accept "
                "it silently, so it is refused here."
            )
        if agent.output_schema is not None:
            assert_schema_supported(agent.output_schema)
        new = cls.__new__(cls)
        new.__dict__.update(copy.copy(agent.__dict__))
        new.original_model = agent.model
        new.original_provider = agent.provider
        new.model = model
        new.provider = "ollama_cloud"
        new.base_url = OLLAMA_CHAT_URL
        new.think = think
        new.reasoning = think
        new._provider_routing = {}
        new._client = None  # the OpenAI client is never used on this path
        key = os.environ.get("OLLAMA_API_KEY")
        if not key:
            raise AgentError("ollama_backend: OLLAMA_API_KEY is not set")
        new._ollama_key = key
        new.last_schema_retries = 0
        new.last_schema_valid = None
        return new

    # -- transport ------------------------------------------------------------
    def _options(self) -> dict:
        opts: dict = {"num_predict": int(self.max_tokens)}
        if self.temperature is not None:
            opts["temperature"] = self.temperature
        for k in ("top_p", "top_k", "min_p", "seed"):
            if k in self._extra_body_override:
                opts[k] = self._extra_body_override[k]
        return opts

    async def _chat(self, messages: list[dict]) -> dict:
        """One streamed /api/chat call under the global semaphore, with retries."""
        if _SPEND["usd"] >= _budget_usd():
            raise AgentAPIError(
                f"Agent '{self.name}': Ollama run budget exhausted "
                f"(${_SPEND['usd']:.2f} >= ${_budget_usd():.2f}, IW_OLLAMA_RUN_BUDGET_USD)"
            )
        body = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "think": self.think,
            "options": self._options(),
        }
        headers = {"Authorization": f"Bearer {self._ollama_key}"}
        timeout = httpx.Timeout(connect=30.0, read=600.0, write=60.0, pool=None)
        last_err: str = ""
        for attempt in range(MAX_TRANSPORT_RETRIES + 1):
            async with _semaphore():
                t0 = time.monotonic()
                content: list[str] = []
                thinking: list[str] = []
                final: dict = {}
                try:
                    async with httpx.AsyncClient(timeout=timeout) as client:
                        async with client.stream("POST", OLLAMA_CHAT_URL, json=body,
                                                 headers=headers) as resp:
                            if resp.status_code != 200:
                                text = (await resp.aread()).decode("utf-8", "replace")[:500]
                                if resp.status_code not in RETRYABLE:
                                    raise AgentAPIError(
                                        f"Agent '{self.name}': Ollama HTTP "
                                        f"{resp.status_code}: {text}",
                                        status_code=resp.status_code,
                                    )
                                last_err = f"HTTP {resp.status_code}: {text}"
                            else:
                                async for line in resp.aiter_lines():
                                    if not line.strip():
                                        continue
                                    chunk = json.loads(line)
                                    if chunk.get("error"):
                                        raise httpx.HTTPError(str(chunk["error"]))
                                    msg = chunk.get("message") or {}
                                    if msg.get("content"):
                                        content.append(msg["content"])
                                    if msg.get("thinking"):
                                        thinking.append(msg["thinking"])
                                    if chunk.get("done"):
                                        final = chunk
                                if not final:
                                    raise httpx.HTTPError("stream ended without done=true")
                                final["_content"] = "".join(content)
                                final["_thinking_chars"] = len("".join(thinking))
                                final["_seconds"] = time.monotonic() - t0
                                return final
                except AgentAPIError:
                    raise
                except (httpx.HTTPError, json.JSONDecodeError) as e:
                    last_err = f"{type(e).__name__}: {e}"
            if attempt < MAX_TRANSPORT_RETRIES:
                delay = BASE_DELAY * (2 ** attempt) + random.uniform(0, 1.5)
                logger.warning(
                    "Agent '%s': Ollama transport error (%s), retry %d/%d in %.1fs",
                    self.name, last_err[:200], attempt + 1, MAX_TRANSPORT_RETRIES, delay,
                )
                await asyncio.sleep(delay)
        raise AgentAPIError(
            f"Agent '{self.name}': Ollama call failed after "
            f"{MAX_TRANSPORT_RETRIES} retries: {last_err}"
        )

    # -- main entry -----------------------------------------------------------
    async def run(
        self,
        message: str = "",
        context: dict | None = None,
        output_schema: dict | None = None,
        instructions_addendum: str | None = None,
    ) -> AgentResult:
        start = time.monotonic()
        if output_schema is None:
            output_schema = self.output_schema
        elif output_schema is not self.output_schema:
            assert_schema_supported(output_schema)

        system_prompt = self._build_system_prompt()
        if output_schema:
            system_prompt += SCHEMA_APPENDIX + json.dumps(
                output_schema, ensure_ascii=False, indent=1
            )
        user_message = self._build_user_message(
            message=message,
            context=context,
            memory=self._load_memory(),
            instructions_addendum=instructions_addendum,
        )
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]

        total_tokens = 0
        total_cost = 0.0
        structured: Any = None
        content = ""
        first_try_valid: bool | None = None
        schema_retries = 0
        errors: list[str] = []
        done_reason = ""

        for attempt in range(MAX_SCHEMA_RETRIES + 1):
            final = await self._chat(messages)
            content = final["_content"]
            done_reason = final.get("done_reason", "")
            p_tok = int(final.get("prompt_eval_count") or 0)
            c_tok = int(final.get("eval_count") or 0)
            cost = ollama_cost_usd(self.model, p_tok, c_tok)
            total_tokens += p_tok + c_tok
            total_cost += cost
            _SPEND["usd"] += cost

            if not output_schema:
                structured = None
                break

            parsed = self._parse_json(content) if content else None
            parsed = wrap_bare_array(parsed, output_schema)
            if parsed is None:
                errors = [
                    "the response is not parseable JSON"
                    + (" (output was cut off at the token limit)" if done_reason == "length" else "")
                ]
            else:
                errors = schema_errors(parsed, output_schema)
            if attempt == 0:
                first_try_valid = not errors
            if not errors:
                structured = parsed
                break
            if attempt == MAX_SCHEMA_RETRIES:
                structured = None
                break
            schema_retries += 1
            logger.warning(
                "Agent '%s': Ollama output violates the schema (%d issue(s)), "
                "corrective retry %d/%d: %s",
                self.name, len(errors), schema_retries, MAX_SCHEMA_RETRIES,
                "; ".join(errors[:5]),
            )
            messages.append({"role": "assistant", "content": content})
            messages.append({
                "role": "user",
                "content": (
                    "Your previous answer is invalid and cannot be used. Problems:\n- "
                    + "\n- ".join(errors)
                    + "\n\nReturn the COMPLETE corrected answer as ONE JSON value that "
                    "validates against the schema in the system prompt. Keep all "
                    "content that was correct; change only what is needed to fix the "
                    "problems. No prose, no code fences."
                ),
            })

        duration = time.monotonic() - start
        valid = (not output_schema) or structured is not None
        if output_schema and structured is None:
            logger.error(
                "Agent '%s': Ollama output still schema-invalid after %d corrective "
                "retries — returning structured=None so the stage's fallback / "
                "degradation path engages. Last issues: %s",
                self.name, MAX_SCHEMA_RETRIES, "; ".join(errors[:8]),
            )
        logger.info(
            "Agent '%s': completed in %.1fs, %d tokens | channel=ollama_cloud "
            "served_model=%s think=%r cost_usd=%.6f schema_retries=%d valid=%s "
            "run_spend=%.4f",
            self.name, duration, total_tokens, self.model, self.think, total_cost,
            schema_retries, valid, _SPEND["usd"],
        )
        _log_call({
            "ts": datetime.now(timezone.utc).isoformat(),
            "agent": self.name,
            "model": self.model,
            "original_model": getattr(self, "original_model", ""),
            "think": self.think,
            "tokens": total_tokens,
            "cost_usd": round(total_cost, 6),
            "seconds": round(duration, 1),
            "schema": bool(output_schema),
            "first_try_valid": first_try_valid,
            "schema_retries": schema_retries,
            "final_valid": valid,
            "done_reason": done_reason,
            "last_errors": errors[:5] if not valid else [],
        })

        ollama_ledger.record("llm", total_cost, agent=self.name, model=self.model)

        self.last_cost_usd += total_cost
        self.last_tokens += total_tokens
        self.last_model_used = self.model
        self.last_provider_used = "ollama_cloud"
        self.last_schema_retries = schema_retries
        self.last_schema_valid = valid
        return AgentResult(
            content=content,
            structured=structured,
            tool_calls=[],
            tokens_used=total_tokens,
            cost_usd=total_cost,
            model=self.model,
            duration_seconds=round(duration, 2),
            provider="ollama_cloud",
            response_id="",
        )


# --- conversion of the whole agent tree ------------------------------------------------

def _iter_agent_slots(obj: Any, path: str, seen: set, depth: int = 0):
    """Yield (owner, key, agent, path) for every Agent reachable from ``obj``."""
    if id(obj) in seen or depth > 8:
        return
    seen.add(id(obj))
    if isinstance(obj, dict):
        items = list(obj.items())
        container = obj
    elif isinstance(obj, list):
        items = list(enumerate(obj))
        container = obj
    elif hasattr(obj, "__dict__") and not isinstance(obj, (str, bytes, Path)):
        items = list(vars(obj).items())
        container = None
    else:
        return
    for key, val in items:
        sub = f"{path}.{key}" if container is None else f"{path}[{key!r}]"
        if isinstance(val, Agent):
            yield (obj, key, val, sub)
        elif isinstance(val, (dict, list)) or (
            hasattr(val, "__dict__") and type(val).__module__.startswith("src.")
        ):
            yield from _iter_agent_slots(val, sub, seen, depth + 1)


def convert_agents_to_ollama(agents: dict) -> dict:
    """Replace EVERY Agent in the (wrapped) agent tree by an OllamaAgent, in place.

    Fails loudly if any agent has no entry in MODEL_MAP, if a think tier is not
    whitelisted, or if a schema uses a keyword the local validator cannot check.
    A second walk asserts that no non-Ollama Agent survived.
    """
    converted: dict[int, OllamaAgent] = {}
    report: list[str] = []
    for owner, key, agent, path in list(_iter_agent_slots(agents, "agents", set())):
        if isinstance(agent, OllamaAgent):
            continue
        if id(agent) in converted:
            new = converted[id(agent)]
        else:
            if agent.name not in MODEL_MAP:
                raise AgentError(
                    f"ollama_backend: agent {agent.name!r} at {path} has no MODEL_MAP "
                    "entry — refusing to guess a model."
                )
            model, think = MODEL_MAP[agent.name]
            if think is None:
                think = reasoning_to_think(agent.reasoning)
            new = OllamaAgent.from_agent(agent, model, think)
            converted[id(agent)] = new
            report.append(
                f"{agent.name}: {agent.model} [{agent.provider}, reasoning={agent.reasoning!r}]"
                f" -> {model} [ollama_cloud, think={think!r}]"
            )
        if isinstance(owner, (dict, list)):
            owner[key] = new
        else:
            setattr(owner, key, new)

    leftovers = [
        p for _, _, a, p in _iter_agent_slots(agents, "agents", set())
        if not isinstance(a, OllamaAgent)
    ]
    if leftovers:
        raise AgentError(f"ollama_backend: agents left unconverted: {leftovers}")
    for line in report:
        logger.info("ollama_backend: %s", line)
    logger.info(
        "ollama_backend: %d agents converted; max concurrency %s; run budget $%.2f; %s",
        len(converted), os.environ.get("IW_OLLAMA_MAX_CONCURRENCY", "3"),
        _budget_usd(), OLLAMA_PRICING_VERSION,
    )
    return agents
