"""Labelled development provider. It never contacts a vendor and never invents content.

It returns the canned example a prompt supplies for exactly this purpose, and fails if there is none.
Every result carries provider "dev-fallback", so API responses and the UI can show that the output is
not real. Settings validation refuses it in staging and production.
"""

import time

from app.ai.interfaces import LLMRequest, RawCompletion, Usage
from app.core.provider_errors import ProviderBadRequest


class DevFallbackLLM:
    name = "dev-fallback"

    async def generate(self, request: LLMRequest) -> RawCompletion:
        started = time.perf_counter()
        if request.dev_example is None:
            raise ProviderBadRequest(
                "The development fallback has no example reply for this prompt, so it cannot answer.",
                provider=self.name,
            )
        return RawCompletion(
            text=request.dev_example,
            usage=Usage(),
            provider=self.name,
            model="dev-fallback",
            latency_ms=int((time.perf_counter() - started) * 1000),
            finish_reason="stop",
        )
