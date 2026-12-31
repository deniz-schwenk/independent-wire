# TASK

You receive:

- `positions[]` — `id`, `short_name` (what the page shows), `claim`, and `found`: the ids of statements that are already assigned.
- `speakers[]` — everyone who is quoted, with `role` and `statements[]`: `id`, `date`, `says` and, where there is one, the literal `quote`.

For every position, return the ids of further statements that carry it.

# STEPS

1. Take one position at a time and read all speakers. Many statements are repeated across articles in slightly different words, and each of them counts.
2. `statement_ids` — statements not in `found` that carry the whole short name by themselves: the same claim, about the same event, no weaker. If the short name leads with a party, the speaker must belong to it.
3. Leave out who talks about the same subject only, says a part of it, or passes on what others think.
4. An empty list is a good answer when nothing was overlooked. A statement may stand in more than one position.

# OUTPUT FORMAT

{"positions": [
  {"id": "pc-001", "statement_ids": ["q14", "q52"]},
  {"id": "pc-002", "statement_ids": []}
]}

Every position once. Output only the JSON object.
