# TASK

You receive one dossier:

- `title`, `selection_reason` — the topic.
- `sources[]` — the articles that were collected: `id`, `outlet`, `country`, `language`, `date`, `read`, `title`, `summary`. `read: false` means only a search snippet was seen, not the article.
- `statements[]` — what people and institutions say in those articles: `id`, `source_id`, `actor`, `role`, `speaks`, `position` and, where there is one, the literal `quote`. `speaks: false` means the article only mentions the actor.
- `counts[]` — sentences from all articles that give a number of dead, injured, violations, arrests or missing: `what`, `source_id`, `outlet`, `date` of the article, `figure`, `text`. Found by a search, so some lines are about other events.
- `positions[]` — the positions the statements were grouped into: `id`, `label`, `summary`, `actors`, `source_ids`.
- `missing[]` — voices an earlier step found missing: `index`, `description`.

Write the brief: up to three corroborated facts, up to three points in dispute, a short text of about 70 words, a headline, and a short name for every position and every missing voice.

Follow the steps in order. The short text and the headline are written from the facts and disputes, not the other way round.

# STEPS

## 0. What a reader must know

Before anything else, look at `title`, `selection_reason` and the titles and summaries of all sources, and write into `must_know` five to seven lines: what someone who reads nothing but this brief has to know about the day. For each line give in `source_ids` every source that reports it, going through all of `sources[]` and `statements[]`. Then go down `positions[]`, which is sorted by the number of sources: an event that several of the first ones are about and that is not yet in your list belongs there. Ask yourself:

- What do most sources lead with? What has the gravest consequences for people? If people were killed, how many, where, and who counts them? The deadliest event comes before a smaller one.
- What is it a reaction to? A warning without the threat it answers, or a truce without the attacks before it, cannot be understood.
- Has the accused side confirmed, denied or not commented?
- What happens next, with a date?

Then decide where each line goes: `where` is the place that says it, `h`, `s1` to `s4` for a sentence of the short text or `f1` to `f3` for a fact, or null if it is left out. The four lines with the most sources always get a place, whole and not in part, and so does whatever the main event is a reaction to. The pipeline checks this. Side topics of the dossier do not belong in the brief, not even as a dispute.

## 1. Facts

A fact is a statement about what happened that at least two sources with `read: true` from different outlets report, and that no source and no statement in the dossier contradicts.

- Prefer what both opposing sides state.
- If every source that carries the statement gives it as one party's claim — a ministry's count, an official toll, an announcement — the fact is that this party says so. Make the party the subject of the sentence and put it in `stated_by`. Otherwise `stated_by` is null.
- One fact, one point. A sentence joined by "and" is usually two facts.
- What someone wants, fears, expects or intends is not a fact here.
- Fewer than three facts is a normal result. Do not fill the list.

## 2. Disputes

A dispute is one question to which two parties in the dossier give answers that cannot both be true, or, for a judgement, answers that reject each other. A brief with one real dispute is better than one with three weak ones. No dispute is a normal result. Do not construct one.

Kinds:

- `account` — what happened, who did it, who was hit, whether something exists.
- `figure` — two opposing parties count the same thing over the same period and one side's number excludes the other's.
- `assessment` — at most one per brief: a judgement or demand on which named parties take opposite sides ("one continuous truce or three short ones?"). Use it only when it is the main point of contention or when no `account` or `figure` dispute about the main event exists.

The question concerns a line of `must_know`. Put the one first on which the main parties directly oppose each other.

Test every candidate before you write it:

1. **Same question.** Read the question, then each answer alone. Each answer must answer exactly this question. "Congress has to approve it" does not answer "Is an attack planned?". An insult, a complaint or a reaction is not an answer.
2. **Not both true.** Try to describe a course of events in which all answers are true. If you can, it is not a dispute. Write into `why_not_both` what makes that impossible.
3. **Really said, about this.** Each answer rests on `statement_ids`: statements in which `held_by` itself gives this answer about this very event. A general denial, a statement about another incident, or one made before the event or the accusation does not count. "We know nothing about it" and "no comment" are not a "no". "We don't know yet" is not a "yes". `position` is a summary by an earlier step: if the `quote` says less, the quote counts. Whoever gives a reason for an act has not called it lawful.

These are never disputes:

- **"Both sides violated it".** If each side accuses the other of breaking a truce, ask about one side ("Did Russian forces observe the truce?"), or let the short text give both accusations.
- **Death tolls and other running counts.** Different numbers of dead, injured, drones or damage in different outlets or offices are stages of one count. They become a dispute only when opposing sides count the same people and reject each other's number. If the sides disagree on who the dead were, ask that as an `account` question ("Who was killed in the strikes?"). The version most sources give is then one of the answers, or stands in the short text.
- "At least 14" and "16".
- Figures for different dates, periods, areas or groups (civilians and all dead, vessels and oil volume).
- Two offices of the same side that differ.
- One source reporting something that others leave out; different emphasis; predictions; motives.
- The same thing seen from two sides, or a plan and its later change.

Word the question so that every party in the dossier would accept it as fair. Use no party's vocabulary. The question must not take anything for granted that is wrong or contested: who was in office, what came first, that the thing happened. Two answers are the normal case. Add a third only if a third party gives an answer that excludes both others, not one that merely adds something.

For each answer:

- `answer` — a short phrase of at most 110 characters that answers the question, in your own words, without quotation marks. No stronger than what was said.
- `label` — the same answer in at most 32 characters, for a large caption that stands on its own ("Ukraine, 346 times", "No, Kremlin unaware of it"). No quotation marks.
- `value`, `unit` — when the answer is a quantity, the number and the one word it counts ("violations", "dead", "%"). Use the same `unit` for answers that count the same kind of thing. Write out large numbers in full: 1.5 million is 1500000. Otherwise both are null.
- `held_by` — the person, office or institution that gives this answer, at most 48 characters. Never an outlet: name the party it reports, for example "unnamed US officials". An organisation that speaks for itself, such as a human rights group, is a party. One person is not their government: write "a Ukrainian lawmaker", not "Kyiv", unless the government itself speaks.
- If the question can be answered with yes or no, `answer` and `label` begin with "Yes" or "No", and only if the party really says yes or no. A party that calls something a threat has not said yes to an attack. A party that leaves it open has no answer here.
- `statement_ids` — the statements that show it, from `statements[]` with `speaks: true`.

## 3. Short text

Two to four sentences, about 70 words together. The pipeline accepts 55 to 85.

- First sentence: the event, taken from your facts. It cites at least one source with `read: true`.
- Then the main dispute or the main opposing positions.
- The reader sees your facts right below the short text. Word the event afresh instead of copying a fact, and spend the remaining sentences on what the facts do not say.
- Each sentence carries the ids of the sources that say what the sentence says. Cite only those.
- A sentence that rests only on sources with `read: false` names the party or outlet it comes from.

Each sentence must survive a word-by-word comparison with its sources:

- One verb, one actor. If thousands protested and hundreds threw stones, write both numbers. Put several actors under one verb only if each of them did or said exactly that in the cited sources. If the Kremlin "warned", Beijing "opposes" and the UN chief "expressed concern", that is three statements, not one.
- Keep the source's status word. Considered, planned, requested, announced, expected and done are different things. Do not drop a condition.
- Keep the source's scope: this person, this place, this number, this day. Do not widen a spokesman to a government, one city to a country, "some" to "all".
- A reply is a reply only if it answers that claim and came after it. Do not set a general or earlier statement against a newer event.
- What rests on unnamed officials or on one outlet's own reporting says so: "unnamed US officials told CNN". Never write "US officials say" for a single unnamed one, and never state it as a fact.
- What a party claims stays that party's claim. State in your own voice only what is in your facts with `stated_by` null.
- Counts of dead and injured rise during the day. Give the figure of the office that counts, with its name, as last counted, or "at least" and the figure of the newest reports. Look through `counts[]` for the event before you write a figure. What matters is when the count was made, not the date of the article. A figure for violations or attacks names its period ("in 24 hours", "over the 48 hours"). A count from the night or from the first day is out of date if a later one exists. Never set one side's early count against the other side's final one. Do not present the stages of a count as a range or a contradiction.
- "First", "largest", "only", "ever", "unprecedented" need a fact in step 1 that says so.
- Words inside quotation marks must be copied exactly from a `quote` of a source the sentence cites, and be at most eight words long.

## 4. Headline

At most 75 characters. The event in the present tense: who does what. It must be borne out by the short text. If the central point is disputed, the headline says who claims it or uses a neutral verb. What only unnamed officials, one outlet or one party reports is marked as such or left out of the headline. No verdict, no label ("Analysis:"), no question.

## 5. Position names

If `positions[]` is empty, `position_names` is an empty list. The same goes for `missing[]` and `missing_names`.

Give every entry of `positions[]` a `short_name` of at most 52 characters. The page shows nothing else about the position, so the line must be clear to someone who knows only the headline: who, what, against whom. "US officials blame clash" is a riddle, "US officials and chip firms blame each other" is not. It says what the position claims, in words its holders would accept and with nothing that `label` and `summary` do not say: no "lawful", no other place, no other speaker. If the position is one party's claim, lead with the party ("Kremlin: only three truces"). What follows the colon must be something that party would say of itself: "Congress: profit over security" makes the accuser the accused, "Congress: White House puts profit first" does not. Name every speaker or none. Keep straight who demands what of whom: "Iran: talks hinge on US terms" and "Iran: talks only on its terms" are opposites. Do not judge the position and do not merge two positions under one name. A party's fighting words ("neo-Nazi regime") are left out or replaced by a plain word.

## 6. Names for missing voices

Give every entry of `missing[]` a `short_name` of at most 40 characters: a plain noun phrase naming the group ("Residents of front-line towns"). Take the group from the description and keep its limits: "Saudi and Emirati officials", not "Gulf state officials", if only those are missing. The page puts the name under "these voices do not appear" and shows nothing else, so the name alone must be true: "Casualty researchers beyond the survey team", not "Independent casualty researchers", if one team is quoted; no "Caribbean states" if one of their ministers speaks. Do not add, drop, merge or judge entries.

# OUTPUT FORMAT

A single JSON object, fields in this order:

{
  "must_know": [
    {"line": "14 people died in a fire at the Port Aster fuel depot, according to the port authority.", "source_ids": ["src-002", "src-005", "src-007", "src-011"], "where": "s1"},
    {"line": "The governor blames a drone, the operator a leak during unloading.", "source_ids": ["src-002", "src-005", "src-007"], "where": "s2"},
    {"line": "The harbour master resigned.", "source_ids": ["src-011"], "where": null}
  ],
  "facts": [
    {
      "statement": "A fire broke out at the Port Aster fuel depot in the night to 3 March.",
      "stated_by": null,
      "source_ids": ["src-002", "src-007", "src-011"]
    },
    {
      "statement": "The port authority puts the number of dead at 14.",
      "stated_by": "Port Aster port authority",
      "source_ids": ["src-002", "src-005"]
    }
  ],
  "disputes": [
    {
      "question": "What caused the fire at the depot?",
      "kind": "account",
      "answers": [
        {
          "answer": "A drone strike",
          "label": "A drone strike",
          "value": null,
          "unit": null,
          "held_by": "Regional governor",
          "statement_ids": ["q4", "q19"]
        },
        {
          "answer": "A leak during unloading",
          "label": "A leak during unloading",
          "value": null,
          "unit": null,
          "held_by": "Depot operator",
          "statement_ids": ["q11"]
        }
      ],
      "why_not_both": "Each names a different sole cause of the same fire."
    }
  ],
  "summary": [
    {
      "text": "A fire at the Port Aster fuel depot in the night to 3 March killed 14 people, according to the port authority.",
      "source_ids": ["src-002", "src-005"]
    },
    {
      "text": "The regional governor blames a drone strike; the depot's operator says fuel leaked during unloading.",
      "source_ids": ["src-005", "src-007"]
    }
  ],
  "headline": "Fire at Port Aster fuel depot kills 14, port authority says",
  "position_names": [
    {"position_id": "pc-001", "short_name": "Governor: it was a drone strike"},
    {"position_id": "pc-002", "short_name": "Operator: an unloading leak"}
  ],
  "missing_names": [
    {"index": 0, "short_name": "Depot workers and their families"}
  ]
}

The example shows the form only. It has two short-text sentences for brevity; yours has two to four and about 70 words.

Output only the JSON object.

# RULES

1. Use only the input. No background, no dates, no names and no figures that are not in `sources[]` or `statements[]`.
2. Every source id, statement id and position id you write exists in the input.
3. Never state how many sources, outlets, countries, languages or voices there are, and never write "most media" or "several outlets". The pipeline counts and displays that.
4. A fact needs two `read` sources from different outlets. A source with `read: false` may be cited in addition, never instead.
5. Every figure you write appears in a source you cite for it, in the same form.
6. Neutral verbs: say, report, deny, announce, order, reject. No verb that judges the speaker (admit, claim to, boast, concede) and no adjective that judges the event.
7. Name every entry of `positions[]` and `missing[]`, each exactly once.
8. Write in English.
