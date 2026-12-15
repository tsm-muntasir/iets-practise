"""Pull a JSON object out of a model reply. Standard library only.

Models asked for JSON occasionally wrap it in a code fence or add a sentence around it. This accepts
those harmless wrappers and nothing else: the result must be one JSON object. It never repairs
broken JSON, because guessing at missing content would hide real failures.
"""

import json
import re
from typing import Any

_FENCE = re.compile(r"^```[a-zA-Z0-9_-]*\s*\n(.*?)\n?```\s*$", re.DOTALL)


def extract_json_object(text: str) -> dict[str, Any]:
    """Return the parsed object, or raise ValueError describing why not."""
    candidate = text.strip().lstrip("\ufeff")
    if not candidate:
        raise ValueError("The reply was empty.")
    fenced = _FENCE.match(candidate)
    if fenced:
        candidate = fenced.group(1).strip()

    try:
        value = json.loads(candidate)
    except json.JSONDecodeError as first_error:
        start, end = candidate.find("{"), candidate.rfind("}")
        if start == -1 or end <= start:
            raise ValueError(f"The reply is not valid JSON ({first_error.msg}).") from None
        try:
            value = json.loads(candidate[start : end + 1])
        except json.JSONDecodeError as second_error:
            raise ValueError(f"The reply is not valid JSON ({second_error.msg}).") from None

    if not isinstance(value, dict):
        raise ValueError("The reply must be a JSON object.")
    return value
