from types import SimpleNamespace
from typing import Any

import openai
import pytest

from core.llm.deepseek import MAX_TOKENS, DeepSeekProvider
from core.llm.provider import LLMError


def delta(content: str | None = None, reasoning: str | None = None) -> SimpleNamespace:
    inner = SimpleNamespace(content=content, reasoning_content=reasoning)
    return SimpleNamespace(choices=[SimpleNamespace(delta=inner)])


class FakeCompletions:
    def __init__(self, chunks: list[Any], error: Exception | None = None) -> None:
        self.chunks, self.error = chunks, error
        self.kwargs: dict[str, Any] = {}

    def create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        if self.error:
            raise self.error
        return iter(self.chunks)


def provider(completions: FakeCompletions) -> DeepSeekProvider:
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return DeepSeekProvider("key", "deepseek-flash", client=client)  # type: ignore[arg-type]


def test_streams_content_and_ignores_reasoning() -> None:
    completions = FakeCompletions(
        [
            delta(reasoning="thinking"),
            delta("Hel"),
            SimpleNamespace(choices=[]),
            delta(None),
            delta("lo"),
        ]
    )
    assert "".join(provider(completions).stream("sys", "user")) == "Hello"


def test_request_settings() -> None:
    completions = FakeCompletions([delta("x")])
    list(provider(completions).stream("sys", "user"))
    kwargs = completions.kwargs
    assert kwargs["model"] == "deepseek-flash"
    assert kwargs["stream"] is True
    assert kwargs["max_tokens"] == MAX_TOKENS == 900
    assert kwargs["temperature"] <= 0.2
    assert kwargs["extra_body"] == {"thinking": {"type": "disabled"}}
    assert [m["role"] for m in kwargs["messages"]] == ["system", "user"]


def test_vendor_errors_become_llm_error() -> None:
    error = openai.OpenAIError("connection refused")
    with pytest.raises(LLMError):
        list(provider(FakeCompletions([], error)).stream("sys", "user"))


def test_client_is_configured_for_deepseek() -> None:
    client = DeepSeekProvider("key", "m")._client
    assert str(client.base_url).startswith("https://api.deepseek.com")
    assert client.timeout == 45.0
