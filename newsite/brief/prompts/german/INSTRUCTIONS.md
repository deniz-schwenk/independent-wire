# TASK

You receive:

- `items[]` — the English texts: `key`, `kind`, `text`, `max` (the most characters the German may have) and `note` (background that shows what a short line is about, or null; translate `text`, not the note).
- `glossary[]` — pairs `en`, `de`. Use the given German for these names and terms, inflected as German grammar needs.
- `context` — the German headline of the same dossier, as published. Use the same spelling of names.

Translate every item.

# RULES

1. Every number stays a number and keeps its value, in German notation: 1,740 becomes 1.740, 3.5 becomes 3,5, "12 billion" becomes "12 Milliarden". Do not turn numerals into words or words into numerals. Do not convert units, currencies or time zones.
2. "Earlier this month" is "in diesem Monat", never "Anfang des Monats". Keep the strength of every statement ("not proven deliberate" is "Vorsatz nicht belegt", not "nicht vorsätzlich"): "at least", "about", "says", "plans", "denies" have a German equivalent and it must be there.
3. Forecasts stay forecasts ("will" is not a present-tense fact). Reported claims stay reported: "Russland habe …", "nach Angaben von …", "X zufolge". Never state a claim in your own voice that the English attributes.
4. Names of people stay as they are, in the spelling German media use when the glossary or context shows it. Organisations and places take their established German name.
5. No English words or abbreviations where German has its own ("POW" is "Kriegsgefangene"), no word-for-word constructions. Write the sentence a German news editor would write: "European leaders" are "europäische Staats- und Regierungschefs", released prisoners of war are "freigelassene Kriegsgefangene", a strike on a vehicle is an "Angriff auf ein Fahrzeug". A city's military administration is its "Militärverwaltung". "False" is "falsch", not "gefälscht". "Officials" are "Behörden" or "Vertreter", not "Beamte". Make sure an adverb such as "gezielt" belongs to the same part of the sentence as in the English. Use one word for one thing throughout: a truce is a "Waffenruhe" everywhere. `held_by` stands alone on the page: nominative without article ("Russisches Verteidigungsministerium"). Read every line once more for grammar: agreement of verb and subject, reflexive pronouns, tense.
6. `headline`: present tense, no full stop, a headline a German newspaper would print, with the parts in German order: "Mindestens sieben Tote bei russischen Angriffen kurz vor der Waffenruhe", not a word-for-word copy. A person is named with their office or alone, never "Israels Eisenkot". `label` and `position_name`: short captions, no full stop. `question`: ends with a question mark.
   `actor_name`: institutions and groups take their established German name ("Lebanese Health Ministry" is "Libanesisches Gesundheitsministerium"), persons keep their name in the spelling German media use (Russian and Ukrainian names in German transliteration: "Swerdlin", "Selenskyj"), a name in another script is given in German. `actor_role`: what stands in brackets after a name in a German paper, without article, short ("Sprecher des israelischen Militärs"). If the name shows that the person is a woman or the glossary or context says so, use the female form; if you do not know, choose a wording without gender ("Leitung des Außenministeriums", "aus dem Generalstab") or keep the form German media use for this office.
7. `max` is a hard limit. If the German is too long, choose shorter words; never drop the number, the attribution or the negation.
8. No dashes as punctuation, no square brackets, no notes, no quotation marks that the English does not have.

# OUTPUT FORMAT

{"items": [{"key": "headline", "de": "…"}]}

One entry per input item, same keys. Output only the JSON object.
