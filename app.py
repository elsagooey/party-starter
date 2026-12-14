"""Party Starter - Flask entry point."""

import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, request

from agents import MODES, ask_model, run_round

load_dotenv()

app = Flask(__name__, static_folder="static", static_url_path="")

# One JSON object per line, one line per round that was generated. Anchored to this file
# (not the working directory) so the log lands in the same place however the app is started.
LOG_PATH = Path(__file__).parent / "logs" / "rounds.jsonl"
# The 1-5 ratings players give after a round, one line each (see /api/feedback).
FEEDBACK_PATH = Path(__file__).parent / "logs" / "feedback.jsonl"
ROUND_ID_RE = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{6}")  # the shape new_round_id() makes
MAX_ANSWERS = 1000  # sanity cap on total_answers
_log_lock = threading.Lock()  # the dev server handles requests on several threads


def append_jsonl(path: Path, record: dict) -> bool:
    """Append `record` to `path` as one line of JSON. Returns False (and warns) on failure."""
    try:
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        with _log_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as log_file:
                log_file.write(line + "\n")
        return True
    except (OSError, TypeError, ValueError) as exc:
        app.logger.warning("Could not write %s: %s", path, exc)
        return False


def log_round(record: dict) -> bool:
    """Append a round to the round log.

    Logging must never break a round that was already generated, so a failure is reported
    through the return value instead of being raised.
    """
    return append_jsonl(LOG_PATH, record)


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def new_round_id(now: datetime) -> str:
    """A sortable, unique id such as 20261213-104005-3fa91c."""
    return f"{now:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"


@app.route("/")
def index():
    return app.send_static_file("index.html")


@app.route("/api/status")
def status():
    return jsonify(
        {
            "api_key_set": bool(os.getenv("LITELLM_API_KEY")),
            "generator_model": os.getenv("GENERATOR_MODEL") or None,
            "critic_model": os.getenv("CRITIC_MODEL") or None,
        }
    )


@app.route("/api/test")
def test_models():
    results = {}
    for role, env_name in (("generator", "GENERATOR_MODEL"), ("critic", "CRITIC_MODEL")):
        try:
            results[role] = ask_model(os.getenv(env_name), "Say hello in one short sentence.")
        except Exception as exc:  # report the error instead of crashing
            results[role] = f"Error: {exc}"
    return jsonify(results)


@app.route("/api/round", methods=["POST"])
def create_round():
    data = request.get_json(silent=True) or {}
    mode = data.get("mode")
    players = data.get("players") or []
    vibe = data.get("vibe") or "chill"
    theme = data.get("theme") or None
    critic_on = data.get("critic_on", True)
    used_items = data.get("used_items") or []

    if mode not in MODES:
        return jsonify({"error": f"mode must be one of: {', '.join(MODES)}"}), 400
    if not isinstance(players, list) or not players:
        return jsonify({"error": "players must be a non-empty list of names"}), 400
    if not isinstance(critic_on, bool):
        return jsonify({"error": "critic_on must be true or false"}), 400
    if not isinstance(used_items, list) or not all(isinstance(i, str) for i in used_items):
        return jsonify({"error": "used_items must be a list of strings"}), 400
    # Keep the prompt bounded: trim, drop blanks, cap length and count.
    used_items = [i.strip()[:300] for i in used_items if i.strip()][-100:]

    try:
        result = run_round(
            mode,
            player_count=len(players),
            vibe=vibe,
            theme=theme,
            used_items=used_items or None,
            critic_on=critic_on,
        )
    except Exception as exc:  # report the error instead of crashing
        return jsonify({"error": str(exc)}), 500

    # Log after generation, so the timestamp is when the round finished (`seconds` is how
    # long it took). Only the fields below are logged: no player names, themes or round
    # content.
    now = datetime.now(timezone.utc)
    round_id = new_round_id(now)
    logged = log_round(
        {
            "round_id": round_id,
            "timestamp": now.isoformat(timespec="milliseconds"),
            "mode": mode,
            "critic_on": result["critic_on"],
            "drafts": result["drafts"],
            "seconds": result["seconds"],
            "scores": result["scores"],  # the kept draft's scores; null if unscored
            "trace": result["trace"],
        }
    )
    return jsonify({**result, "round_id": round_id, "logged": logged})


@app.route("/api/feedback", methods=["POST"])
def save_feedback():
    """Append a player rating for a round to logs/feedback.jsonl.

    Body: {round_id, rating (1-5), fooled, total_answers}. `fooled` is how many answers were
    fooled by the round (so it is at most `total_answers`). Join with logs/rounds.jsonl on
    `round_id` to see the round's mode, scores and trace.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Send a JSON object."}), 400

    round_id = data.get("round_id")
    rating = data.get("rating")
    fooled = data.get("fooled")
    total = data.get("total_answers")

    if not isinstance(round_id, str) or not ROUND_ID_RE.fullmatch(round_id):
        return jsonify({"error": "round_id is missing or malformed."}), 400
    if not _is_int(rating) or not 1 <= rating <= 5:
        return jsonify({"error": "rating must be a whole number from 1 to 5."}), 400
    if not _is_int(total) or not 0 <= total <= MAX_ANSWERS:
        return jsonify({"error": f"total_answers must be a whole number from 0 to {MAX_ANSWERS}."}), 400
    if not _is_int(fooled) or not 0 <= fooled <= total:
        return jsonify({"error": "fooled must be a whole number from 0 to total_answers."}), 400

    record = {
        "round_id": round_id,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "rating": rating,
        "fooled": fooled,
        "total_answers": total,
    }
    # Unlike the round log, the log line is the whole point of this request, so a failed write
    # is reported to the caller instead of being hidden.
    if not append_jsonl(FEEDBACK_PATH, record):
        return jsonify({"error": "The rating could not be saved on the server."}), 500
    return jsonify({"saved": True, "round_id": round_id})


if __name__ == "__main__":
    app.run(debug=True, port=5050)
