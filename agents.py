"""AI agents that generate and run party icebreaker games.

Placeholder module: agent logic will be added later.
"""

import os

from openai import OpenAI


def ask_model(model: str | None, prompt: str) -> str:
    """Send a single prompt to a model through the LiteLLM gateway and return the reply text.

    Reads LITELLM_BASE_URL and LITELLM_API_KEY from the environment (loaded from .env).
    Raises on failure so the caller can decide how to report the error.
    """
    if not model:
        raise ValueError("Model name is not set in .env")

    client = OpenAI(
        base_url=os.getenv("LITELLM_BASE_URL"),
        api_key=os.getenv("LITELLM_API_KEY"),
    )
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content or ""
