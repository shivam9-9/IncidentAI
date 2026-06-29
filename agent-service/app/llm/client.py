"""
LangChain LLM Client
────────────────────
Production-grade LLM client using LangChain + OpenAI-compatible APIs.

Features
--------
• OpenAI-compatible: works with OpenAI, Azure OpenAI, Groq, Ollama, Anyscale,
  Together AI, and any endpoint exposing the /v1/chat/completions interface.
• Structured output: ``generate_structured(prompt, SchemaClass)`` uses
  ``ChatOpenAI.with_structured_output`` (function-calling / json_schema mode)
  for guaranteed-valid Pydantic model responses.
• Retry with exponential back-off: rate-limit (429), connection, timeout,
  and 5xx errors are all retried up to ``max_retries`` times (tenacity).
• Token usage tracking: every successful call is recorded in the global
  ``token_tracker`` singleton (prompt + completion tokens per agent/model).
• Budget enforcement: optional per-investigation token budget; calls that
  would exceed the budget return ``None`` immediately without network I/O.
• Graceful degradation: ``generate_structured`` returns ``None`` on LLM
  failure so every agent can fall back to its deterministic engine output.

Configuration (via Settings)
-----------------------------
  llm_provider          "openai" | "mock"
  llm_model             "gpt-4o-mini" (default)
  llm_api_key           sk-...
  llm_base_url          "" (blank = api.openai.com; set for alternate endpoints)
  llm_temperature       0.1
  llm_max_tokens        2048
  llm_max_retries       3
  llm_request_timeout   30.0
  llm_token_budget      0  (0 = unlimited)
"""

from __future__ import annotations

import logging
import time
from typing import Any, Type, TypeVar

from pydantic import BaseModel

from app.llm.token_tracker import token_tracker

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# ── retry predicate ───────────────────────────────────────────────────────────

def _is_retryable(exc: BaseException) -> bool:
    """True for OpenAI rate-limit, connection, timeout and server errors."""
    try:
        import openai
        return isinstance(exc, (
            openai.RateLimitError,
            openai.APIConnectionError,
            openai.APITimeoutError,
            openai.InternalServerError,
        ))
    except ImportError:
        return False


# ── token extraction helper ───────────────────────────────────────────────────

def _extract_token_usage(response: Any) -> tuple[int, int]:
    """
    Extract (prompt_tokens, completion_tokens) from a LangChain AIMessage.
    Checks ``usage_metadata`` (langchain-core ≥ 0.2) then ``response_metadata``.
    Returns (0, 0) if token counts are unavailable.
    """
    # LangChain ≥ 0.2 unified field
    if hasattr(response, "usage_metadata") and response.usage_metadata:
        m = response.usage_metadata
        return (
            getattr(m, "input_tokens",  0) or m.get("input_tokens",  0),
            getattr(m, "output_tokens", 0) or m.get("output_tokens", 0),
        )
    # Older field
    if hasattr(response, "response_metadata") and response.response_metadata:
        usage = response.response_metadata.get("token_usage") or {}
        return (
            usage.get("prompt_tokens", 0),
            usage.get("completion_tokens", 0),
        )
    return 0, 0


# ── main client ───────────────────────────────────────────────────────────────

class LangChainLLMClient:
    """
    OpenAI-compatible LLM client with structured output, retry, and token
    usage tracking.

    Parameters
    ----------
    model, api_key, base_url, temperature, max_tokens:
        Passed directly to ``ChatOpenAI``.
    max_retries:
        Number of retry attempts for retryable errors (tenacity).
    request_timeout:
        HTTP timeout in seconds.
    token_budget:
        Maximum total tokens allowed.  0 = unlimited.
    """

    def __init__(
        self,
        model:           str   = "gpt-4o-mini",
        api_key:         str   = "",
        base_url:        str   = "",
        temperature:     float = 0.1,
        max_tokens:      int   = 2048,
        max_retries:     int   = 3,
        request_timeout: float = 30.0,
        token_budget:    int   = 0,
    ) -> None:
        from langchain_openai import ChatOpenAI

        self.model           = model
        self._max_retries    = max_retries
        self._token_budget   = token_budget

        # Build the base ChatOpenAI instance.
        # We disable langchain's built-in retries (max_retries=0) because we
        # manage retries ourselves with tenacity for finer control.
        self._chat = ChatOpenAI(
            model          = model,
            api_key        = api_key or "sk-placeholder",  # some endpoints skip auth
            base_url       = base_url or None,
            temperature    = temperature,
            max_tokens     = max_tokens,
            max_retries    = 0,
            timeout        = request_timeout,
        )

    # ── public interface ──────────────────────────────────────────────────────

    def generate(
        self,
        prompt:        str,
        system_prompt: str | None = None,
        agent_name:    str        = "",
    ) -> str:
        """
        Generate a free-text response.

        Returns the model's text content.  Never raises — on failure, logs
        the error and returns an empty string.
        """
        from langchain_core.messages import HumanMessage, SystemMessage

        messages = []
        if system_prompt:
            messages.append(SystemMessage(content=system_prompt))
        messages.append(HumanMessage(content=prompt))

        t0 = time.monotonic_ns() // 1_000_000
        try:
            response = self._invoke_with_retry(self._chat, messages)
            duration = (time.monotonic_ns() // 1_000_000) - t0
            prompt_t, compl_t = _extract_token_usage(response)
            token_tracker.record(
                agent_name        = agent_name,
                model             = self.model,
                prompt_tokens     = prompt_t,
                completion_tokens = compl_t,
                structured        = False,
                duration_ms       = duration,
            )
            return str(response.content)

        except Exception as exc:  # noqa: BLE001
            duration = (time.monotonic_ns() // 1_000_000) - t0
            logger.warning(
                "LLM generate failed [agent=%s model=%s]: %s",
                agent_name, self.model, exc,
            )
            token_tracker.record_error(
                agent_name  = agent_name,
                model       = self.model,
                error       = str(exc),
                duration_ms = duration,
            )
            return ""

    def generate_structured(
        self,
        prompt:        str,
        schema:        Type[T],
        system_prompt: str | None = None,
        agent_name:    str        = "",
    ) -> T | None:
        """
        Generate a structured Pydantic model response using OpenAI function-
        calling (or JSON-schema mode for compatible endpoints).

        Returns a validated Pydantic model instance, or ``None`` on failure.
        Failure is logged but never raised — callers must handle ``None``.

        Token budget
        ------------
        If a positive ``token_budget`` is configured and the cumulative token
        usage already exceeds it, the call is skipped and ``None`` is returned
        immediately without network I/O.
        """
        if self._token_budget > 0:
            used = token_tracker.get_total_tokens()
            if used >= self._token_budget:
                logger.warning(
                    "Token budget exhausted (%d/%d) — skipping LLM call [agent=%s]",
                    used, self._token_budget, agent_name,
                )
                return None

        from langchain_core.messages import HumanMessage, SystemMessage

        system_content = system_prompt or (
            "You are an expert SRE performing automated incident investigation. "
            "Respond ONLY with the requested structured JSON output."
        )
        messages = [
            SystemMessage(content=system_content),
            HumanMessage(content=prompt),
        ]

        # with_structured_output uses function-calling by default.
        # For non-OpenAI endpoints that lack function-calling, fall back to
        # json_schema (standard JSON mode) at the cost of slightly less
        # guaranteed validity.
        structured_llm = self._chat.with_structured_output(schema)

        t0 = time.monotonic_ns() // 1_000_000
        try:
            result = self._invoke_with_retry(structured_llm, messages)
            duration = (time.monotonic_ns() // 1_000_000) - t0

            # Token tracking: structured chains don't always expose token info
            # on the final result; try to get it from the underlying message.
            prompt_t, compl_t = 0, 0
            if hasattr(result, "response_metadata"):
                prompt_t, compl_t = _extract_token_usage(result)

            token_tracker.record(
                agent_name        = agent_name,
                model             = self.model,
                prompt_tokens     = prompt_t,
                completion_tokens = compl_t,
                structured        = True,
                duration_ms       = duration,
            )

            if not isinstance(result, schema):
                logger.warning(
                    "generate_structured returned unexpected type %s (expected %s) [agent=%s]",
                    type(result).__name__, schema.__name__, agent_name,
                )
                return None

            logger.debug(
                "generate_structured OK [agent=%s schema=%s duration=%dms]",
                agent_name, schema.__name__, duration,
            )
            return result

        except Exception as exc:  # noqa: BLE001
            duration = (time.monotonic_ns() // 1_000_000) - t0
            logger.warning(
                "generate_structured failed [agent=%s schema=%s]: %s",
                agent_name, schema.__name__, exc,
            )
            token_tracker.record_error(
                agent_name  = agent_name,
                model       = self.model,
                error       = str(exc),
                duration_ms = duration,
            )
            return None

    # ── retry logic ───────────────────────────────────────────────────────────

    def _invoke_with_retry(self, chain: Any, messages: list) -> Any:
        """
        Invoke a LangChain runnable with exponential back-off retry.

        Retries on:
          - openai.RateLimitError  (HTTP 429)
          - openai.APIConnectionError
          - openai.APITimeoutError
          - openai.InternalServerError  (HTTP 5xx)

        Non-retryable errors (e.g. authentication, invalid request) propagate
        immediately so callers can log and handle them.
        """
        from tenacity import (
            RetryError,
            retry,
            retry_if_exception,
            stop_after_attempt,
            wait_exponential,
            before_sleep_log,
        )

        @retry(
            retry        = retry_if_exception(_is_retryable),
            stop         = stop_after_attempt(self._max_retries + 1),
            wait         = wait_exponential(multiplier=1.5, min=2, max=60),
            before_sleep = before_sleep_log(logger, logging.WARNING),
            reraise      = True,
        )
        def _invoke() -> Any:
            return chain.invoke(messages)

        return _invoke()
