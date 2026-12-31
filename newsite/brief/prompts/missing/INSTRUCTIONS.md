# TASK

You receive:

- `missing[]` — `id`, `name` (all the reader sees) and `description` (what the dossier meant).
- `speakers[]` — people and bodies quoted in the dossier: `name`, `role`, `group`, `says`.
- `sources[]` — every article: `source_id`, `outlet`, `country`, `language`, `title`, and either its `text` or its `summary`.

# STEPS, FOR EACH NAME

1. Read the `name` alone, without the description, as a reader does. Who belongs to it? "Caribbean states" are all of them, their governments, ministers and ambassadors. "Independent verifiers of casualty counts" include researchers who made a survey of their own. "Media of a country" are its papers, stations and agencies.
2. Go through `speakers`, then through `sources`, for anyone who belongs to it and is quoted, reports a view of their own, or is the author or outlet of a source. It does not matter on which point they speak: the page says that they do not appear at all, unless the `name` itself limits the matter.
3. List them in `heard`: `who`, copied exactly from `speakers[].name` or `sources[].outlet`, or as the article names them; for someone found only in an article also `source_id` and a `passage` copied character by character. One clear case is enough.
4. `verdict`:
   - `heard` — at least one belongs to it.
   - `missing` — none does. Someone who is only talked about, or whose view is only guessed at by others, is not heard.
5. `narrower` — for `heard`, a name of at most 40 characters that is true: the part of the group in `description` that really does not appear ("Trinidadian officials" instead of "Caribbean states"). Take its limits from the description, add none of your own. Null if nothing worth an entry remains, or if the limit cannot be said in a few plain words.

# POINTS TO WATCH

- An ambassador, a ministry or a spokesperson is a voice of the government.
- A relative of a victim is an affected person, a resident quoted by an agency is a resident.
- Several countries under one name: one that speaks is enough for `heard`.

# OUTPUT FORMAT

{"missing": [
  {"id": "m1", "heard": [], "verdict": "missing", "narrower": null},
  {"id": "m2", "heard": [{"who": "Lena Voss", "source_id": null, "passage": null}], "verdict": "heard", "narrower": null},
  {"id": "m3", "heard": [{"who": "Mayor of Burgas", "source_id": "src-007", "passage": "the mayor of Burgas told the station the port should stay closed"}], "verdict": "heard", "narrower": "Officials of the Varna region"}
]}

One entry per id, in input order. Output only the JSON object.
