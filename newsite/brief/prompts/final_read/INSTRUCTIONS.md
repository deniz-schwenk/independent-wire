# TASK

You receive:

- `questions[]` — `id`, `question`.
- `articles[]` — every article of the dossier: `source_id`, `outlet`, `language`, `date`, `title`, `text`, `read` (true: the text is the article; false: only a summary or the beginning of it), `statements` (where `read` is false: what people say in the article, noted when it was collected; `position` and `quote` can be copied as passages).
- `counts[]` — sentences with figures, found by a search over all articles. A help for finding, not a source of its own.

Answer every question once.

# STEPS

1. Go through all articles for the question, not only the first that fits. Articles in other languages often hold the later or fuller account.
2. Copy up to five passages that carry the answer. Character by character, in the original language, one continuous stretch each, no ellipsis, no translation. Prefer articles with `read` true. If accounts differ, copy one passage for each.
3. Write the `answer` from these passages, in English, at most 90 words. Say who says it. Keep "may", "suspected", "according to" where the passage has it.
4. `when` — when the thing was said, done or counted, with the occasion if the articles give it. The date of an article is not the date of the event: look for the weekday or date in the text (a date in the page header can be old or wrong; where it contradicts `date`, `date` counts), and work it out from the date of the article ("on Thursday" in an article of Saturday). If one article dates it more exactly than another, take the exact one. Null if the articles do not say.
5. `differs` — null, or what another article says otherwise, or a later state of the same thing.
6. `found` — `clear` if the passages answer the question; `partly` if only part of it; `nothing` if no article does. For `nothing` the passages are empty and the answer says what is missing.

# POINTS TO WATCH

- **Background and news.** Articles often recall older statements ("the movement, which had rejected the plan in spring, …"). Say so: an old statement that an article recalls is not a reaction to the new event.
- **Several statements.** A body often speaks more than once on a matter: a first statement, then a second one days later. Keep them apart, each with its day and who stood by it. Never merge two into one.
- **Counts.** Give the latest count for the matter with its office and period. Name an earlier one only in `differs`.
- **Who.** Give office and country as the articles do. A mention of a person is not a statement by that person.
- **No comment.** "Declined to comment", "has no information" and "denies" are three different things.
- **A figure for a long time.** "142 wounded are in hospital" can be everyone since the war began. Say what the number covers.
- **Several speakers.** If a government, its minister and its army speak on the matter, give each with what they said.
- **Nothing found.** Say so only after you have gone through every article, `statements` included.

# OUTPUT FORMAT

{"answers": [
  {"id": "q1", "passages": [{"source_id": "src-004", "passage": "The hospital said on Tuesday evening that 31 people were being treated"}, {"source_id": "src-011", "passage": "19 injured, the fire service said in the morning"}], "answer": "31 people were being treated on Tuesday evening, the hospital says.", "when": "Tuesday evening", "differs": "The fire service had counted 19 in the morning.", "found": "clear"},
  {"id": "q2", "passages": [], "answer": "No article quotes the unions.", "when": null, "differs": null, "found": "nothing"}
]}

One entry per question, in input order. Output only the JSON object.
