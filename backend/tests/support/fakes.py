"""A scriptable LLM provider for tests. Each call pops the next item: text to return, or an exception to raise."""

from app.ai.interfaces import LLMRequest, RawCompletion, Usage


class FakeLLM:
    def __init__(
        self,
        *script: str | Exception,
        name: str = "fake",
        model: str = "fake-model",
        usage: Usage | None = None,
    ):
        self.name = name
        self.model = model
        self._script = list(script)
        self._usage = usage or Usage(10, 5)
        self.requests: list[LLMRequest] = []

    async def generate(self, request: LLMRequest) -> RawCompletion:
        self.requests.append(request)
        if not self._script:
            raise AssertionError("FakeLLM was called more times than scripted")
        item = self._script.pop(0)
        if isinstance(item, Exception):
            raise item
        return RawCompletion(
            text=item,
            usage=self._usage,
            provider=self.name,
            model=self.model,
            latency_ms=7,
            finish_reason="stop",
        )

    def script(self, *items: str | Exception) -> "FakeLLM":
        self._script = list(items)
        return self

    @property
    def calls(self) -> int:
        return len(self.requests)
