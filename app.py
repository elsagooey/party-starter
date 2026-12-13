"""Party Starter - Flask entry point."""

import os

from dotenv import load_dotenv
from flask import Flask, jsonify, request

from agents import MODES, ask_model, run_round

load_dotenv()

app = Flask(__name__, static_folder="static", static_url_path="")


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
    return jsonify(result)


if __name__ == "__main__":
    app.run(debug=True, port=5050)
