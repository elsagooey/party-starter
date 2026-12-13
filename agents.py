"""AI agents that generate and run party icebreaker games."""

import copy
import json
import os
import random
import re
import time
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
                        "description": "Vague hint shown only to the imposter. Must not contain the secret word.",
                    },
                    "discussion_question": {
                        "type": "string",
                        "description": "Open-ended question the group discusses during the round.",
                    },
                    "imposter_index": {
                        "type": "integer",
                        "minimum": 0,
                        "description": "Zero-based index of the imposter in the player list.",
                    },
                },
                "required": [
                    "category",
                    "secret_word",
                    "imposter_hint",
                    "discussion_question",
                    "imposter_index",
                ],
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
                    "explanations": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 3,
                        "maxItems": 3,
                        "description": "Exactly three reveal explanations, one per statement, in the same order as statements.",
                    },
                },
                "required": ["topic", "statements", "lie_index", "explanations"],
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


class RoundValidationError(ValueError):
    """Raised when a generated round does not meet the mode's requirements."""


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_text_list(value, length: int) -> bool:
    return isinstance(value, list) and len(value) == length and all(_is_text(v) for v in value)


def _validate_imposter(data: dict, player_count: int) -> list[str]:
    errors = []
    for key in ("category", "secret_word", "imposter_hint", "discussion_question"):
        if not _is_text(data.get(key)):
            errors.append(f"'{key}' is required and must be a non-empty string")

    secret, hint = data.get("secret_word"), data.get("imposter_hint")
    if _is_text(secret) and _is_text(hint):
        pattern = rf"(?<!\w){re.escape(secret.strip())}(?:e?s)?(?!\w)"
        if re.search(pattern, hint, re.IGNORECASE):
            errors.append("'imposter_hint' must not contain the secret word")

    index = data.get("imposter_index")
    if not _is_int(index) or not 0 <= index < max(player_count, 1):
        errors.append(f"'imposter_index' must be an integer from 0 to {max(player_count, 1) - 1}")
    return errors


def _validate_two_truths(data: dict, player_count: int) -> list[str]:
    errors = []
    if not _is_text(data.get("topic")):
        errors.append("'topic' is required and must be a non-empty string")
    if not _is_text_list(data.get("statements"), 3):
        errors.append("'statements' must be exactly 3 non-empty strings")
    lie_index = data.get("lie_index")
    if not _is_int(lie_index) or not 0 <= lie_index <= 2:
        errors.append("'lie_index' must be an integer from 0 to 2")
    if not _is_text_list(data.get("explanations"), 3):
        errors.append("'explanations' must be exactly 3 non-empty strings, one per statement")
    return errors


def _validate_trivia(data: dict, player_count: int) -> list[str]:
    errors = []
    if not _is_text(data.get("theme")):
        errors.append("'theme' is required and must be a non-empty string")
    questions = data.get("questions")
    if not isinstance(questions, list) or len(questions) != 5:
        errors.append("'questions' must be a list of exactly 5 questions")
        return errors
    for n, q in enumerate(questions, start=1):
        if not isinstance(q, dict):
            errors.append(f"question {n} must be an object")
            continue
        if not _is_text(q.get("question")):
            errors.append(f"question {n} needs non-empty question text")
        if not _is_text_list(q.get("options"), 4):
            errors.append(f"question {n} must have exactly 4 non-empty options")
        answer = q.get("correct_index")
        if not _is_int(answer) or not 0 <= answer <= 3:
            errors.append(f"question {n} needs a correct_index from 0 to 3")
    return errors


_VALIDATORS = {
    "imposter": _validate_imposter,
    "two_truths": _validate_two_truths,
    "trivia": _validate_trivia,
}


def validate_round(mode: str, data: dict, player_count: int = 4) -> None:
    """Check a generated round against its mode's rules. Raises RoundValidationError."""
    errors = _VALIDATORS[mode](data, player_count)
    if errors:
        raise RoundValidationError("; ".join(errors))


def generate_round(
    mode: str,
    player_count: int = 4,
    vibe: str = "chill",
    theme: str | None = None,
    used_items: list[str] | None = None,
    previous_draft: dict | None = None,
    critic_feedback: str | None = None,
) -> dict:
    """Generator agent: ask GENERATOR_MODEL to create a round via tool calling.

    The skill file for `mode` is loaded into the system prompt, and the model is
    forced to answer by calling that mode's tool rather than replying in plain text.

    Group settings are passed into the prompt:
      - player_count: number of players in the group
      - vibe: tone of the session (e.g. chill, competitive, chaotic)
      - theme: optional theme/topic; the model picks its own if omitted
      - used_items: words/topics already used this session, which must not be repeated
      - previous_draft / critic_feedback: when given, the call is a rewrite of that
        draft that must address the critic's feedback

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

    if previous_draft is not None:
        user_prompt += (
            "\n\nThis is a REWRITE. Your previous draft was reviewed by a tough critic.\n"
            f"Previous draft:\n{json.dumps(previous_draft, indent=2, ensure_ascii=False)}\n\n"
            f"Critic feedback:\n{critic_feedback or 'No specific feedback.'}\n\n"
            "Write a clearly improved round that addresses every point of feedback. "
            "Do not just reword the old draft: replace weak words, statements, or "
            "questions with fresher, more specific ones."
        )

    last_error: Exception | None = None
    feedback: str | None = None
    for _attempt in range(2):  # first try + one retry
        content = user_prompt
        if feedback:
            content += (
                f"\n\nYour previous answer was rejected: {feedback}.\n"
                "Fix these problems and call the tool again with a corrected round."
            )
        try:
            response = _client().chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": content},
                ],
                tools=[tool],
                tool_choice="auto",
            )
        except Exception as exc:  # API/network error: retry without feedback
            last_error, feedback = exc, None
            continue
        try:
            round_data = _extract_round(response.choices[0].message)
            validate_round(mode, round_data, player_count)
            return round_data
        except Exception as exc:  # bad output: retry with the error included
            last_error, feedback = exc, str(exc)
    raise RuntimeError(f"Generator failed after 2 attempts: {last_error}") from last_error


SCORE_TOOL = {
    "type": "function",
    "function": {
        "name": "score_round",
        "description": "Submit scores and feedback for a drafted party game round.",
        "parameters": {
            "type": "object",
            "properties": {
                "surprise": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "description": "How unexpected and fresh the content is. Generic picks score low.",
                },
                "fun": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "description": "How fun the round would be to play with a group.",
                },
                "difficulty": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "description": "How hard the round is. Judge whether it fits the mode's skill file.",
                },
                "problems_found": {
                    "type": "boolean",
                    "description": (
                        "True if anything is inappropriate, factually doubtful, "
                        "or breaks the skill file's rules."
                    ),
                },
                "feedback": {
                    "type": "string",
                    "description": "Specific, actionable feedback on what to change and why.",
                },
            },
            "required": ["surprise", "fun", "difficulty", "problems_found", "feedback"],
            "additionalProperties": False,
        },
    },
}


def _validate_scores(data: dict) -> None:
    errors = []
    for key in ("surprise", "fun", "difficulty"):
        value = data.get(key)
        if not _is_int(value) or not 1 <= value <= 10:
            errors.append(f"'{key}' must be an integer from 1 to 10")
    if not isinstance(data.get("problems_found"), bool):
        errors.append("'problems_found' must be true or false")
    if not _is_text(data.get("feedback")):
        errors.append("'feedback' is required and must be a non-empty string")
    if errors:
        raise RoundValidationError("; ".join(errors))


def critique_round(mode: str, round_data: dict) -> dict:
    """Critic agent: ask CRITIC_MODEL to review a drafted round and score it.

    The mode's skill file is loaded into the system prompt so the critic judges the
    round against the same rules the generator followed. The model answers by calling
    the `score_round` tool (tool_choice="auto"); if it replies with plain text instead,
    JSON is parsed from the message. Retries once on failure.

    Returns {"surprise", "fun", "difficulty", "problems_found", "feedback"}.
    """
    model = os.getenv("CRITIC_MODEL")
    if not model:
        raise ValueError("CRITIC_MODEL is not set in .env")

    skill = load_skill(mode)  # also validates the mode

    system_prompt = (
        "You are a tough, honest critic for a party icebreaker game shown on one shared screen. "
        "You review a drafted round and score it. Do not be generous: most drafts should "
        "land in the 3-7 range, and a 9 or 10 must be earned.\n\n"
        "Scoring guidance:\n"
        "- surprise: generic, obvious, or overused content scores LOW (1-3). For example, "
        "words like 'popcorn' or 'dog' are bland and should score low on surprise. "
        "Specific, vivid, unexpected picks score high.\n"
        "- fun: would a group actually enjoy this and laugh or argue about it?\n"
        "- difficulty: how hard it is to play or answer, judged against what this mode's "
        "skill file calls for.\n"
        "- problems_found: set to true for anything inappropriate for a classroom, factually "
        "doubtful, or that breaks a rule in the skill file below. Otherwise false.\n"
        "- feedback: be specific and actionable. Name the exact word, statement, or question "
        "that is weak and say how to improve it.\n\n"
        "You MUST answer by calling the `score_round` tool. Do NOT reply with plain text.\n\n"
        "The skill file for this game mode follows. Judge the draft against it.\n\n"
        f"{skill}"
    )
    user_prompt = (
        "Review this drafted round and score it:\n\n"
        f"{json.dumps(round_data, indent=2, ensure_ascii=False)}"
    )

    last_error: Exception | None = None
    for _attempt in range(2):  # first try + one retry
        try:
            response = _client().chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                tools=[SCORE_TOOL],
                tool_choice="auto",
            )
            scores = _extract_round(response.choices[0].message)
            _validate_scores(scores)
            return scores
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"Critic failed after 2 attempts: {last_error}") from last_error


PASS_AVERAGE = 7  # average of surprise, fun, difficulty needed to accept a draft
MAX_REWRITES = 2


def _score_summary(scores: dict) -> dict:
    average = (scores["surprise"] + scores["fun"] + scores["difficulty"]) / 3
    return {
        "surprise": scores["surprise"],
        "fun": scores["fun"],
        "difficulty": scores["difficulty"],
        "average": round(average, 2),
        "problems_found": scores["problems_found"],
    }


def _rank(scores: dict | None) -> tuple[int, float]:
    """Sort key for picking the best draft: no problems first, then highest average.

    Unscored drafts (critic failed) rank below every scored draft.
    """
    if scores is None:
        return (-1, 0.0)
    return (0 if scores["problems_found"] else 1, scores["average"])


def shuffle_round(mode: str, round_data: dict, player_count: int) -> dict:
    """Randomize positions in code instead of trusting the model's order.

    Returns a shuffled copy; the input is not modified. Run this on a validated round,
    after the critic is done, so every index below is known to be valid.
      - imposter: imposter_index is picked at random from the players.
      - two_truths: statements and explanations are reordered together and
        lie_index follows the lie to its new position.
      - trivia: each question's options are shuffled and correct_index follows
        the correct answer.
    """
    result = copy.deepcopy(round_data)

    if mode == "imposter":
        result["imposter_index"] = random.randrange(max(player_count, 1))

    elif mode == "two_truths":
        order = list(range(len(result["statements"])))
        random.shuffle(order)
        lie = result["lie_index"]
        result["statements"] = [result["statements"][i] for i in order]
        result["explanations"] = [result["explanations"][i] for i in order]
        result["lie_index"] = order.index(lie)

    elif mode == "trivia":
        for q in result["questions"]:
            order = list(range(len(q["options"])))
            random.shuffle(order)
            correct = q["correct_index"]
            q["options"] = [q["options"][i] for i in order]
            q["correct_index"] = order.index(correct)

    return result


def run_round(
    mode: str,
    player_count: int = 4,
    vibe: str = "chill",
    theme: str | None = None,
    used_items: list[str] | None = None,
    critic_on: bool = True,
) -> dict:
    """Orchestrator: generator drafts a round, critic scores it, generator rewrites.

    A draft is accepted when the average of surprise, fun, and difficulty is at least
    PASS_AVERAGE and the critic found no problems. Otherwise the draft and the critic's
    feedback go back to the generator for a rewrite, up to MAX_REWRITES times. The best
    valid draft is kept (drafts without problems beat drafts with problems, then the
    highest average wins; ties go to the earlier draft).

    With critic_on=False the critic and rewrites are skipped: the first valid draft
    from the generator is used as-is (generate_round already validates it).

    Returns {"round", "scores", "trace", "critic_on", "drafts", "seconds"}:
      - round: the kept draft, shuffled in code (see shuffle_round) so positions and
        indexes are random
      - scores: the kept draft's scores, or None if it was not scored
      - trace: one entry per draft with its scores, verdict, feedback, and whether it
        was kept
      - critic_on: whether the critic was used
      - drafts: number of drafts the generator produced
      - seconds: total wall-clock generation time, including critic calls and shuffling

    Raises only if the very first draft cannot be generated.
    """
    started = time.perf_counter()

    if not critic_on:
        draft = generate_round(
            mode,
            player_count=player_count,
            vibe=vibe,
            theme=theme,
            used_items=used_items,
        )
        trace = [
            {
                "draft": 1,
                "kind": "initial",
                "scores": None,
                "verdict": "critic_off",
                "feedback": None,
                "kept": True,
            }
        ]
        return {
            "round": shuffle_round(mode, draft, player_count),
            "scores": None,
            "trace": trace,
            "critic_on": False,
            "drafts": 1,
            "seconds": round(time.perf_counter() - started, 2),
        }

    drafts: list[tuple[dict, dict | None, dict]] = []  # (round, scores, trace entry)
    trace: list[dict] = []
    previous_draft: dict | None = None
    feedback: str | None = None

    for n in range(MAX_REWRITES + 1):
        entry: dict = {"draft": n + 1, "kind": "initial" if n == 0 else "rewrite"}
        trace.append(entry)

        try:
            draft = generate_round(
                mode,
                player_count=player_count,
                vibe=vibe,
                theme=theme,
                used_items=used_items,
                previous_draft=previous_draft,
                critic_feedback=feedback,
            )
        except Exception as exc:
            if not drafts:
                raise
            entry.update(scores=None, verdict="error", feedback=None, error=str(exc))
            break

        try:
            critique = critique_round(mode, draft)
        except Exception as exc:
            entry.update(scores=None, verdict="unscored", feedback=None, error=f"Critic failed: {exc}")
            drafts.append((draft, None, entry))
            break

        scores = _score_summary(critique)
        feedback = critique["feedback"]
        accepted = scores["average"] >= PASS_AVERAGE and not scores["problems_found"]
        if accepted:
            verdict = "accepted"
        elif n < MAX_REWRITES:
            verdict = "rewrite_requested"
        else:
            verdict = "rejected"  # out of rewrites; the best draft is still returned
        entry.update(scores=scores, verdict=verdict, feedback=feedback)
        drafts.append((draft, scores, entry))

        if accepted:
            break
        previous_draft = draft

    best_round, best_scores, best_entry = max(drafts, key=lambda d: _rank(d[1]))
    for item in trace:
        item["kept"] = item is best_entry
    # Shuffle only the final round; the critic scored the model's original order.
    best_round = shuffle_round(mode, best_round, player_count)
    return {
        "round": best_round,
        "scores": best_scores,
        "trace": trace,
        "critic_on": True,
        "drafts": len(drafts),
        "seconds": round(time.perf_counter() - started, 2),
    }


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
