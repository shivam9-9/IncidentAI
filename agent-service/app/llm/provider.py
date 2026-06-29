"""
LLM Provider Factory
────────────────────
Centralised factory that builds the right LLM client based on ``Settings``.

Supported providers
-------------------
  "openai"  — ChatOpenAI (any OpenAI-compatible endpoint)
  "mock"    — MockLLMClient (deterministic, no network I/O; used in tests)

Both clients expose the same interface:
  generate(prompt, system_prompt, agent_name) → str
  generate_structured(prompt, schema, system_prompt, agent_name) → T | None

Usage
-----
    from app.llm.provider import get_llm_client
    llm = get_llm_client()           # uses settings singleton
    text  = llm.generate("Hello!")
    model = llm.generate_structured("Analyse ...", MySchema)
"""

from __future__ import annotations

import logging
from typing import Any, Type, TypeVar

from pydantic import BaseModel

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


# ── mock client ───────────────────────────────────────────────────────────────

class MockLLMClient:
    """
    Deterministic, zero-latency LLM client used when ``LLM_PROVIDER=mock``
    (default for local development and CI).

    ``generate``            → returns a fixed placeholder string.
    ``generate_structured`` → returns a sensible default-filled schema instance
                              so agent logic that merges LLM output can be
                              exercised without real API keys.
    """

    def __init__(self, model: str = "mock-gpt-4o-mini") -> None:
        self.model = model

    def generate(
        self,
        prompt:        str,
        system_prompt: str | None = None,
        agent_name:    str        = "",
    ) -> str:
        return (
            f"[MOCK-LLM/{self.model}] Generated response for agent '{agent_name}'. "
            f"Prompt preview: {prompt[:80]}..."
        )

    def generate_structured(
        self,
        prompt:        str,
        schema:        Type[T],
        system_prompt: str | None = None,
        agent_name:    str        = "",
    ) -> T | None:
        """
        Always returns ``None`` so every agent exercises its deterministic
        fallback path — the same code that runs when the real LLM is
        unavailable.  This keeps mock behaviour predictable and ensures
        deterministic engine outputs drive the test assertions.
        """
        return None


# ── backward-compat shim ──────────────────────────────────────────────────────

class LLMProvider:
    """
    Legacy abstract base kept so that old code importing ``LLMProvider`` still
    compiles.  New code should use ``LangChainLLMClient`` or ``MockLLMClient``
    directly (both expose the same duck-typed interface).
    """


# ── factory ───────────────────────────────────────────────────────────────────

def create_llm_provider(provider: str, model: str, api_key: str = "") -> Any:
    """
    Legacy factory signature — delegates to :func:`get_llm_client`.
    Kept for backward compatibility with ``BaseAgent.__init__``.
    """
    from app.config import settings

    if provider == "mock":
        return MockLLMClient(model=model)

    from app.llm.client import LangChainLLMClient
    return LangChainLLMClient(
        model           = model,
        api_key         = api_key or settings.llm_api_key,
        base_url        = settings.llm_base_url,
        temperature     = settings.llm_temperature,
        max_tokens      = settings.llm_max_tokens,
        max_retries     = settings.llm_max_retries,
        request_timeout = settings.llm_request_timeout,
        token_budget    = settings.llm_token_budget,
    )


def get_llm_client() -> Any:
    """
    Return the configured LLM client singleton based on ``Settings``.

    Chooses ``MockLLMClient`` when:
      * ``LLM_PROVIDER=mock``  (explicit)
      * ``LLM_API_KEY`` is blank AND ``LLM_BASE_URL`` is blank  (implicit fallback)

    Otherwise returns ``LangChainLLMClient``.
    """
    from app.config import settings

    if settings.llm_provider == "mock":
        logger.info("LLM provider: mock (no API calls)")
        return MockLLMClient(model=settings.llm_model)

    if not settings.llm_api_key and not settings.llm_base_url:
        logger.warning(
            "LLM_API_KEY and LLM_BASE_URL are both empty — falling back to mock provider. "
            "Set LLM_API_KEY (or LLM_BASE_URL for local endpoints) to enable real LLM calls."
        )
        return MockLLMClient(model=settings.llm_model)

    from app.llm.client import LangChainLLMClient
    logger.info(
        "LLM provider: openai-compatible [model=%s base_url=%s]",
        settings.llm_model,
        settings.llm_base_url or "api.openai.com",
    )
    return LangChainLLMClient(
        model           = settings.llm_model,
        api_key         = settings.llm_api_key,
        base_url        = settings.llm_base_url,
        temperature     = settings.llm_temperature,
        max_tokens      = settings.llm_max_tokens,
        max_retries     = settings.llm_max_retries,
        request_timeout = settings.llm_request_timeout,
        token_budget    = settings.llm_token_budget,
    )
