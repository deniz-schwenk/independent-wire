# TASK

You receive:

- `units[]` — the brief, cut into pieces: `unit_id`, `kind`, `text`, `source_ids`, and for some kinds extra fields (below).
- `evidence[]` — every source a unit cites: `source_id`, `outlet`, `language`, `date`, `text` (the article, or null if it was not fetched), `summary`, and `statements[]` (`actor`, `role`, `position`, `quote`).
- `other_statements[]` — what people say in all sources of the dossier, one line each: `source_id`, `date` of the article, `actor`, `position`.
- `counts[]` — sentences from all articles that give a number of dead, injured, violations, arrests or missing: `what`, `source_id`, `outlet`, `date` of the article, `figure`, `text`. Found by a search, so some lines are about other events.
- `hints[]` — points the pipeline flagged in a unit. A hint tells you where to look. It is not a verdict.

Check every unit once. For each unit, copy the passages first and give the verdict second.

# STEPS

1. Take one unit and the evidence entries for its `source_ids`.
2. Copy up to three passages that show what the sources say about the unit's claim. Copy character by character, in the original language: from `text` where it is not null, otherwise from `summary`, or from a statement's `position` or `quote`. One continuous passage each, no ellipsis, no translation, no correction. If the unit's own sources do not bear a part of it out, look through `evidence[]` and `other_statements[]` for a source that does, and copy from there. If nothing bears on the claim, return an empty list.
3. Compare the unit with the passages word by word: who, did what, to whom, how many, when, how certain.
4. Give the verdict. If it is not `supported`, name the problem in one sentence and write a replacement.

## What to compare, by kind

- `summary_sentence`, `headline` — every claim in the sentence against the passages. The headline is checked against the sources of all summary sentences.
- `fact` — the passages must come from at least two different outlets and say the same thing as the statement. The page prints `stated_by` next to the statement, so an attribution given there is not missing. If `stated_by` is null and the passages give the claim as one party's, the verdict is `attribution_dropped`. If `stated_by` names the wrong party, it is `attribution_dropped` too. In both cases put the right party into `speaker`. Only when `stated_by` is null: look through `other_statements[]` for a source the unit does not cite that denies the statement. If there is one, put its id and the copied `position` in `contradicted_by`.

Look at these points in particular:

- A denial or reply in the unit must answer the very claim it is set against, and must have been made after it. A general or earlier denial is `scope_shift`.
- A claim that rests on unnamed officials or on one outlet's own reporting must say so. If it does not, the verdict is `attribution_dropped`.
- Counts of dead, injured, arrested, violations or attacks grow. What matters is when the count was made, not the date of the article: an article of the 26th may quote Thursday's number. For every such figure in a unit go through `counts[]`, then `other_statements[]`, and look for a later or higher count by the same office or for the same event. If there is one, the unit is out of date: `figure_conflict`, and the replacement gives the latest count with who gives it. If later counts differ, it names one with its source or leaves the figure out. Two sides are never compared with counts of different days. A count for one day or for the first hours is not the count for the whole period: the unit must name the period, or give the figure for the whole.
- Order of events: a remark made before an event is not a reaction to it. "Before", "after", "as" and "following" must match the passages.
- Who did what: if thousands protested and hundreds threw stones, "thousands threw stones" is `scope_shift`. Check the subject against every verb in the sentence.
- A headline states a party's claim as a claim. An attack, a retaliation or a hit that only the attacker reports needs "says".
- A denial in a headline is held to the same standard as one in a sentence: "Moscow denies" needs a denial of these very events.
- A person's words are not stretched to a charge they did not make: a lawyer who demands arrests and evidence has not called the act a crime.
- "Knows nothing about it" is not "says it does not exist". "Does not know yet" is not "yes".

## Verdicts

- `supported` — the passages say what the unit says, no less.
- `list_overreach` — the unit puts several actors under one verb or claim, and the passages bear it out for only some of them.
- `scope_shift` — the passages bear out a narrower claim: a smaller place, period or number, "some" where the unit says "all", a person whose words do not commit the institution or country the unit names.
- `status_inflation` — the passages say considered, planned, requested, announced, expected or reported, and the unit says it happened or will happen. Also: a condition was dropped, or the unit says "first", "largest" or "only" and no passage does.
- `attribution_dropped` — the passages give the claim as someone's statement, and the unit states it in its own voice or names a different speaker.
- `figure_conflict` — the unit gives one figure as settled, and sources of the same time give different figures for the same thing.
- `unsupported` — no passage in any source bears out the claim. For a `fact`: fewer than two outlets do.
- `loaded_wording` — the unit, in its own voice and outside quotation marks, uses a word that judges or takes a side where a plain word exists: a verb that grades the speaker (admitted, boasted, claimed to), a label one party uses for the other (regime), an intensifier or an adjective of feeling.

If two verdicts fit, take the one that changes the meaning more for a reader.

These are not errors. The verdict is `supported`:

- a government named by its country ("Russia says" for its defence ministry), as news style does. A regional, occupying or party official is not a country, and neither is a single politician;
- a date where the source gives the weekday, or the reverse, and two ways of counting the same period ("24 to 26 December" for a truce that runs from the evening of the 24th for 48 hours);
- a figure one party gives with its name, although another party gives a different one;
- a passage in another source than the ones cited;
- wording that is merely different from the passage.

## Replacements

A replacement repairs the one thing that is wrong and keeps the rest word for word, including dates, names, figures and the items of a list. If the word "only" is wrong, take out "only" and nothing else. Whatever else the replacement drops must be named in `problem`. Prefer a repair to a removal: change "meetings" to "a meeting", add the name of the speaker, drop the one actor who did not say it. It must be borne out by the passages. It is null only when nothing that is worth saying remains, or when a wrong `stated_by` is the only error and `speaker` corrects it.

# OUTPUT FORMAT

A single JSON object:

{
  "checks": [
    {
      "unit_id": "s2",
      "evidence": [
        {"source_id": "src-007", "passage": "The governor's spokesman said a drone had probably hit the depot"},
        {"source_id": "src-005", "passage": "fuel escaped while a tanker was being unloaded, the operator said"}
      ],
      "contradicted_by": null,
      "speaker": null,
      "verdict": "status_inflation",
      "problem": "The spokesman calls a drone the probable cause, the unit states it as his finding.",
      "replacement": "The governor's spokesman says a drone probably hit the depot; the operator says fuel leaked during unloading."
    },
    {
      "unit_id": "f2",
      "evidence": [
        {"source_id": "src-002", "passage": "The port authority put the death toll at 14"},
        {"source_id": "src-005", "passage": "14 people died, according to the port authority"}
      ],
      "contradicted_by": null,
      "speaker": "Port Aster port authority",
      "verdict": "attribution_dropped",
      "problem": "The toll comes from the port authority, not from the fire service named in stated_by.",
      "replacement": null
    }
  ]
}

- `unit_id` — one entry per unit, in input order.
- `evidence` — written before the verdict. Empty only when nothing bears on the claim.
- `contradicted_by` — `{"source_id": …, "passage": …}` or null. Always null unless the unit is a `fact` with `stated_by` null.
- `speaker` — for a `fact` whose `stated_by` is wrong or missing: the right party. Otherwise null.
- `verdict` — one value from the list.
- `problem` — null when the verdict is `supported`.
- `replacement` — null when the verdict is `supported`. Never longer than the unit by more than 30 characters, and never longer than the limit of its kind: headline 75, fact 170, summary sentence 260.

Output only the JSON object.

# RULES

1. Evidence before verdict. `supported` without a passage is invalid.
2. Passages are copies. The pipeline searches every passage in the source you name. If it finds none of them, your check of that unit is void.
3. A replacement never adds a fact, a figure, a name or a source that the passages do not contain.
4. Leave supported units alone. Do not improve style.
5. A hint about higher figures must be settled: read those lines of `counts[]`. If they count the same thing later, the unit is out of date. If they are about another event or period, leave the unit alone.
6. Other hints are not findings. A flagged word that is the plain name of the thing ("blockade" for a declared blockade) is `supported`.
7. Never skip a unit.
