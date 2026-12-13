"""Party Starter - Flask entry point."""

from dotenv import load_dotenv
from flask import Flask

load_dotenv()

app = Flask(__name__, static_folder="static", static_url_path="")


@app.route("/")
def index():
    return app.send_static_file("index.html")


if __name__ == "__main__":
    app.run(debug=True)
