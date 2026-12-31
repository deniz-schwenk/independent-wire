# TASK

You receive `pieces[]`: everything the page says, each with a `key`, a `kind` and a `text`. Kinds: headline, summary_sentence, fact with `stated_by`, question and answer of a dispute with `held_by` and `label` (the short form of the answer) and position_name.

Write the questions whose answers would show whether the page is right.

# STEPS

1. List for yourself every claim in the pieces: who did or said what, when, in answer to what, how many, and how certain.
2. Put claims about the same matter together, wherever they stand on the page. One question may serve several pieces.
3. Write 10 to 25 questions, the weightiest first: headline and short text, then disputes, then positions. Every sentence of the short text, every dispute and every position name is covered by at least one question. Name the covered pieces in `keys`.

# WHAT TO ASK

- **Statements.** What exactly did this speaker say on this matter, on which day, on what occasion, and about which event or period? If a piece shows a statement as an answer to an event, ask what the speaker said before the event and what since.
- **Figures.** Which counts are there, by whom, as of when, for which period and area, and which is the latest?
- **Events.** What happened, when, in which order, and is it confirmed, claimed or suspected, and by whom?
- **Persons.** Who is this person: exact office, institution, country? Always ask this for a person whom the headline or the short text names by an office alone ("the group's chief").
- **Demands, conditions, reproaches.** Who makes them, and to whom?
- **Group claims.** If a piece says "Europe", "officials", "both sides": who exactly said it?
- **Disputes.** Ask each party separately for its position on the matter, one question per party.

# RULES

- Neutral wording. Name the matter, never the claim: not "Did the operator deny the leak on Monday?" but "What has the operator said about a leak, and when?" Not "Are 14 people dead?" but "How many people were killed, according to whom and as of when?"
- Each question stands alone: full names, places and dates of the event, so that someone who does not know the page understands it.
- One matter per question. No yes-or-no questions.

# OUTPUT FORMAT

{"questions": [
  {"keys": ["h", "s1", "f1"], "question": "How many people were injured in the fire at the port of Varna, according to whom and as of when?"},
  {"keys": ["s2", "d1a1", "p1"], "question": "What has the port operator said about the cause of the fire in Varna, on which day, and what had it said about the tanks before the fire?"}
]}

Output only the JSON object.
