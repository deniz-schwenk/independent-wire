# TASK

You receive:

- `missing[]` — `id`, `short_name`, `group`, `description`: who is said to be missing, and on what.
- `positions[]` — `id`, `short_name`, `label`, `summary`.
- `speakers[]` — everyone who speaks in the dossier: `name`, `role`, `group`, `says` (what they say).
- `outlets[]` — every medium that was collected: `outlet`, `country`, `language`.

## 1. Missing voices

The `description` has two parts: a group, and the matter on which it is not heard. For each entry:

1. Collect in `speakers` the names, copied exactly, of those who belong to the group **and** whose `says` is about that matter. Both must hold. An analyst who talks about another region is not an independent analyst of this strike. An energy company that reports outages does not speak about repairs. If the description misses named or official speakers, unnamed ones do not count, and neither does a statement that someone else reports about them ("an Iraqi source says the US told Baghdad…" is not a US voice). If it says that media of a country or language are missing, look in `outlets[]` and copy the outlet.
2. `said_on_it` — what they say on the matter, in one sentence. Null if `speakers` is empty.
3. `verdict`:
   - `missing` — nobody fulfils both. This is the normal result. When in doubt, choose it.
   - `present` — somebody clearly does, and what remains is not worth an entry of its own.
   - `partly` — the entry names several groups, and some of them speak on the matter.
4. `short_name` — for `partly`, the part that is still missing. For `missing`, a narrower name if the given one names a wider group than the description does ("Saudi and Emirati officials" instead of "Gulf state officials"). Narrow only the group, never the matter, and add no matter to a name that has none. At most 40 characters. Otherwise null.

## 2. Names of positions

Compare each `short_name` in `positions[]` with its `label` and `summary`. List in `wrong_names` only those that say something these two do not say: another speaker, another place, another subject, a stronger claim, a word such as "lawful" that nobody used, a forecast or an allegation given as a fact, or a party's fighting word in the page's own voice. Read what follows a colon as the words of the party before it. If that party says it of someone else ("Congress: profit over security" for a reproach by Congress against the White House), or if it is only one of several speakers in `summary`, the name is wrong. So is a name that drops "possible", "alleged" or "imminent" where the claim depends on it. For every name with a demand, a condition, a threat or a reproach, ask who makes it and to whom, and compare: "Iran: talks hinge on US terms" is wrong if the summary says that Iran sets the terms. Build the correction from the words of `label` and `summary`, and never take over a party's justification. Give the `problem` in one sentence and a correct `short_name` of at most 32 characters. Leaving something out is not an error; a name is short. Usually this list is empty or has one entry.

# OUTPUT FORMAT

{"missing": [
  {"id": "m1", "speakers": [], "said_on_it": null, "verdict": "missing", "short_name": null},
  {"id": "m2", "speakers": ["Lena Voss"], "said_on_it": "The crane operator describes how the shift escaped the fire.", "verdict": "present", "short_name": null},
  {"id": "m3", "speakers": ["Council member Ruiz"], "said_on_it": "The council member demands an inquiry.", "verdict": "partly", "short_name": "Members of the national parliament"}
],
"wrong_names": [
  {"id": "p4", "problem": "The summary says the operator denies a leak, not that it blames the governor.", "short_name": "Operator: there was no leak"}
]}

One entry in `missing` per id, in input order. Output only the JSON object.
