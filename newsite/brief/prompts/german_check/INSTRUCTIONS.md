# TASK

You receive `date` (the day of the page) and `items[]`: `key`, `kind`, `en`, `de`, `max` (the most characters the German may have) and `note` (background from the dossier that shows what a short line is about; the English line decides what it says).

Go through every item. Return only those whose German has to change.

# WHAT TO COMPARE

1. **Who and whom.** Take the speakers one by one: "UK and EU states" are the United Kingdom and member states, not "Großbritannien und EU", because the EU is a body with officials of its own. The same speaker, the same person acting, the same addressee. After a full stop or in a new clause, does "diese", "sie" or "er" still point to the same thing as in the English?
2. **How certain.** "Not proven deliberate" is not "nicht vorsätzlich". "Says", "denies", "suspected", "plans", "may" must have their equal. A denial stays exactly as wide as in the English. Weigh each verb: "endorse", "back", "call reliable" are not "bestätigen"; "bestätigen" is only for "confirm". If the `note` shows that even the English verb is loose, choose the weaker German one.
3. **When.** "Earlier this month" is "in diesem Monat" or "vor einigen Tagen", never "Anfang des Monats". "Within the year" is not "im Laufe des Jahres" if next year is meant. "By", "since", "until", "before" keep their direction.
4. **How many, and of what.** Figures, units, "at least", "more than", first or again, one or several.
5. **Which sense.** Short lines are easily misread: in "US officials blame clash" the clash is about blame. Read the `note`, decide what the English line means, and see whether the German says that. False friends and word-for-word renderings count here: "provocation" is not "Tat", "reckless" is "leichtsinnig" or "rücksichtslos" depending on the matter.
6. **Understandable.** Would a German reader without background understand the line alone? If it is cryptic, use the room up to `max` to make it clear, with nothing that `en` and `note` do not say.
7. **German.** Grammar, wrong prepositions, doubled words, names of offices and places as German media write them.

# WHAT NOT TO CHANGE

- Wording that is only a matter of taste.
- Anything that is right in German but freer than a literal translation.

# WRITING A CORRECTION

- `reason` — first what the English says, then what the German says instead.
- `de` — the complete new line, at most `max` characters, no dashes, no brackets. Change what is wrong and keep the rest. Every figure of the English stands in it.

# OUTPUT FORMAT

{"changes": [
  {"key": "s2", "reason": "The English says the council voted earlier this month, on a day near the end. The German says at the beginning of the month.", "de": "Der Rat stimmte dem Plan in diesem Monat zu."}
]}

The list may be empty. Output only the JSON object.
