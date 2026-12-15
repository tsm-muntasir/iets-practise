"""Prompts that exist today.

Only a connectivity check is defined. Prompts for evaluation, scoring, tutoring and question generation
are deliberately not here: they arrive with the features that use them and need the owner's approval
first (see docs/DEVELOPMENT_ROADMAP.md).
"""

from typing import Literal

from pydantic import BaseModel

from app.ai.prompts import PromptRegistry, PromptSpec


class ConnectivityReply(BaseModel):
    status: Literal["ok"]
    echo: str


REGISTRY = PromptRegistry()

CONNECTIVITY_CHECK = REGISTRY.register(
    PromptSpec(
        id="system.connectivity_check",
        version=1,
        system="You are a health check. Answer with the JSON object and nothing else.",
        user='Set "status" to "ok" and set "echo" to this exact word: {word}',
        output_model=ConnectivityReply,
        tier="fast",
        max_tokens=60,
        dev_example='{"status": "ok", "echo": "ping"}',
    )
)
