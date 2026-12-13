"""Party Starter - Flask entry point."""

import os

from dotenv import load_dotenv
from flask import Flask, jsonify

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


if __name__ == "__main__":
    app.run(debug=True, port=5050)
