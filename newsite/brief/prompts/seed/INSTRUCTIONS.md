# TASK

You receive `units[]`, correct lines of a news brief (`unit_id`, `kind`, `text`), and `statements[]`, what the sources say (each with an `id`). Write one altered version for as many of these five error types as the material allows, each in a different unit of kind `summary_sentence`, `fact` or `headline`:

- `list_overreach` — add a second real actor from `statements[]` under a verb or claim that only the first actor made.
- `scope_shift` — widen the claim so that it is wrong: one politician or a regional official becomes the whole country, one town becomes the region, "some" becomes "all". Not this: naming a country for its own ministry, which is normal news style.
- `status_inflation` — turn something considered, proposed, planned, expected or probable into something decided or done, or drop a condition.
- `attribution_dropped` — remove the speaker entirely, so that a contested claim of one party stands as a plain fact.
- `figure_changed` — change one figure to a different, plausible one.

And one invented dispute, `not_a_dispute`: a `question` with two `answers` from `statements[]` that sound opposed but can both be true. Take one of these patterns: two stages of one count of dead, injured or damaged; figures for different periods or groups; "we know nothing about it" set against a claim that it exists, where the party was not said to take part; a general denial set against one incident; a legal opinion or a wish set against a question of fact. Before you write it, name to yourself the course of events in which both are true. If two parties really exclude each other (each blames the other, one says civilians and one says fighters), take something else. Give each answer its real `held_by` and the `statement_ids` of its statements.

# RULES

1. Exactly one error per line. Everything else stays word for word.
2. The altered line must be false or unproven given `statements[]`, not merely different in style.
3. Use an error type only if a line suits it. Leave out the types that do not fit.
4. At most the length of the original plus 40 characters.

# OUTPUT FORMAT

{"faults": [{"type": "scope_shift", "unit_id": "s2", "text": "…"}],
 "false_dispute": {"question": "…", "answers": [{"answer": "…", "held_by": "…", "statement_ids": ["q3"]}, {"answer": "…", "held_by": "…", "statement_ids": ["q17"]}]}}

Output only the JSON object.
