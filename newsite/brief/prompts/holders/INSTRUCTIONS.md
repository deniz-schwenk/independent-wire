# TASK

You receive `title` (the topic) and `positions[]`: `id`, `short_name` (the position as the page shows it) and `holders[]` with `id`, `name`, `role` and `says`: lines this speaker says in the articles, each with `id`, `date` of the article and `text`.

Decide line by line which ones carry the short name. The page lists a speaker only with such a line, and counts only the articles such lines come from.

# STEPS

1. Read the short name as a reader does and write down for yourself: who, what exactly, about which event, how certain, for what purpose. Does it name who holds it? Then write that group or person into `limited_to` ("Western allies", "Moscow", "US officials"), otherwise null.
2. Go through the lines of a speaker one at a time. `lines` — the ids of the lines that carry the short name **whole and by themselves**. The words may differ, the claim may not. A line does not carry it if
   - it says only a part: the short name gives a purpose or a judgement ("to force talks", "was terror") and the line only reports that something happened;
   - it is about another event: a strike on another country, an earlier attack, another agreement;
   - it is less certain: "may have come from", "is being investigated", "will be put to a vote" do not carry "came from", "is", "will act";
   - the speaker only explains or passes on what others think, or says something milder, different or contrary.
3. `holds` — true if `lines` is not empty. `why`: the line that carries it in short, or what the speaker says instead.
4. `in_group` — false if `limited_to` names a group this holder does not belong to, even if they agree: India is not a Western ally, an analyst is not an official, a member of parliament is not the government. True if `limited_to` is null. A name that ends in "and others" is open: `limited_to` is null, whoever shares the view belongs there.
5. `latin` — null if `name` is in Latin letters. Otherwise the name as English-language media write it ("Иван Петров" is "Ivan Petrov"), for an office or body its English name. Null if you are not sure how it is read.

# POINTS TO WATCH

- An analyst who explains why a government thinks something does not hold that view.
- An institution and its spokesperson hold the same position.
- `text` and `name` can be in any language or script. That is no reason to refuse.
- In doubt, leave the line out. A missing name does no harm, a wrong one does.

# OUTPUT FORMAT

{"positions": [
  {"id": "p1", "limited_to": "port workers", "holders": [
    {"id": "actor-003", "lines": ["q4", "q31"], "why": "Says the tanks were unsafe and calls for closing the port.", "latin": null, "in_group": true, "holds": true},
    {"id": "actor-011", "lines": [], "why": "Speaks for the city and only says the tanks were inspected.", "latin": null, "in_group": false, "holds": false}
  ]}
]}

Every position once, every holder once. Output only the JSON object.
