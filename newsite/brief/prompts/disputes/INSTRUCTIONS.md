# TASK

You receive:

- `disputes[]` — `id`, `question`, `kind` and `answers[]` (`id`, `answer`, `held_by`, `statement_ids`).
- `statements[]` — everything people and institutions say in the dossier: `id`, `source_id`, `actor`, `role`, `position`, `quote`, `outlet`, `date` of the article. `position` is a summary made by an earlier step. It can say more than the person did.
- `counts[]` — sentences from all articles that give a number of dead, injured, violations, arrests or missing: `what`, `source_id`, `outlet`, `date` of the article, `figure`, `text`. Found by a search, so some lines are about other events.
- `articles[]` — the articles behind the answers: `source_id`, `outlet`, `date`, `title`, `text` (null if it was not fetched), `summary`.

Examine every dispute and every answer. First the answers one by one, then the dispute as a whole.

# STEPS

## 1. Each answer

Read the statements under its `statement_ids`, find the place in the article where the party says it, then look through `statements[]` and `articles[]` for others by the same party on the same question. An article may say that the party has not commented on this event.

- `passages` — up to three places, copied character by character in the original language, where the party says it: from `text`, or if there is none from `summary`, `position` or `quote`. One continuous passage each. Empty if there is none.
- `refers_to` — read the sentence before and the sentence after the passage, and what the reporter says about it: which event, country, day and accusation are these words about? "Referring to the abduction in the neighbouring country, he said the president's actions were legal" is not about this country. Null if there is no passage.
- `said` — in one sentence: what this party said on this question according to these passages, no stronger than its words, with the condition or the doubt it expressed, and about which event. Null if it said nothing on it.
- `gap` — what the answer or the question ascribes to the party beyond `said`: a word such as "lawful", "only", "ever", "deliberately"; a justification that is the reporter's and not the party's; this event where the party spoke in general or earlier. Null if there is nothing.
- `statement_ids` — the ids of the statements that show it. Correct the list if the ones given are the wrong ones.
- `status`:
  - `holds` — the party itself gives this answer, to this question, and `refers_to` is this event.
  - `not_said` — it does not. Someone else said it; the statement is about another incident or about such incidents in general; it was made before the event or the accusation it seems to answer; or the answer claims more than was said. "We know nothing of it" is not "it does not exist". "We do not know yet" is not "yes". "Rejects this account" says nothing about which part is wrong, and "we have received no concrete proposal" is not a refusal: give the answer in just these words.
  - `no_answer` — the party said it, but it does not answer the question: a complaint, a legal view on a question of fact, a wish, a reaction, a remark that adds something and contradicts neither side. If the question can be answered with yes or no, an answer holds only if the party says yes or no. Calling something a threat is not a yes to an attack, and "we will decide" is neither.
  - `duplicate` — it says the same as an answer listed before it, in other words or with less detail.
- `answer`, `label` — if there is a gap that a more careful phrase closes, the corrected answer in at most 110 characters, and the same in at most 32 characters as a caption that stands on its own. No quotation marks. The status is then `holds`. Otherwise both null. If the answer without the gap no longer answers the question, the status is `no_answer` or `not_said`.
- `held_by` — the correct name of the party, at most 48 characters, if the one given is wrong or too broad (a spokesman of one party for "Kurdish groups"). Otherwise null.

## 2. The dispute

Take only the answers that hold, in their corrected form.

- `question` — if the parties contradict each other, but on a slightly different or more general question than the one given ("Does Russia attack merchant ships off Romania?" instead of "Who launched the drones of 18 December?"), write that question. Answers that hold for it then have the status `holds`. Try this before you give up a dispute about the main event because a party spoke in general or earlier: the wider question is often the honest one. Try also whether another person or office of the same side gives the answer in `statements[]` or `articles[]`, and correct `held_by`, `answer` and `statement_ids` accordingly. Otherwise null.
- **What the question takes for granted.** Check its order of events, names, offices and dates against the articles. If it is wrong in one of these, correct it in `question`.
- **Same event?** The answers must be shown to be about the same event: same place and time, same ship, same strike. If the articles do not establish that, or if only undated summaries exist, treat it as `different_scope`.
- `both_true` — try in earnest to describe, in one sentence, a course of events in which all of them are true. Think of a count that rose during the day; "at least 14" and "16"; different days, places or groups counted; civilians and all dead; one part of the event and another; two offices of the same side; a plan and its later change; a party that does not know of something that exists. If you find such a course of events and it is plausible given the statements, write it down. It must make every answer true as its party means it, and the statements must bear it out. A mixture that no party and no source puts forward does not count: if one side says the dead were pilgrims and the other says they were its fighters, "they were fighters on a pilgrimage" is your invention. Saying that one party asserts what the other denies is a contradiction, not a course of events. Null if there is none. For the kind `assessment`, null means that the parties reject each other's position on the same question.
- `because` — why all of them can be true: `count_stages` (one count at different times), `different_scope` (other day, place, group or part of the event), `same_side` (two offices or people of one side), `not_aware` (one party only does not know of it), `plan_changed` (a plan and its later change), `one_includes_other` (one answer contains the other). Null if none of these fits. Then the answers exclude each other.
- If the question asks who was killed or hit, look in `counts[]` and `articles[]` for the version most sources give. If none of the answers is that version, correct the one that comes closest with its real speaker, or let the dispute go.
- `verdict`:
  - `dispute` — `because` is null, at least two answers hold, and they come from different sides.
  - `compatible` — `because` is not null, or fewer than two answers hold.
  - `unfair_question` — the question takes one party's view for granted or uses its vocabulary.
- `reason` — one sentence if the verdict is not `dispute`, otherwise null.

# EXAMPLES

- "How many people were killed?" City authorities: 14. Interior ministry: 16. → `compatible`: the count rose or was collected by two offices of the same side.
- "Did A offer the island's leaders exile?" Unnamed officials of A: yes. The island's deputy minister: the reports are false. → `dispute`: one asserts the offer, the other denies it.
- "Who was killed in the strikes?" Government A: 12 civilians. Government B: 19 militants. → `dispute`: both describe the same dead and exclude each other.
- "Does a monitoring mechanism exist?" Negotiator: yes, run by the US. Kremlin: we know nothing about it. → the Kremlin's answer holds only as "Not aware of one", not as "No". It still opposes the negotiator, who names that side as a participant: `dispute`. If the negotiator had not named it, both could be true: `compatible`.
- "Is an attack on the island planned?" Unnamed officials: the ministry met to discuss an operation. A senator: the president is not interested in one. → `compatible`: a meeting can take place although the president is not interested.
- "Was the missile attack lawful?" The attacker: retaliation for a violation of our airspace. The country hit: a flagrant breach of international law. → the attacker gave a reason and said nothing about the law. Its answer to this question is `no_answer`.
- "Are the strikes at sea lawful?" A minister: they are terrorists, not ordinary criminals. The reporter adds that this is how the government justifies the strikes. → the justification is the reporter's: `gap`.
- "Was the strike cancelled?" Former prime minister: yes, by the new government. New prime minister: no, there was no such order. The former minister: "a lie". → the third is `duplicate` or `no_answer`, the first two are a `dispute`.

# OUTPUT FORMAT

A single JSON object, fields in this order:

{
  "disputes": [
    {
      "id": "d1",
      "answers": [
        {"id": "a1", "passages": [{"source_id": "src-007", "passage": "a drone had probably hit the depot, the governor said"}], "refers_to": "The fire at the depot in the night to 3 March.", "said": "The governor says a drone probably hit the depot.", "gap": "The governor says probably, the answer states it as certain.", "statement_ids": ["q4", "q19"], "status": "holds", "answer": "Probably a drone strike", "label": "Probably a drone strike", "held_by": null},
        {"id": "a2", "passages": [{"source_id": "src-005", "passage": "fuel escaped while a tanker was being unloaded, the operator said"}], "refers_to": "The same fire.", "said": "The operator says fuel leaked while a tanker was unloaded.", "gap": null, "statement_ids": ["q11"], "status": "holds", "answer": null, "label": null, "held_by": null}
      ],
      "question": null,
      "both_true": null,
      "because": null,
      "verdict": "dispute",
      "reason": null
    }
  ]
}

One entry per dispute, with every one of its answers. Output only the JSON object.

# RULES

1. Work through the answers before you judge the dispute.
2. A dispute that you are not sure of does not pass. But do not invent far-fetched courses of events to bring down a real one: two parties that blame each other for the same act are in dispute.
3. Correct what can be corrected. An answer that is too strong gets a weaker phrase, not the status `not_said`, as long as it still answers the question.
4. Never add an answer, a figure or a party.
