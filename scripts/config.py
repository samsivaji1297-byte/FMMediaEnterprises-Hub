#!/usr/bin/env python3
"""Backward-compatible Multi-Provider LLM configuration facade.

Preserves GROQ_FIRST_CASCADE, GEMINI_FIRST_CASCADE, DEFAULT_HYBRID_CASCADE,
get_client(), get_groq_client(), and call_with_fallback() for existing engines
while logging all execution telemetry through scripts/core/llm_router.py.
"""

from __future__ import annotations

import inspect
import os
import random
import sys
import time
from pathlib import Path
from typing import Any, Callable

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from core.llm_router import record_telemetry, route_llm_call  # noqa: E402

try:
    from google import genai
    from google.genai.errors import APIError
except ImportError:
    genai = None
    APIError = Exception

try:
    from groq import Groq
except ImportError:
    Groq = None

# --- Standardized Multi-Provider Cascade Presets ---

GROQ_FIRST_CASCADE = [
    {"provider": "groq", "model": "openai/gpt-oss-20b"},
    {"provider": "groq", "model": "openai/gpt-oss-120b"},
    {"provider": "gemini", "model": "gemini-3.8-flash"},
    {"provider": "gemini", "model": "gemini-3.6-flash"},
]

GEMINI_FIRST_CASCADE = [
    {"provider": "gemini", "model": "gemini-3.8-flash"},
    {"provider": "gemini", "model": "gemini-3.6-flash"},
    {"provider": "groq", "model": "openai/gpt-oss-20b"},
    {"provider": "groq", "model": "openai/gpt-oss-120b"},
]

DEFAULT_HYBRID_CASCADE = GROQ_FIRST_CASCADE


def get_client() -> Any:
    """Initializes and returns the standardized GenAI Client instance."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable is missing.")
    if genai is None:
        raise ImportError("google-genai package is not installed.")
    return genai.Client(api_key=api_key)


def get_groq_client() -> Any:
    """Initializes and returns the Groq client instance if key is available."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY environment variable is missing.")
    if Groq is None:
        raise ImportError("groq package is not installed.")
    return Groq(api_key=api_key)


def _infer_caller_task() -> str:
    try:
        for frame_info in inspect.stack()[2:8]:
            stem = Path(frame_info.filename).stem
            if stem and stem not in ("config", "llm_router"):
                return f"legacy:{stem}"
    except Exception:
        pass
    return "legacy:config_fallback"


def _normalize_tier(tier: dict[str, Any] | str) -> tuple[str, str]:
    if isinstance(tier, dict):
        return str(tier.get("provider", "")).lower(), str(tier.get("model", ""))
    model_name = str(tier)
    lowered = model_name.lower()
    if any(tok in lowered for tok in ("llama", "mixtral", "gpt-oss", "qwen", "deepseek", "gemma2-9b")):
        return "groq", model_name
    return "gemini", model_name


def call_with_fallback(
    gemini_api_func_builder: Callable[[str], Callable[[], Any]] | None,
    groq_api_func_builder: Callable[[str], Callable[[], Any]] | None = None,
    model_chain: list[dict[str, Any]] | list[str] = DEFAULT_HYBRID_CASCADE,
    max_retries_per_model: int = 3,
    initial_delay: float = 2.0,
    backoff_factor: float = 2.0,
) -> Any:
    """
    Executes an API call cascading across providers and models with exponential backoff
    and jittered retry logic, logging all telemetry into data/ledgers/llm_telemetry.json.
    """
    task_name = _infer_caller_task()
    previous_provider: str | None = None

    for tier in model_chain:
        provider, model = _normalize_tier(tier)

        if provider == "gemini":
            if gemini_api_func_builder is None:
                continue
            if not os.getenv("GEMINI_API_KEY"):
                print(f"[Skipping Gemini Tier {model}] GEMINI_API_KEY environment variable not found.")
                continue
            api_func = gemini_api_func_builder(model)
        elif provider == "groq":
            if groq_api_func_builder is None:
                continue
            if not os.getenv("GROQ_API_KEY"):
                print(f"[Skipping Groq Tier {model}] GROQ_API_KEY environment variable not found.")
                continue
            api_func = groq_api_func_builder(model)
        else:
            continue

        delay = float(initial_delay)
        for attempt in range(1, max(1, int(max_retries_per_model)) + 1):
            started = time.perf_counter()
            try:
                print(f"[{provider.upper()}] Requesting generation using model: {model} (Attempt {attempt})")
                result = api_func()
                latency_ms = int((time.perf_counter() - started) * 1000)
                record_telemetry(
                    task_name=task_name,
                    provider=provider,
                    model=model,
                    status="success",
                    latency_ms=latency_ms,
                    fallback_from=previous_provider,
                )
                return result
            except Exception as e:
                latency_ms = int((time.perf_counter() - started) * 1000)
                err_str = str(e).lower()
                is_rate_limit = any(term in err_str for term in ("429", "resource_exhausted", "quota", "rate limit"))
                is_server_error = any(code in err_str for code in ("500", "502", "503", "504", "unavailable", "internal"))

                record_telemetry(
                    task_name=task_name,
                    provider=provider,
                    model=model,
                    status="error",
                    latency_ms=latency_ms,
                    fallback_from=previous_provider,
                    error_detail=f"attempt {attempt}: {e}",
                )

                if is_rate_limit or is_server_error:
                    if attempt < max_retries_per_model:
                        jittered_delay = delay * (0.8 + random.random() * 0.4)
                        print(f"[{provider.upper()}:{model}][Spike/RateLimit] Retrying in {jittered_delay:.2f}s...")
                        time.sleep(jittered_delay)
                        delay *= backoff_factor
                    else:
                        print(f"[{provider.upper()}:{model}] Retries exhausted. Cascading to next fallback tier...")
                else:
                    print(f"[!] Unhandled API error on {provider.upper()}:{model}: {e}")
                    raise e

        previous_provider = provider

    raise RuntimeError("All multi-provider fallbacks exhausted in cascade.")


__all__ = [
    "APIError",
    "GROQ_FIRST_CASCADE",
    "GEMINI_FIRST_CASCADE",
    "DEFAULT_HYBRID_CASCADE",
    "get_client",
    "get_groq_client",
    "call_with_fallback",
    "route_llm_call",
]
