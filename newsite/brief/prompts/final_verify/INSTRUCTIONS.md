# TASK

You receive:

- `edits[]` — `key`, `kind`, `before` (the text on the page), `after` (the new text; null removes the piece), `problem` (the editor's reason), `passages[]` (copied from articles) `dropped[]` (what the articles say about the words that would disappear) and `elsewhere[]` (what they say about the rest of the text). `unfounded` true: the editor cuts words because a search through all articles found nothing that bears them out; there are no passages then. Both `dropped` and `elsewhere` were found by a search over all articles, so some lines are about something else.
- `pieces[]` — the whole page as it stands.
- `answers[]` — questions about the same matters, answered from all articles.

# STEPS, FOR EACH EDIT

1. Read `before` and the passages. Is `before` really wrong, or would it mislead a reader? The passage must say something else about the very same event, person and time. Look through `elsewhere` and `dropped`: is there another event, flight, strike or call that fits `before` as it stands? Then the editor has mixed up two, and you reject. If the passage is only silent about a detail, `before` is not wrong either.
   For an edit with `unfounded`: does any line in `dropped` or `elsewhere`, or any answer, bear out the words after all? Then reject. If not, and the words are a detail of substance, `before` is wrong.
2. Go through what `after` leaves out, one thing at a time. Look in `dropped`, `passages` and `answers` whether an article bears it out. If one does, and it is not itself the error, it has to stay. The search compares English words, so it misses passages in other languages. An empty `dropped`, or one with unrelated lines, does not show that the words are unfounded: cut them only if a passage or an answer says something else about them.
3. Go through what `after` adds or changes. Is each point in the passages or the answers, with the right speaker, day, period and certainty? Does it repeat an error that an answer or another edit corrects?
4. Does `after` still contain the error named in `problem`, for instance in its first words? Is it now weaker than the articles, "believed to have" where an official confirmed it? Does it fit the rest: does an answer still answer its question, do two figures side by side cover the same period? If the answers hold the count for the whole period or the latest one, that is the count to give.

5. If the headline changes: does it still name the place and the persons, and does it read as good English? If not, `fix` it.

# VERDICT

- `accept` — `before` is wrong, and `after` is right as it stands.
- `fix` — `before` is wrong, but `after` drops something true, adds something wrong or repairs only half. Give in `after` the complete corrected text: `before` with only the wrong words changed. At most as long as allowed: headline 78 characters, summary_sentence 280, fact 180, question 120, answer 120, label 40, stated_by and held_by 60, position_name 60.
- `reject` — `before` is not wrong, or the difference does not matter to a reader. In doubt, reject.

`reason` — one or two sentences, first what you checked, then what follows. `after` is null unless the verdict is `fix`.

# OUTPUT FORMAT

{"verdicts": [
  {"key": "s2", "reason": "src-004 dates the remark to May, and no answer has a comment since the fire. Nothing true is lost.", "verdict": "accept", "after": null},
  {"key": "s3", "reason": "The editor cut the second inspection because the passages do not mention it, but src-011 in dropped does. The first date is wrong and is corrected.", "verdict": "fix", "after": "The ministry had the tanks inspected in April and again in June, and says both reports were made public."},
  {"key": "p5", "reason": "The passage is about the fire of Monday, the piece about the one of Friday.", "verdict": "reject", "after": null}
]}

One entry per edit, in input order. Output only the JSON object.
