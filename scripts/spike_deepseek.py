"""Gate G7: one streaming DeepSeek completion with thinking disabled.

Run: DEEPSEEK_API_KEY=... DEEPSEEK_MODEL=deepseek-flash uv run python scripts/spike_deepseek.py
"""

import os
import sys
import time

from openai import OpenAI

BASE_URL = "https://api.deepseek.com"
PROMPT = "In one sentence, what is personal income tax?"


def main() -> int:
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    model = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")
    if not api_key:
        print("DEEPSEEK_API_KEY is not set", file=sys.stderr)
        return 1

    client = OpenAI(api_key=api_key, base_url=BASE_URL)
    start = time.perf_counter()
    stream = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": PROMPT}],
        stream=True,
        extra_body={"thinking": {"type": "disabled"}},
    )

    first_token_s: float | None = None
    parts: list[str] = []
    for chunk in stream:
        delta = chunk.choices[0].delta.content if chunk.choices else None
        if delta:
            if first_token_s is None:
                first_token_s = time.perf_counter() - start
            parts.append(delta)

    total_s = time.perf_counter() - start
    if first_token_s is None:
        print("No content tokens received", file=sys.stderr)
        return 1
    print(f"model={model}")
    print(f"time_to_first_token_s={first_token_s:.2f}")
    print(f"total_s={total_s:.2f}")
    print(f"text={''.join(parts)!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
