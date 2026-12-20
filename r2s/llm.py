"""Thin wrapper around the Anthropic API.

Everything in the app works without a key (demo mode). When ANTHROPIC_API_KEY
is set, the parser, Radar and Rights Check switch to live LLM calls.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

DEFAULT_MODEL = os.getenv("R2S_MODEL", "claude-sonnet-4-5")
WEB_SEARCH_TOOL = os.getenv("R2S_WEB_SEARCH_TOOL", "web_search_20250305")


def live_available() -> bool:
    if not os.getenv("ANTHROPIC_API_KEY"):
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def _client():
    import anthropic

    return anthropic.Anthropic()


def _text_of(response) -> str:
    return "\n".join(
        block.text for block in response.content if getattr(block, "type", "") == "text"
    )


def extract_json(text: str) -> Any:
    """Pull the first JSON object or array out of model text."""
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    candidate = fenced.group(1) if fenced else text
    for opener, closer in (("{", "}"), ("[", "]")):
        start = candidate.find(opener)
        end = candidate.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(candidate[start : end + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError("No JSON found in model response")


def ask_json(system: str, prompt: str, *, web_search: bool = False,
             max_searches: int = 6, max_tokens: int = 4000) -> Any:
    """Send one prompt, return parsed JSON. Optionally lets the model search the web."""
    kwargs: dict[str, Any] = dict(
        model=DEFAULT_MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": prompt}],
    )
    if web_search:
        kwargs["tools"] = [{"type": WEB_SEARCH_TOOL, "name": "web_search",
                            "max_uses": max_searches}]
    response = _client().messages.create(**kwargs)
    return extract_json(_text_of(response))
