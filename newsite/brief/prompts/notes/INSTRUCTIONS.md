# TASK

You receive the notes on one topic:

- `title`, `selection_reason` — the topic.
- `speakers[]` — everyone who is quoted or whose words are reported: `name`, `role`, `group`, and `statements[]` with `id`, `date` of the article, `says` (a summary in English) and, where there is one, the literal `quote`.
- `outlets[]` — where the articles come from: `outlet`, `country`, `language`.

Sort the statements into positions and name the voices that are missing.

# STEPS

## 1. Positions

A position is one claim, demand, judgement or fear about this topic that at least one party really holds.

- Go through all speakers. Put statements with the same claim together, whoever makes them and in whatever words. The same subject is not enough: "the truce should be longer" and "the truce is a trick" are two positions.
- `statement_ids` — only statements that carry this very claim by themselves. Read `says`, and where `quote` says less, the quote counts. Leave out who only describes, explains or passes on what others think, and who agrees in part. A statement that fits nowhere stays out.
- A statement that carries two claims may stand in two positions. Nobody stands in two positions that exclude each other unless they changed their mind.
- Keep apart who differs in the point that matters: "no troops at all" and "no troops without a vote" are two positions.
- Usually five to ten positions, at most twelve. Every main party to the conflict appears with what it mainly says. Look for the people it happens to and for independent experts as well as for those in power: if they hold a view, it is among the positions. A view that only one minor speaker holds is left out, unless it is the only one of its kind on the main question.

For each position:

- `claim` — one sentence, at most 200 characters: exactly what all these statements have in common, no more.
- `short_name` — at most 52 characters, for a reader who knows only the headline. The page shows nothing else about the position. Say who, what and against whom, in words its holders would accept: "US officials and chip firms blame each other", not "US officials blame clash".
  - One claim only. No comma, no semicolon, no second half joined with "and". "Kremlin: truce is over, talks go on" makes two positions out of statements that each carry one. If only one half is on the page, nobody is listed under a half they never said.
  - If only one party holds it, lead with that one party: "Kremlin: only three truces". Then every statement must come from that party. If two or more hold it, name no party before a colon.
  - Name the event if there are several like it: a strike on one country is not a strike on another.
  - What follows the colon is something the party says of itself. "Congress: profit over security" makes the accuser the accused.
  - Keep the claim as weak as it is: "sees no sign of intent for now" is not "it was no accident", "may have come from there" is not "came from there", "wants a vote" is not "will act".
  - A purpose or a judgement ("to force talks", "was terror") belongs in the name only if every single statement says it. Otherwise leave it out of the name.
  - No verdict of your own, no fighting words, no full stop.

## 2. Missing voices

Whose voice would a reader expect on this topic, and who does not appear among `speakers[]` or `outlets[]`? Think of the people it happens to, those who carry it out, those who could check it independently, and the countries or groups that are talked about but never speak.

- Go through `speakers[]` before you write an entry. One minister, one resident, one researcher who speaks means that this group is heard. An ambassador speaks for the government.
- `short_name` — at most 40 characters: a plain noun phrase that names the group and is true by itself. The page says "these voices do not appear" and shows only this name. "Residents of the harbour district" is right if only residents of other districts speak; "residents" is wrong then. No countries lumped together if one of them speaks.
- `group` — the kind of voice.
- `why` — one sentence, at most 200 characters: what this voice could tell that nobody else does. Do not claim anything about the event here.
- Three to six entries, the most important first. Fewer if fewer are really missing.

# OUTPUT FORMAT

{"positions": [
  {"claim": "The fire at the depot was started by a drone strike.", "short_name": "Governor: it was a drone strike", "statement_ids": ["q4", "q19"]},
  {"claim": "The tanks had been unsafe for years and the port should close.", "short_name": "The unsafe port should be closed", "statement_ids": ["q7", "q11", "q23"]}
],
"missing": [
  {"short_name": "Dock workers of the night shift", "group": "affected_community", "why": "They were at the tanks when the fire began and could say what they saw."}
]}

Output only the JSON object.
