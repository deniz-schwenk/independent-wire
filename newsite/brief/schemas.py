"""Ausgabeformen der Aufrufe. Nur Schlüsselwörter, die `src.ollama_backend.schema_errors` prüft.

Längen stehen hier großzügig. Die Zielmaße prüft `write.problems`: Ein Zeichen zu viel ist kein Formfehler,
der ein Ersatzmodell braucht, sondern eine Bitte um Kürzung.
"""


def obj(**props):
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


def text(lo, hi, null=False):
    return {"type": ["string", "null"] if null else "string", "minLength": lo, "maxLength": hi}


def arr(items, lo=0, hi=100):
    return {"type": "array", "minItems": lo, "maxItems": hi, "items": items}


SRC = text(7, 8)
STM = text(2, 6)

BRIEF = obj(
    must_know=arr(obj(line=text(5, 300), source_ids=arr(SRC, 1, 60), where=text(1, 4, True)), 2, 9),
    facts=arr(obj(statement=text(20, 260), stated_by=text(2, 90, True), source_ids=arr(SRC, 1, 12)), 0, 3),
    disputes=arr(obj(
        question=text(15, 170), kind={"type": "string", "enum": ["figure", "account", "assessment"]},
        answers=arr(obj(answer=text(1, 170), label=text(1, 80), value={"type": ["number", "null"]}, unit=text(1, 24, True),
                        held_by=text(2, 90), statement_ids=arr(STM, 1, 12)), 2, 8),
        why_not_both=text(5, 400)), 0, 3),
    summary=arr(obj(text=text(20, 400), source_ids=arr(SRC, 1, 10)), 2, 5),
    headline=text(15, 120),
    position_names=arr(obj(position_id=text(6, 7), short_name=text(3, 90)), 0, 40),
    missing_names=arr(obj(index={"type": "integer", "minimum": 0}, short_name=text(3, 90)), 0, 40),
)

VERDICTS = ["supported", "list_overreach", "scope_shift", "status_inflation", "attribution_dropped", "figure_conflict",
            "unsupported", "loaded_wording"]
PASSAGE = obj(source_id=text(6, 8), passage=text(8, 1500))
CHECK = obj(checks=arr(obj(
    unit_id=text(1, 8), evidence=arr(PASSAGE, 0, 3), contradicted_by={**PASSAGE, "type": ["object", "null"]},
    speaker=text(2, 90, True), verdict={"type": "string", "enum": VERDICTS},
    problem=text(0, 300, True), replacement=text(1, 300, True)), 1, 100))

# Warum zwei Antworten zugleich stimmen können. Was hier nicht passt, bleibt ein Streitpunkt.
COMPATIBLE = ["count_stages", "different_scope", "same_side", "not_aware", "plan_changed", "one_includes_other"]
DISPUTES = obj(disputes=arr(obj(
    id=text(2, 3),
    answers=arr(obj(id=text(2, 3), passages=arr(PASSAGE, 0, 3), refers_to=text(1, 400, True), said=text(1, 500, True), gap=text(1, 400, True), statement_ids=arr(STM, 0, 12),
                    status={"type": "string", "enum": ["holds", "not_said", "no_answer", "duplicate"]},
                    answer=text(1, 170, True), label=text(1, 80, True), held_by=text(2, 90, True)), 2, 8),
    question=text(15, 170, True),
    both_true=text(5, 400, True),
    because={"type": ["string", "null"], "enum": [*COMPATIBLE, None]}, verdict={"type": "string", "enum": ["dispute", "compatible", "unfair_question"]}, reason=text(1, 400, True)), 1, 4))

VOICES = obj(missing=arr(obj(
    id=text(2, 3), speakers=arr(text(1, 200), 0, 6), said_on_it=text(1, 400, True), verdict={"type": "string", "enum": ["missing", "partly", "present"]},
    short_name=text(3, 90, True)), 0, 40), wrong_names=arr(obj(id=text(2, 4), problem=text(3, 300), short_name=text(3, 90)), 0, 40))

THEMES = obj(assignments=arr(obj(
    dossier=text(17, 17), theme=text(4, 24, True), also=text(4, 24, True),
    new_theme={**obj(name_en=text(3, 48), name_de=text(3, 48), scope=text(10, 260)), "type": ["object", "null"]}), 1, 20))

GERMAN = obj(items=arr(obj(key=text(1, 24), de=text(1, 900)), 1, 200))

GROUP = ["government", "legislature", "judiciary", "military", "industry", "civil_society", "academia", "media", "international_org", "affected_community"]
NOTES = obj(positions=arr(obj(claim=text(10, 300), short_name=text(3, 90), statement_ids=arr(STM, 1, 90)), 0, 20),
            missing=arr(obj(short_name=text(3, 90), group={"type": "string", "enum": GROUP}, why=text(5, 300)), 0, 12))

SWEEP = obj(positions=arr(obj(id=text(3, 8), statement_ids=arr(STM, 0, 90)), 1, 20))

HOLDERS = obj(positions=arr(obj(id=text(2, 3), limited_to=text(2, 200, True), holders=arr(obj(id=text(3, 20), lines=arr(text(2, 6), 0, 90), why=text(3, 300), latin=text(2, 80, True), in_group={"type": "boolean"}, holds={"type": "boolean"}), 1, 60)), 1, 40))

MISSING = obj(missing=arr(obj(id=text(2, 3), heard=arr(obj(who=text(1, 200), source_id=text(3, 20, True), passage=text(1, 600, True)), 0, 6),
                              verdict={"type": "string", "enum": ["missing", "heard"]}, narrower=text(3, 90, True)), 0, 40))

GERMAN_CHECK = obj(changes=arr(obj(key=text(1, 24), reason=text(5, 500), de=text(1, 900)), 0, 120))

# Schlussredaktion
KEY = text(1, 12)
ASK = obj(questions=arr(obj(keys=arr(KEY, 1, 12), question=text(10, 300)), 1, 30))
READ = obj(answers=arr(obj(id=text(2, 3), passages=arr(PASSAGE, 0, 5), answer=text(1, 700), when=text(1, 200, True), differs=text(1, 500, True),
                           found={"type": "string", "enum": ["clear", "partly", "nothing"]}), 1, 30))
STATUS = ["fact", "claimed", "suspected", "planned", "denied", "no_comment"]
POINTS = ["speaker", "who", "day", "occasion", "span", "figure", "status"]
SIDE = obj(speaker=text(1, 120, True), day=text(1, 120, True), span=text(1, 120, True), status={"type": "string", "enum": STATUS})
MISMATCH = ["other_speaker", "other_time", "other_occasion", "other_period", "outdated", "less_certain", "contradicted", "one_sided", "no_dispute", "unsupported"]
COMPARE = obj(pieces=arr(obj(
    key=KEY, claims=arr(obj(claim=text(2, 300), answers=arr(text(2, 3), 0, 8), passages_say=text(1, 500, True), page=SIDE, passages={**SIDE, "type": ["object", "null"]},
                            differs=arr({"type": "string", "enum": POINTS}, 0, 7), verdict={"type": "string", "enum": ["match", "not_covered", *MISMATCH]}), 1, 8),
    edit={**obj(passages=arr(PASSAGE, 0, 4), problem=text(5, 400), severity={"type": "string", "enum": ["severe", "minor"]}, after=text(1, 800, True)), "type": ["object", "null"]}), 1, 40))
VERIFY = obj(verdicts=arr(obj(key=KEY, reason=text(5, 500), verdict={"type": "string", "enum": ["accept", "fix", "reject"]}, after=text(1, 800, True)), 1, 90))
