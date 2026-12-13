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

## Status

Scaffolding only. Game logic, agents, and skills are not implemented yet.
