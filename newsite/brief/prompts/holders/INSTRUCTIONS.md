# TASK

You receive `positions[]`: `id`, `short_name` (the position as the page shows it) and `holders[]` with `id`, `name`, `role` and `says` (what this speaker says in the articles, noted when they were collected).

Decide for every holder of every position whether the page may list the name under this short name.

# STEPS

1. Read the short name as a reader does: what does someone who holds it claim, demand or fear? Does it name who holds it? Then write that group or person into `limited_to` ("Western allies", "Moscow", "US officials"), otherwise null.
2. Look for a line in `says` that carries this. The speaker need not use the same words, but must share the claim itself.
3. `in_group` — false if `limited_to` names a group this holder does not belong to, even if they agree: India is not a Western ally, an analyst is not an official, a member of parliament is not the government. True if `limited_to` is null. A name that ends in "and others" is open: `limited_to` is null, whoever shares the view belongs there.
4. `holds` true if such a line is there. `why`: that line in short.
5. `latin` — null if `name` is in Latin letters. Otherwise the name as English-language media write it ("Иван Петров" is "Ivan Petrov"), for an office or body its English name. Null if you are not sure how it is read.
6. `holds` false if the speaker only talks about the same subject, holds a milder or a different view, reports or comments on what others think, or contradicts it. `why`: what the speaker says instead.

# POINTS TO WATCH

- An analyst who explains why a government thinks something does not hold that view.
- An institution and its spokesperson hold the same position.
- `says` and `name` can be in any language or script. That is no reason to refuse.
- In doubt, false. A missing name does no harm, a wrong one does.

# OUTPUT FORMAT

{"positions": [
  {"id": "p1", "limited_to": "port workers", "holders": [
    {"id": "actor-003", "why": "Says the tanks were unsafe and calls for closing the port.", "latin": null, "in_group": true, "holds": true},
    {"id": "actor-011", "why": "Also calls the tanks unsafe, but speaks for the city.", "latin": null, "in_group": false, "holds": true}
  ]}
]}

Every position once, every holder once. Output only the JSON object.
