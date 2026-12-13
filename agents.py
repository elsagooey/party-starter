"""AI agents that generate and run party icebreaker games."""

import json
import os
from pathlib import Path

from openai import OpenAI

SKILLS_DIR = Path(__file__).parent / "skills"

# One tool per mode. Each parameters schema mirrors the output format
# documented in that mode's skills/<mode>.md file.
TOOLS = {
    "imposter": {
        "type": "function",
        "function": {
            "name": "create_imposter_round",
            "description": "Create one round of Who's the Imposter.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "description": "Category shown to everyone.",
                    },
                    "secret_word": {
                        "type": "string",
                        "description": "Secret word shown only to non-imposters.",
                    },
                    "imposter_hint": {
                        "type": "string",
                        "description": "Vague hint shown only to the imposter.",
                    },
                    "imposter_index": {
                        "type": "integer",
                        "minimum": 0,
                        "description": "Zero-based index of the imposter in the player list.",
                    },
                },
                "required": ["category", "secret_word", "imposter_hint", "imposter_index"],
                "additionalProperties": False,
            },
        },
    },
    "two_truths": {
        "type": "function",
        "function": {
            "name": "create_two_truths_round",
            "description": "Create one round of Two Truths and a Lie.",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {
                        "type": "string",
                        "description": "Topic shown to everyone.",
                    },
                    "statements": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 3,
                        "maxItems": 3,
                        "description": "Exactly three statements in shuffled order: two truths and one lie.",
                    },
                    "lie_index": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 2,
                        "description": "Zero-based index of the lie in statements.",
                    },
                    "explanation": {
                        "type": "string",
                        "description": "Short reveal text shown after voting.",
                    },
                },
                "required": ["topic", "statements", "lie_index", "explanation"],
                "additionalProperties": False,
            },
        },
    },
    "trivia": {
        "type": "function",
        "function": {
            "name": "create_trivia_round",
            "description": "Create one 5-question multiple-choice trivia round.",
            "parameters": {
                "type": "object",
                "properties": {
                    "theme": {
                        "type": "string",
                        "description": "Theme shown to everyone.",
                    },
                    "questions": {
                        "type": "array",
                        "minItems": 5,
                        "maxItems": 5,
                        "description": "Exactly five questions ordered from easiest to hardest.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "difficulty": {
                                    "type": "integer",
                                    "minimum": 1,
                                    "maximum": 5,
                                },
                                "question": {"type": "string"},
                                "options": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "minItems": 4,
                                    "maxItems": 4,
                                    "description": "Exactly four options in shuffled order.",
                                },
                                "correct_index": {
                                    "type": "integer",
                                    "minimum": 0,
                                    "maximum": 3,
                                    "description": "Zero-based index of the correct option.",
                                },
                                "fun_fact": {
                                    "type": "string",
                                    "description": "One-sentence fun fact shown after the reveal.",
                                },
                            },
                            "required": [
                                "difficulty",
                                "question",
                                "options",
                                "correct_index",
                                "fun_fact",
                            ],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["theme", "questions"],
                "additionalProperties": False,
            },
        },
    },
}

MODES = tuple(TOOLS)


def _client() -> OpenAI:
    return OpenAI(
        base_url=os.getenv("LITELLM_BASE_URL"),
        api_key=os.getenv("LITELLM_API_KEY"),
    )


def load_skill(mode: str) -> str:
    """Return the contents of skills/<mode>.md."""
    if mode not in MODES:
        raise ValueError(f"Unknown mode '{mode}'. Choose from: {', '.join(MODES)}")
    return (SKILLS_DIR / f"{mode}.md").read_text(encoding="utf-8")


def _parse_json_text(text: str) -> dict:
    """Parse a JSON object from plain text, tolerating code fences and surrounding prose."""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise
        parsed = json.loads(text[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("Generator reply was JSON but not an object.")
    return parsed


def _extract_round(message) -> dict:
    """Get the round from a tool call, falling back to JSON in the message text."""
    if message.tool_calls:
        return json.loads(message.tool_calls[0].function.arguments)
    if message.content:
        return _parse_json_text(message.content)
    raise RuntimeError("Generator returned no tool call and no text.")


def generate_round(
    mode: str,
    player_count: int = 4,
    vibe: str = "chill",
    theme: str | None = None,
    used_items: list[str] | None = None,
) -> dict:
    """Generator agent: ask GENERATOR_MODEL to create a round via tool calling.

    The skill file for `mode` is loaded into the system prompt, and the model is
    forced to answer by calling that mode's tool rather than replying in plain text.

    Group settings are passed into the prompt:
      - player_count: number of players in the group
      - vibe: tone of the session (e.g. chill, competitive, chaotic)
      - theme: optional theme/topic; the model picks its own if omitted
      - used_items: words/topics already used this session, which must not be repeated

    Returns the tool-call arguments as a dict. Raises on failure.
    """
    model = os.getenv("GENERATOR_MODEL")
    if not model:
        raise ValueError("GENERATOR_MODEL is not set in .env")

    tool = TOOLS.get(mode)
    if tool is None:
        raise ValueError(f"Unknown mode '{mode}'. Choose from: {', '.join(MODES)}")

    system_prompt = (
        "You are the game master for a party icebreaker game shown on one shared screen. "
        "Follow the skill instructions below exactly. Respond only by calling the "
        f"`{tool['function']['name']}` tool.\n"
        f"You MUST answer by calling the `{tool['function']['name']}` tool. "
        "Do NOT reply with plain text.\n\n"
        f"{load_skill(mode)}"
    )

    user_lines = [
        "Create a new round with these group settings:",
        f"- Number of players: {player_count}",
        f"- Vibe: {vibe or 'chill'} (match the tone, pacing, and energy of the round to this vibe)",
        f"- Theme/topic: {theme}" if theme else "- Theme/topic: none given, pick something fun and fresh",
    ]
    if used_items:
        used = "\n".join(f"  - {item}" for item in used_items)
        user_lines.append(
            "- Already used this session (do NOT repeat or closely resemble any of these "
            "words, topics, questions, or facts):\n" + used
        )
    else:
        user_lines.append("- Already used this session: nothing yet")
    user_prompt = "\n".join(user_lines)

    last_error: Exception | None = None
    for _attempt in range(2):  # first try + one retry
        try:
            response = _client().chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                tools=[tool],
                tool_choice="auto",
            )
            return _extract_round(response.choices[0].message)
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"Generator failed after 2 attempts: {last_error}") from last_error


def ask_model(model: str | None, prompt: str) -> str:
    """Send a single prompt to a model through the LiteLLM gateway and return the reply text.

    Reads LITELLM_BASE_URL and LITELLM_API_KEY from the environment (loaded from .env).
    Raises on failure so the caller can decide how to report the error.
    """
    if not model:
        raise ValueError("Model name is not set in .env")

    client = _client()
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content or ""
