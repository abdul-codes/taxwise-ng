"""DeepSeek through the OpenAI SDK. Thinking is disabled, so there is no reasoning stream."""

from collections.abc import Iterator

import openai
from openai import OpenAI

from core.llm.provider import LLMError

BASE_URL = "https://api.deepseek.com"
MAX_TOKENS = 900
TEMPERATURE = 0.1
TIMEOUT_S = 45.0


class DeepSeekProvider:
    def __init__(self, api_key: str, model: str, client: OpenAI | None = None) -> None:
        self._model = model
        self._client = client or OpenAI(
            api_key=api_key, base_url=BASE_URL, timeout=TIMEOUT_S, max_retries=0
        )

    def stream(self, system: str, user: str) -> Iterator[str]:
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                stream=True,
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE,
                extra_body={"thinking": {"type": "disabled"}},
            )
            for chunk in response:
                if not chunk.choices:
                    continue
                # Only `content`; any `reasoning_content` delta is deliberately ignored.
                delta = chunk.choices[0].delta.content
                if delta:
                    yield delta
        except openai.OpenAIError as exc:
            raise LLMError(str(exc)) from exc
