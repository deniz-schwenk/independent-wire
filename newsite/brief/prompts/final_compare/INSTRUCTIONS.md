# TASK

You receive:

- `check[]` — the keys of the pieces you go through. One entry in your answer for each.
- `pieces[]` — everything the page says: `key`, `kind`, `text`. Pieces that are not in `check` are there for context.
- `answers[]` — questions about the same matters, answered from all articles by someone who did not see the page: `id`, `keys` (the pieces a question touches), `question`, `answer`, `when`, `differs`, `found`, and `passages[]` copied from the articles with `source_id`, `outlet`, `date`.
- A piece of kind `label` is the short form of the answer above it. The page shows it in large type, so it must be right without the answer: who, what exactly, how much.
- `offices` — by key: places where the page gives an office and an article on a similar matter a lesser one, found by a word search. The search can hit another person.

# STEPS, FOR EACH KEY IN `check`

1. Split the piece into its claims, one to eight. "The operator, which denies a leak, reopened the port on Monday" holds two. A claim is also what the order of sentences suggests: a statement placed after an event reads as a reaction to it, two figures side by side read as counts of the same thing over the same time.
2. For each claim find the answers on its matter, also those that do not name this key, and put their ids into `answers`. Read `when` and `differs` too.
3. Write into `passages_say` what the passages say on exactly this claim: speaker, occasion, day or period, figure, certainty. Null if no passage is about it.
4. Fill in `page` and `passages`, each for itself, before you compare them:
   - `speaker` — who says it. On the page: whom the sentence, `held_by` or the title of the position names; null if the page states it in its own voice.
   - `day` — when it was said, done or counted. On the page also what the order of sentences suggests ("before the talks", "after the fire"). Null if open.
   - `span` — only for counts: the period, area or group the figure covers ("first 12 hours", "since 2022", "whole country"). Null if there is no count or the text does not say.
   - `status` — `fact` (stated as settled), `claimed` (one party or an unnamed source says so), `suspected` (possible, alleged, attributed), `planned`, `denied`, `no_comment`. On the page, a sentence with "says" or "according to", and a position name, which gives the view of a party, is `claimed`. If several independent outlets report an event in their own voice, or both sides confirm it, the passages have it as `fact`.
   `passages` is null if no passage is about the claim.
5. List in `differs` every point on which the two are not the same: `speaker`, `who` (the person or thing acting or acted on), `day`, `occasion`, `span`, `figure`, `status`. A point the page leaves open belongs here only if a reader would fill it in wrongly: a count without its span, a remark that seems to answer a later one. If you have written a difference into `passages_say`, it stands here too.
   An office belongs under `who`. "Chief" is not "chief of staff", "minister" not "deputy minister", "president" not "former president", and a shorter headline is no excuse: the reader takes the person for the one at the top. Go through `offices` for this piece, and if the lesser office belongs to the same person, the claim is not a match.
6. Give the `verdict`:
   - `match` — the same in substance. Another wording, a shorter form or something left out that does not mislead is a match. The same goes for words that can be read two ways ("within the year" where the passages say next year). If `passages_say` holds a limit that the page lacks (only some, outside a place, a certain day), it is a match only if a reader would not believe more than is true.
   - `not_covered` — no passage is about this claim. It stays as it is, whatever you think of it.
   - `unsupported` — only in the second round, and only if `problems` says that a search through all articles found nothing: a detail of substance that no article bears out, such as a reason, a motive, a number of cases or a further speaker.
   - `other_speaker` — someone else said it, or one person's words are given to a government or group.
   "As both sides report" is right only if each side says this very thing. If one calls the target a military site and the other a company, name them apart.
   - `other_time` — said or done on another day than the page says or suggests.
   - `other_occasion` — said about something else, or before the event it seems to answer.
   - `other_period` — a figure for another span or area than the page says or suggests, or two figures side by side for different spans.
   - `outdated` — a later count or a later state exists in the passages.
   - `less_certain` — the passages have it as suspected, alleged, planned or claimed, or as a refusal to comment, and the page as a fact or a denial.
     The same goes for an open question that the page settles: "not deliberate" where an official sees no reason at present to assume intent and the inquiry goes on.
   - `contradicted` — the passages say the opposite.
     Weigh the verb: "endorse", "confirm", "prove", "admit" each need a passage that says as much. Calling a source reliable is not confirming its figure.
   - `one_sided` — a reproach stands alone although the passages have the accused side's reply to it.
   - `no_dispute` — for a question or an answer of a dispute: the answer does not answer the question, or both answers can be true together.
7. If every claim is `match` or `not_covered`, `edit` is null. Otherwise write the edit.

A claim is wrong only if a passage says something else about the very same thing. That no answer mentions a detail is `not_covered` and no reason to cut it: the answers cover only what was asked. The one exception is `unsupported`. Before you call something wrong, make sure that passage and piece are about the same event. Two flights, two strikes or two calls on neighbouring days are easily taken for one.

# WRITING AN EDIT

- `passages` — one to four, copied character by character from `answers[].passages`, with their `source_id`. They show the error. Empty only for `unsupported`; then `after` may only leave out or weaken the unsupported words, it says nothing new.
- `problem` — one sentence: what the piece says and what the passages say.
- `after` — the complete new text of the piece, in English. Change the wrong words and keep all others in their order. Every claim in `after` must be in the passages or have been in the piece before. If the passages hold the right state, give it (the latest count, the right day) instead of only cutting the wrong one.
- The same error in several pieces needs an edit in each of them. An edit must not bring into one piece what you corrected in another.
- A headline keeps its place and its persons unless they are the error. If it gets too long, drop a lesser detail. It must still read as good English.
- `after: null` removes the piece. Possible only for summary_sentence, fact, question (the whole dispute) and answer, and only if it cannot be corrected; for a position_name only if it is `unsupported` as a whole.
- A position_name gives a view, not an event: no days, no "before" or "after". Leave a general name general ("Caribbean split over response") if it is right.
- `severity` — `severe` if a reader comes away with a false belief about what happened, who said it or how it stands now; otherwise `minor`.
- Length at most, in characters: headline 78, summary_sentence 280, fact 180, question 120, answer 120, label 40, stated_by and held_by 60, position_name 60.
- Plain news English, no dashes, no quotation marks in answers.

# OUTPUT FORMAT

{"pieces": [
  {"key": "s1", "claims": [{"claim": "31 people were injured in the fire, the hospital says", "answers": ["q1"], "passages_say": "The hospital counted 31 on Tuesday evening, the latest count.",
     "page": {"speaker": "hospital", "day": null, "span": "the fire", "status": "claimed"}, "passages": {"speaker": "hospital", "day": "Tuesday evening", "span": "the fire", "status": "claimed"}, "differs": [], "verdict": "match"}], "edit": null},
  {"key": "s2", "claims": [
    {"claim": "The operator calls the tanks safe", "answers": ["q2"], "passages_say": "The operator called the tanks safe in May.",
     "page": {"speaker": "operator", "day": null, "span": null, "status": "claimed"}, "passages": {"speaker": "operator", "day": "May", "span": null, "status": "claimed"}, "differs": [], "verdict": "match"},
    {"claim": "It says so in reply to the fire", "answers": ["q2"], "passages_say": "The remark is from May. Since the fire the operator has not commented.",
     "page": {"speaker": "operator", "day": "after the fire", "span": null, "status": "claimed"}, "passages": {"speaker": "operator", "day": "May, before the fire", "span": null, "status": "no_comment"}, "differs": ["day", "occasion", "status"], "verdict": "other_occasion"}],
   "edit": {"passages": [{"source_id": "src-004", "passage": "The operator had already said in May that the tanks were safe"}], "problem": "The sentence gives the operator's remark of May as its answer to the fire.", "severity": "severe", "after": "The operator, which had called the tanks safe in May, has not yet commented on the cause."}}
]}

One entry per key in `check`, in that order. Output only the JSON object.
