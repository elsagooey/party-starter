# Party Starter

A Flask web app that uses AI to generate and run party icebreaker games on one shared screen. A group enters player names, picks a vibe and an optional theme, then plays one of three games:

- **Who's the Imposter**: everyone gets a secret word except one player, who gets only a vague hint.
- **AI Two Truths & a Lie**: three statements, two true and one fake. Players vote for the lie.
- **Custom Trivia**: five multiple-choice questions on a theme, from easy to hard.

Every round is drafted by a generator model and, optionally, reviewed by a critic model that can send it back for a rewrite.

## Class concepts used

### Skills

Each game has a skill file in `skills/` (`imposter.md`, `two_truths.md`, `trivia.md`). A skill file holds the game's rules, what makes a good round, classroom-friendly content rules, and the JSON output format. `load_skill(mode)` in `agents.py` reads the file and puts it into the system prompt. The generator and the critic read the same file, so the critic judges a draft against the rules the generator followed.

### Tool calling

The generator does not reply in plain text. Each mode has a tool schema in `TOOLS` (`create_imposter_round`, `create_two_truths_round`, `create_trivia_round`), and the model answers by calling it. The critic does the same with a `score_round` tool. If a model replies with text instead, the JSON is parsed from the message. Every result is checked in code (`validate_round`) before it is used. For example, the imposter hint must not contain the secret word. A bad answer is retried once with the error included in the prompt.

### Multi-agent generator + critic

`run_round` in `agents.py` coordinates two agents:

1. **Generator** (`generate_round`) drafts a round from the group settings: player count, vibe, theme, and the words already used this session.
2. **Critic** (`critique_round`) scores the draft for surprise, fun and difficulty (1-10 each), flags problems, and writes specific feedback.
3. If the draft is not good enough, the generator rewrites it using the critic's feedback.

The loop runs at most three drafts (the first draft plus two rewrites). The best valid draft is kept: drafts without problems beat drafts with problems, then the highest average wins. The final round is shuffled in code (imposter position, statement order, answer order), so the model's ordering is never trusted.

### Decision model with a cheaper critic model

The critic's scores feed a fixed decision rule in code, not a model call. A draft is accepted when the average of surprise, fun and difficulty is at least 7 and no problems were found (`PASS_AVERAGE` in `agents.py`). Otherwise the draft goes back for a rewrite until the rewrite limit (`MAX_REWRITES`) is reached.

The generator and the critic use separate models, set by `GENERATOR_MODEL` and `CRITIC_MODEL` in `.env`. The critic only has to score a finished draft, so it can use a cheaper model than the generator. The critic can be switched off per session, in which case the first valid draft is used as-is.

### System prompts

- **Generator:** a game-master prompt that requires the tool call, followed by the mode's skill file. The user message carries the player count, vibe, theme, and the used-items list, which the generator must not repeat. On a rewrite it also carries the previous draft and the critic's feedback.
- **Critic:** a prompt that tells it to be a tough, honest critic with most drafts landing in the 3-7 range. It defines how to score each dimension and requires the `score_round` tool, followed by the mode's skill file.

## Project structure

```
p10/
├── app.py              # Flask routes: /, /api/round, /api/feedback, /api/status, /api/test
├── agents.py           # Generator, critic, orchestrator, validation, shuffling
├── measure.py          # Compares critic ON and OFF from the logs
├── skills/             # One skill file per game
│   ├── imposter.md
│   ├── two_truths.md
│   └── trivia.md
├── static/             # Shared-screen front end
│   ├── index.html
│   ├── style.css
│   └── game.js
├── logs/               # rounds.jsonl and feedback.jsonl (created on first use)
├── .env.example
└── requirements.txt
```

## Setup

Requires Python 3 and access to a LiteLLM gateway (or any OpenAI-compatible endpoint).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`:

```
LITELLM_BASE_URL=http://localhost:4000
LITELLM_API_KEY=your-api-key-here
GENERATOR_MODEL=your-generator-model
CRITIC_MODEL=your-critic-model
```

| Variable | Meaning |
|---|---|
| `LITELLM_BASE_URL` | URL of the LiteLLM server |
| `LITELLM_API_KEY` | API key for that server |
| `GENERATOR_MODEL` | Model that drafts and rewrites rounds |
| `CRITIC_MODEL` | Model that scores drafts. A cheaper model than the generator is fine |

## Run

```bash
python app.py
```

Open http://127.0.0.1:5050 in a browser on the shared screen.

To check the configuration, open http://127.0.0.1:5050/api/status. It shows whether the key is set and which models are configured (the key itself is never returned). Open http://127.0.0.1:5050/api/test to send a short test message to both models.

## How to play

1. **Setup.** Enter at least two player names, one per line. Choose a vibe (Chill, Competitive, Chaotic, Wholesome, Nerdy), an optional theme, the Imposter discussion timer (1, 2, 3 or 5 minutes, or none), and whether the critic is on. Click **Continue**.
2. **Pick a game.** Click a game tile. A loading screen shows while the round is generated. With the critic on this can take a minute or more.
3. **Play.** The scoreboard on the right keeps every player's total for the session. Words and questions already used are not repeated.
4. **Rate the round.** After each game, rate it from 1 to 5, or skip. Ratings are logged for `measure.py`.

### Who's the Imposter

Pass the laptop around. Each player taps to reveal their own card, then hides it and passes it on. Everyone except the imposter sees the category and the secret word. The imposter sees the category and a vague hint. The group then discusses a question, with an optional countdown, and votes. A wrong vote removes that player and the game continues. The imposter gets away once the group is down to three players or fewer without catching them.

Points: each non-imposter gets 1 if the imposter is caught. The imposter gets 2 if they get away.

### Two Truths & a Lie

Three statements appear with a 60-second timer. Each player picks the statement they think is the lie. **Reveal** marks the lie, labels the truths, and shows an explanation for each. Each player who found the lie gets 1 point.

### Custom Trivia

Five questions, one at a time, each with four answers (A-D). Each player picks an answer, then **Reveal** shows the correct one and a fun fact. Each correct answer is worth 1 point. A results screen follows the last question.

## Logs

Every generated round is appended to `logs/rounds.jsonl`: the round id, mode, whether the critic was on, number of drafts, generation time, the kept draft's scores, and a per-draft trace with the critic's feedback. It holds no player names, themes or round content, but the critic's feedback can quote the secret word. Failed requests are not logged.

Ratings are appended to `logs/feedback.jsonl` through `POST /api/feedback`: the round id, rating (1-5), how many answers the round fooled, and how many answers were given. The two files join on `round_id`.

## Measure critic ON vs OFF

`measure.py` joins the two logs and prints one table with critic ON next to critic OFF, overall and for each game, plus the difference (ON minus OFF). It uses only the standard library.

```bash
python measure.py
python measure.py --rounds path/to/rounds.jsonl --feedback path/to/feedback.jsonl
```

| Column | Meaning |
|---|---|
| Rounds / Rated | Rounds generated, and how many of them were rated |
| Rating | Average 1-5 rating over the rated rounds |
| Fooled | Average share of answers the round fooled, over rated rounds. Each round counts once |
| Secs | Average generation time over all rounds |
| Drafts | Average number of drafts the generator produced over all rounds |

A value marked `*` rests on fewer than 5 rounds and is probably noise. If a round was rated more than once, the latest rating is used. Lines that can't be read are skipped and reported.

To get meaningful numbers, play several rounds with the critic on and several with it off, and rate each one.
