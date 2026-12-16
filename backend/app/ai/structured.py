"""Structured output: ask a provider for JSON, validate it with Pydantic, and repair once if needed.

The schema sent to the vendor is a strict-mode *shape*. Pydantic is the source of truth for values, so
a reply that the vendor accepted can still be rejected here (a band of 9.5, a missing quote). When
validation fails, the exact problems are sent back once. If the second reply also fails, the result
is rejected with `AIOutputInvalid`. Unvalidated output is never returned.
"""

import json
import logging
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.ai.interfaces import ChatMessage, LLMProvider, LLMRequest, RawCompletion, StructuredResult, Usage
from app.ai.json_extract import extract_json_object
from app.ai.prompts import PromptSpec, render
from app.ai.schema_tools import strictify_schema
from app.core.provider_errors import AIOutputInvalid, AIOutputTruncated

T = TypeVar("T", bound=BaseModel)
log = logging.getLogger(__name__)
DEV_FALLBACK_NAME = "dev-fallback"


def _problems(error: ValidationError | ValueError) -> str:
    """A short, model-readable list of what was wrong. Never echoes the full reply back."""
    if isinstance(error, ValidationError):
        lines = [f"- {'.'.join(str(p) for p in e['loc']) or 'reply'}: {e['msg']}" for e in error.errors()[:8]]
        return "\n".join(lines)
    return f"- {error}"


async def generate_structured(
    provider: LLMProvider,
    spec: PromptSpec,
    values: dict[str, object],
    *,
    max_repairs: int = 1,
) -> StructuredResult[BaseModel]:
    model_cls: type[BaseModel] = spec.output_model
    system, user = render(spec, values)
    request = LLMRequest(
        system=system,
        messages=[ChatMessage("user", user)],
        json_schema=strictify_schema(model_cls.model_json_schema()),
        schema_name=spec.schema_name,
        tier=spec.tier,  # type: ignore[arg-type]
        max_tokens=spec.max_tokens,
        dev_example=spec.dev_example,
    )

    total = Usage()
    attempts = 0
    last: RawCompletion | None = None
    while True:
        attempts += 1
        completion = await provider.generate(request)
        last = completion
        total = total + completion.usage
        if completion.finish_reason in ("length", "max_tokens"):
            raise AIOutputTruncated("The reply was cut off by the token limit.", provider=completion.provider)
        try:
            value = model_cls.model_validate(extract_json_object(completion.text))
        except (ValidationError, ValueError) as exc:
            if attempts > max_repairs:
                log.warning(
                    "structured output rejected",
                    extra={
                        "prompt_id": spec.id,
                        "prompt_version": spec.version,
                        "attempts": attempts,
                        "provider": completion.provider,
                    },
                )
                raise AIOutputInvalid(
                    f"The model's reply did not match the required format after {attempts} attempt(s).",
                    provider=completion.provider,
                ) from exc
            request = LLMRequest(
                system=request.system,
                messages=[
                    *request.messages,
                    ChatMessage("assistant", completion.text[:4000]),
                    ChatMessage(
                        "user",
                        "That reply could not be used. Problems:\n"
                        + _problems(exc)
                        + "\nReply again with only the corrected JSON.",
                    ),
                ],
                json_schema=request.json_schema,
                schema_name=request.schema_name,
                tier=request.tier,
                max_tokens=request.max_tokens,
                dev_example=request.dev_example,
            )
            continue
        break

    assert last is not None
    return StructuredResult(
        value=value,
        usage=total,
        provider=last.provider,
        model=last.model,
        latency_ms=last.latency_ms,
        attempts=attempts,
        repaired=attempts > 1,
        is_dev_fallback=last.provider == DEV_FALLBACK_NAME,
    )


def dump(value: BaseModel) -> str:
    return json.dumps(value.model_dump(mode="json"), ensure_ascii=False)
