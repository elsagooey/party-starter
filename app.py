"""Party Starter - Flask entry point."""

import os

from dotenv import load_dotenv
from flask import Flask, jsonify

from agents import ask_model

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


if __name__ == "__main__":
    app.run(debug=True, port=5050)
