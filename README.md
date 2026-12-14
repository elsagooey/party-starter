# Party Starter

A Flask web app where AI generates and runs party icebreaker games on one shared screen.

## Project structure

```
p10/
├── app.py              # Flask entry point and routes
├── agents.py           # AI agents that generate and run games
├── skills/             # Skills/tools available to the agents
│   └── __init__.py
├── static/             # Shared-screen front end
│   ├── index.html
│   ├── style.css
│   └── game.js
├── requirements.txt    # Python dependencies
└── README.md
```

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

Then open http://127.0.0.1:5050 in a browser on the shared screen. Port 5050 is used because port 5000 conflicts with AirPlay on macOS.

Check configuration status at http://127.0.0.1:5050/api/status (reports whether the API key is set and which models are configured; the key itself is never returned).

## Round log

Every round the server generates is appended to `logs/rounds.jsonl` (one JSON object per
line; the `logs/` folder is created on first use). `/api/round` returns the same `round_id`
in its response, with `"logged": true` if the line was written.

| Field | Meaning |
|---|---|
| `round_id` | Unique id, e.g. `20261213-104005-3fa91c` |
| `timestamp` | When the round finished, UTC (ISO 8601) |
| `mode` | `imposter`, `two_truths` or `trivia` |
| `critic_on` | Whether the critic reviewed the drafts |
| `drafts` | Drafts the generator produced |
| `seconds` | Total generation time |
| `scores` | The kept draft's critic scores (`surprise`, `fun`, `difficulty`, `average`, `problems_found`), or `null` |
| `trace` | One entry per draft: scores, verdict, the critic's feedback, and whether it was kept |

The log holds no player names, themes or round content, but the critic's feedback in
`trace` can quote the secret word. Failed requests are not logged.

## Ratings

After each round the shared screen shows a "Rate this round" screen (1-5: how fun and
surprising was it?, with a Skip button). The rating is sent to `POST /api/feedback` and
appended to `logs/feedback.jsonl`, one JSON object per line:

| Field | Meaning |
|---|---|
| `round_id` | The id `/api/round` returned; join with `logs/rounds.jsonl` for the mode, scores and trace |
| `timestamp` | When the rating was saved, UTC (ISO 8601) |
| `rating` | 1-5 |
| `fooled` | How many answers the round fooled |
| `total_answers` | How many answers were given (`fooled` is at most this) |

`fooled` and `total_answers` by mode. Players who gave no answer are not counted.

- **Who's the Imposter:** `total_answers` is 1 (the group's final verdict); `fooled` is 1 if the
  imposter got away and 0 if they were caught. Players voted out on the way don't change this.
- **Two Truths and a Lie:** `total_answers` is the number of players who voted; `fooled` is how
  many of them picked a truth as the lie.
- **Trivia:** `total_answers` is the number of answers given across all five questions;
  `fooled` is how many were wrong.

`/api/feedback` answers 400 for a bad body and 500 if the line can't be written. A skipped
round is not logged, and nothing stops the same round from being rated twice through the API.

## Comparing critic ON and OFF

`measure.py` reads `logs/rounds.jsonl` and `logs/feedback.jsonl`, joins them on `round_id`, and
prints one table with critic ON next to critic OFF, overall and for each game mode, plus the
difference (ON minus OFF):

```bash
python measure.py                       # uses logs/rounds.jsonl and logs/feedback.jsonl
python measure.py --rounds a.jsonl --feedback b.jsonl
```

| Column | Meaning |
|---|---|
| Rounds / Rated | Rounds generated, and how many of them were rated |
| Rating | Average 1-5 rating over the rated rounds |
| Fooled | % of players fooled: the mean, over rated rounds, of `fooled / total_answers` (rounds with no answers are left out; each round counts once) |
| Secs | Average generation time, over all rounds |
| Drafts | Average drafts the generator produced, over all rounds |

A value marked `*` rests on fewer than 5 rounds. Treat it as noise. If a round was rated
more than once, the latest rating is used. Lines that can't be read are skipped and reported.
The script uses only the standard library.

## Status

Scaffolding only. Game logic, agents, and skills are not implemented yet.
