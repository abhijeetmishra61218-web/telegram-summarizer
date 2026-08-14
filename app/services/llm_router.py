"""
Multi-provider LLM router.

Picks the first provider that has an API key configured and capacity left
in its rolling 60-second window. Falls back automatically on 429/errors.
"""

import os
import asyncio
import logging

import aiohttp

from app.services.llm_providers import PROVIDERS, Provider

logger = logging.getLogger(__name__)


class AllProvidersExhaustedError(Exception):
    pass


async def _call_provider(
    session: aiohttp.ClientSession, provider: Provider, prompt: str, max_tokens: int
) -> str:
    api_key = os.getenv(provider.api_key_env)
    if not api_key:
        raise RuntimeError(f"{provider.api_key_env} not set")

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": provider.model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
        "max_tokens": max_tokens,
    }

    async with session.post(provider.base_url, json=payload, headers=headers, timeout=60) as resp:
        if resp.status == 429:
            raise aiohttp.ClientResponseError(
                resp.request_info, resp.history, status=429, message="rate limited"
            )
        resp.raise_for_status()
        data = await resp.json()
        return data["choices"][0]["message"]["content"]


async def call_llm(prompt: str, max_tokens: int = 1024, max_wait_seconds: int = 30) -> str:
    waited = 0
    backoff = 3

    while waited <= max_wait_seconds:
        for provider in PROVIDERS:
            if not os.getenv(provider.api_key_env):
                continue
            if not provider.has_capacity():
                continue

            try:
                async with aiohttp.ClientSession() as session:
                    provider.record_call()
                    result = await _call_provider(session, provider, prompt, max_tokens)
                    logger.info("LLM call served by provider=%s", provider.name)
                    return result
            except Exception as e:
                logger.warning("Provider %s failed (%s), trying next", provider.name, e)
                continue

        await asyncio.sleep(backoff)
        waited += backoff

    raise AllProvidersExhaustedError(
        "All configured LLM providers are rate-limited or unavailable right now."
    )
