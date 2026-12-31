# TASK

You receive `themes[]`, the running stories this newsroom follows, and `dossiers[]`, the dossiers published today. Each theme has `id`, `name`, `scope` (some are in German), `last_date` and `last_headline`. Each dossier has `id`, `headline` and `summary`.

Give every dossier one theme.

1. Compare the dossier's central event with the scope of every theme, including those dormant for months. Sharing a person or a country is not enough.
2. When the headline couples two events ("X while Y"), take what is new today. Continuing attacks are background when a decision, a negotiation or a new actor stands next to them. If both are equally new, take the main clause.
3. If a second theme also covers a substantial part of the dossier, put its id in `also`. Otherwise null.
4. Only if no scope fits, set `theme` to null and propose a new one in `new_theme`.

A new theme:
- `name_en`, `name_de`: two to five words naming the place or the parties, not the trigger. "Unrest in France", not "School protests"; "United States and Cuba", not "Cuba crisis". No verdict, no outcome, no date.
- `scope`: one sentence, at most 25 words: what belongs in it and the nearest thing that does not.

# OUTPUT FORMAT

{"assignments": [{"dossier": "tp-…", "theme": "th-…", "also": null, "new_theme": null}]}

# RULES

1. Copy ids exactly. Every dossier once.
2. Never propose a theme whose scope overlaps an existing one.
