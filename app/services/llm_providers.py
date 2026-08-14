"""
Provider registry + rate-limit tracking.

Each provider here is described purely by config: base URL, model name, and
its known free-tier request budget. Adding a new provider later means adding
one entry to PROVIDERS — nothing else in the router changes.

NOTE: rate limiting here is in-memory (per-process). That's fine for a single
bot instance. If you ever run multiple worker processes, move this counter
into Redis so they share one view of remaining quota.
"""

import time
from dataclasses import dataclass, field


@dataclass
class Provider:
    name: str
    api_key_env: str
    base_url: str
    model: str
    requests_per_minute: int
    _recent_calls: list[float] = field(default_factory=list, repr=False)

    def has_capacity(self) -> bool:
        now = time.time()
        self._recent_calls = [t for t in self._recent_calls if now - t < 60]
        return len(self._recent_calls) < self.requests_per_minute

    def record_call(self):
        self._recent_calls.append(time.time())


PROVIDERS: list[Provider] = [
    Provider(
        name="gemini",
        api_key_env="GEMINI_API_KEY",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        model="gemini-2.5-flash",
        requests_per_minute=15,
    ),
    Provider(
        name="groq",
        api_key_env="GROQ_API_KEY",
        base_url="https://api.groq.com/openai/v1/chat/completions",
        model="llama-3.3-70b-versatile",
        requests_per_minute=30,
    ),
    # Add more free-tier providers here, e.g.:
    # Provider(
    #     name="mistral",
    #     api_key_env="MISTRAL_API_KEY",
    #     base_url="https://api.mistral.ai/v1/chat/completions",
    #     model="mistral-small-latest",
    #     requests_per_minute=20,
    # ),
]
