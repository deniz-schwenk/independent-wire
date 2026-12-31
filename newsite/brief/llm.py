"""Modellaufrufe über die Agenten des Repos: Ollama, oder OpenRouter mit denselben Modellen.

Jede Antwort wird gegen Schema und eigene Regeln geprüft. Verstöße gehen an das Modell zurück, höchstens
zweimal. Bleibt die Form falsch, übernimmt das Ersatzmodell einer anderen Familie.
"""
import json
import logging
import os
import time
from pathlib import Path

from . import schemas

log = logging.getLogger("brief")
PROMPTS = Path(__file__).parent / "prompts"

# Rolle: (Ordner, Schema, Modell, Denkstufe, Temperatur, top_p, Ausgabelimit, Ersatzmodell, Denkstufe des Ersatzes)
ROLES = {
    "notes": ("notes", schemas.NOTES, "deepseek-v4.1-flash", "high", None, None, 40_000, "deepseek-v4-pro", "high"),
    "brief": ("brief", schemas.BRIEF, "glm-5.4", "high", None, None, 40_000, "deepseek-v4-pro", "high"),
    "brief_check": ("check", schemas.CHECK, "deepseek-v4.1-flash", "high", None, None, 60_000, "deepseek-v4-pro", "high"),
    "dispute_check": ("disputes", schemas.DISPUTES, "deepseek-v4.1-flash", "high", None, None, 40_000, "deepseek-v4-pro", "high"),
    "voice_check": ("voices", schemas.VOICES, "glm-5.4", "high", None, None, 20_000, "deepseek-v4-pro", "high"),
    "sweep": ("sweep", schemas.SWEEP, "deepseek-v4.1-flash", "high", None, None, 40_000, "deepseek-v4-pro", "high"),
    "holder_check": ("holders", schemas.HOLDERS, "deepseek-v4-pro", "high", None, None, 40_000, "glm-5.4", "high"),
    "missing_check": ("missing", schemas.MISSING, "deepseek-v4.1-flash", "high", None, None, 24_000, "deepseek-v4-pro", "high"),
    "missing_read": ("missing", schemas.MISSING, "deepseek-v4.1-flash", "high", None, None, 40_000, "glm-5.4", "high"),
    "final_ask": ("final_ask", schemas.ASK, "deepseek-v4.1-flash", "high", None, None, 24_000, "deepseek-v4-pro", "high"),
    "final_read": ("final_read", schemas.READ, "deepseek-v4.1-flash", "high", None, None, 60_000, "deepseek-v4-pro", "medium"),
    "final_compare": ("final_compare", schemas.COMPARE, "deepseek-v4-pro", "high", None, None, 60_000, "glm-5.4", "high"),
    "final_positions": ("final_compare", schemas.COMPARE, "deepseek-v4.1-flash", "high", None, None, 60_000, "glm-5.4", "high"),
    "final_again": ("final_compare", schemas.COMPARE, "deepseek-v4.1-flash", "high", None, None, 60_000, "glm-5.4", "high"),
    "final_verify": ("final_verify", schemas.VERIFY, "deepseek-v4-pro", "high", None, None, 40_000, "glm-5.4", "high"),
    "final_second": ("final_verify", schemas.VERIFY, "glm-5.4", "high", None, None, 40_000, "deepseek-v4-pro", "high"),
    "themes": ("themes", schemas.THEMES, "glm-5.4", "high", None, None, 20_000, "deepseek-v4-pro", "high"),
    "de_check": ("german_check", schemas.GERMAN_CHECK, "glm-5.4", "high", None, None, 24_000, "deepseek-v4-pro", "high"),
    "de_again": ("german_check", schemas.GERMAN_CHECK, "deepseek-v4-pro", "high", None, None, 24_000, "deepseek-v4.1-flash", "high"),
    "brief_de": ("german", schemas.GERMAN, "deepseek-v4.1-flash", "high", None, None, 24_000, "deepseek-v4-pro", "high"),
}
# Verletzt ein Entwurf nur Regeln (ein Name zu lang, eine Kennung falsch), bessert ihn das kleine Modell nach. Alles neu zu schreiben kostete das Doppelte.
MEND = {"brief": "deepseek-v4.1-flash", "holder_check": "deepseek-v4.1-flash"}
# (Name, Anbieter der Reihe nach). Mehrere, weil Z.AI bei manchen Themen nur leere Antworten gibt (Taiwan, 29.12.2026).
# Nur Anbieter mit response_format, volle Genauigkeit (fp8) zuerst. Die DeepSeek-Namen tragen das Datum: Unter dem
# kurzen Namen führen andere Anbieter eine ältere Fassung.
OPENROUTER = {
    "glm-5.4": ("z-ai/glm-5.4", ["parasail/fp8", "modal", "z-ai/fp8", "crusoe"]), "glm-5.3-flash": ("z-ai/glm-5.3-flash", ["z-ai"]),
    "deepseek-v4.1-flash": ("deepseek/deepseek-v4.1-flash-1214", ["parasail/fp8", "relace/fp8", "deepinfra/fp8", "deepseek"]),
    "deepseek-v4-pro": ("deepseek/deepseek-v4-pro-0813", ["deepseek", "deepinfra/fp8", "parasail/fp8"]),
}


def dump(path, x):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(x, ensure_ascii=False, indent=1) + "\n", "utf-8")
    os.replace(tmp, path)


LAST = {"brief_de", "de_check", "de_again", "themes"}  # Dürfen bis zur vollen Kostengrenze. Alle anderen Rollen lassen ihnen ein Siebtel übrig.


class Failed(RuntimeError):
    pass


class Budget(RuntimeError):
    pass


def backend():
    """Ollama, solange der Zyklus unter der Sperre liegt; sonst OpenRouter."""
    forced = os.environ.get("IW_BRIEF_BACKEND")
    if forced:
        return forced
    from src import ollama_ledger
    return "ollama" if os.environ.get("OLLAMA_API_KEY") and not ollama_ledger.over_budget() else "openrouter"


def _agent(role, where, fallback=False, turn=0):
    """`turn` schiebt die Reihe der Anbieter weiter: Nach einer leeren oder kaputten Antwort ist der nächste dran."""
    from src.agent import Agent
    folder, schema, model, think, temp, top_p, limit, alt, alt_think = ROLES[role]
    if fallback == "mend":
        model, think, temp, top_p = MEND[role], "high", None, None
    elif fallback:
        model, think, temp, top_p = alt, alt_think, None, None
    if turn and "flash" in model and think == "high":
        think = "medium"  # Das kleine Modell denkt manchmal, bis für die Antwort kein Platz mehr ist (30.12.2026).
    slug, order = OPENROUTER[model]
    order = order[turn % len(order):] + order[:turn % len(order)]
    a = Agent(
        name=role + ("_mend" if fallback == "mend" else "_fallback" if fallback else ""), model=slug, system_prompt_path=str(PROMPTS / folder / "SYSTEM.md"),
        instructions_path=str(PROMPTS / folder / "INSTRUCTIONS.md"), temperature=temp, max_tokens=limit, provider="openrouter",
        reasoning=think, extra_body_override={"top_p": top_p} if top_p else None, output_schema=schema,
        provider_routing={"order": order, "allow_fallbacks": False}, structured_output_mode="json_object",
        # Auf dem Ollama-Weg wird der OpenRouter-Schlüssel nie benutzt und darf fehlen.
        api_key=None if where == "openrouter" else os.environ.get("OPENROUTER_API_KEY") or "unused",
    )
    if where == "ollama":
        from src import ollama_backend as ob, ollama_models
        tag = ollama_models.tag(model) if model.startswith("deepseek") else model
        a = ob.OllamaAgent.from_agent(a, tag, ob.reasoning_to_think(think))
    return a


class Caller:
    """Ruft Modelle, zählt Kosten, schreibt je Aufruf eine Protokollzeile."""

    def __init__(self, where=None, limit_usd=1.0, log_file=None, make=_agent):
        self.where, self.limit, self.spent, self.log_file, self.make = where or backend(), limit_usd, 0.0, log_file, make
        self.agents, self.by_role = {}, {}

    def _get(self, role, fallback, turn):
        k = (role, fallback, turn)
        if k not in self.agents:
            self.agents[k] = self.make(role, self.where, fallback, turn)
        return self.agents[k]

    def _note(self, **row):
        if self.log_file:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            with self.log_file.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **row}, ensure_ascii=False) + "\n")

    async def ask(self, role, context, check=lambda x: [], addendum="", tag=""):
        """-> (Antwort, offene Verstöße gegen `check`). Wirft Failed, wenn keine gültige Form zustande kommt."""
        from src.ollama_backend import SCHEMA_APPENDIX, schema_errors
        schema = ROLES[role][1]
        form = "" if self.where == "ollama" else SCHEMA_APPENDIX + json.dumps(schema, ensure_ascii=False)
        why = []
        for fallback in (False, True):
            best = None
            ctx, extra, turn = context, addendum, 0
            for attempt in (1, 2, 3):
                if attempt == 3 and not (best and best[1]):
                    break  # Ein dritter Versuch nur, wenn die Form stimmt und noch eine Regel offen ist.
                if self.spent >= self.limit * (1 if role in LAST else 0.85):
                    raise Budget(f"Kostengrenze {self.limit:.2f} $ erreicht")
                try:
                    who = "mend" if role in MEND and best and best[1] else fallback
                    res = await self._get(role, who, turn).run(context=ctx, instructions_addendum=(extra + form).strip() or None)
                except Exception as e:  # noqa: BLE001 - Transportfehler: Ersatzmodell statt Abbruch
                    why.append(f"{type(e).__name__}: {str(e)[:200]}")
                    self._note(role=role, tag=tag, fallback=fallback, attempt=attempt, error=why[-1])
                    break
                self.spent += res.cost_usd
                self.by_role[role] = round(self.by_role.get(role, 0) + res.cost_usd, 6)
                out = res.structured
                errs = schema_errors(out, schema) if out is not None else ["the answer is not one valid JSON object"]
                rules = [] if errs else check(out)
                self._note(role=role, tag=tag, fallback=fallback, attempt=attempt, mend=who == "mend", model=res.model, provider=res.provider, tokens=res.tokens_used,
                           usd=round(res.cost_usd, 6), seconds=res.duration_seconds, form_errors=errs[:12], rule_errors=rules[:20], **({"raw": (res.content or "")[:2_000]} if errs else {}))
                if not errs:
                    if best is None or len(rules) <= len(best[1]):
                        best = (out, rules)
                    if not rules:
                        return best
                why += errs[:5]
                turn += bool(errs)
                if out is None and not (res.content or "").strip():
                    continue  # Leere Antwort: dieselbe Frage an den nächsten Anbieter, es gibt nichts zu berichtigen.
                ctx = {**context, "previous_answer": out if out is not None else (res.content or "")[:20_000], "problems": errs + rules}
                extra = (addendum + "\n\n# CORRECTION\n\n`previous_answer` is your last answer to this task. `problems` lists what is wrong with it. "
                         "Return the complete corrected answer. Change what the problems name and nothing else.")
            if best:
                return best
        raise Failed(f"{role}: " + "; ".join(why[-6:]))
