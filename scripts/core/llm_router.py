#!/usr/bin/env python3
"""Unified 3-tier Multi-LLM Router with AEDT daily telemetry & free-tier safety guards.

Tiers:
  - Tier 1 (Primary): Google Gemini (GEMINI_API_KEY) — synthesis & scoring
  - Tier 2 (High-Throughput): Groq (GROQ_API_KEY) — fast extraction & classification
  - Tier 3 (Deep Reasoning Fallback): OpenRouter (OPENROUTER_API_KEY, openrouter/free,
    max_tokens >= 300, hard 20 RPD safety guard in data/ledgers/llm_telemetry.json)
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    from google import genai
    from google.genai import types as genai_types
except ImportError:
    genai = None
    genai_types = None

try:
    from groq import Groq
except ImportError:
    Groq = None

AEDT = timezone(timedelta(hours=11))
PROJECT_ROOT = Path(__file__).resolve().parents[2]
TELEMETRY_PATH = PROJECT_ROOT / "data" / "ledgers" / "llm_telemetry.json"

OPENROUTER_DAILY_LIMIT = 20
OPENROUTER_HARD_CEILING = 50
OPENROUTER_MODEL = "openrouter/free"
OPENROUTER_MIN_MAX_TOKENS = 300
TELEMETRY_HISTORY_CAP = 200

DEFAULT_GEMINI_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-2.5-flash",
]
DEFAULT_GROQ_MODELS = [
    "openai/gpt-oss-20b",
    "openai/gpt-oss-120b",
    "llama-3.3-70b-versatile",
]

TIER_ORDERS: dict[str, list[str]] = {
    "gemini": ["gemini", "groq", "openrouter"],
    "groq": ["groq", "gemini", "openrouter"],
    "openrouter": ["openrouter", "gemini", "groq"],
}


def now_aedt() -> datetime:
    return datetime.now(AEDT)


def now_aedt_iso() -> str:
    return now_aedt().isoformat(timespec="seconds")


def today_aedt_str() -> str:
    return now_aedt().strftime("%Y-%m-%d")


def _empty_provider_stats() -> dict[str, int]:
    return {"calls": 0, "success": 0, "errors": 0}


def _empty_telemetry(date_str: str | None = None) -> dict[str, Any]:
    current_date = date_str or today_aedt_str()
    return {
        "schema_version": "1.0",
        "timezone": "AEDT (UTC+11)",
        "epistemic_tier": "VERIFIED_API",
        "updated_at_aedt": now_aedt_iso(),
        "current_date_aedt": current_date,
        "safety_guards": {
            "openrouter_daily_limit": OPENROUTER_DAILY_LIMIT,
            "openrouter_hard_ceiling": OPENROUTER_HARD_CEILING,
            "openrouter_min_max_tokens": OPENROUTER_MIN_MAX_TOKENS,
        },
        "daily_counts": {
            "gemini": _empty_provider_stats(),
            "groq": _empty_provider_stats(),
            "openrouter": _empty_provider_stats(),
        },
        "lifetime_counts": {
            "gemini": _empty_provider_stats(),
            "groq": _empty_provider_stats(),
            "openrouter": _empty_provider_stats(),
        },
        "daily_history": [],
        "recent_calls": [],
    }


def load_telemetry(path: Path = TELEMETRY_PATH) -> dict[str, Any]:
    today_str = today_aedt_str()
    if not path.exists():
        return _empty_telemetry(today_str)

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return _empty_telemetry(today_str)
    except (OSError, json.JSONDecodeError):
        return _empty_telemetry(today_str)

    state = _empty_telemetry(today_str)
    for bucket in ("daily_counts", "lifetime_counts"):
        if isinstance(raw.get(bucket), dict):
            for prov in ("gemini", "groq", "openrouter"):
                if isinstance(raw[bucket].get(prov), dict):
                    state[bucket][prov] = {
                        "calls": int(raw[bucket][prov].get("calls", 0) or 0),
                        "success": int(raw[bucket][prov].get("success", 0) or 0),
                        "errors": int(raw[bucket][prov].get("errors", 0) or 0),
                    }

    if isinstance(raw.get("daily_history"), list):
        state["daily_history"] = raw["daily_history"][-30:]
    if isinstance(raw.get("recent_calls"), list):
        state["recent_calls"] = raw["recent_calls"][-TELEMETRY_HISTORY_CAP:]

    prev_date = str(raw.get("current_date_aedt") or "").strip()
    if prev_date and prev_date != today_str:
        state["daily_history"].append(
            {
                "date_aedt": prev_date,
                "counts": state["daily_counts"],
            }
        )
        state["daily_history"] = state["daily_history"][-30:]
        state["daily_counts"] = _empty_telemetry(today_str)["daily_counts"]

    state["current_date_aedt"] = today_str
    state["updated_at_aedt"] = now_aedt_iso()
    return state


def save_telemetry(data: dict[str, Any], path: Path = TELEMETRY_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data["updated_at_aedt"] = now_aedt_iso()
    data["recent_calls"] = list(data.get("recent_calls", []))[-TELEMETRY_HISTORY_CAP:]
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def record_telemetry(
    *,
    task_name: str,
    provider: str,
    model: str,
    status: str,
    latency_ms: int,
    fallback_from: str | None = None,
    error_detail: str | None = None,
    path: Path = TELEMETRY_PATH,
) -> dict[str, Any]:
    state = load_telemetry(path)
    prov = provider if provider in state["daily_counts"] else "gemini"
    is_success = status == "success"

    for bucket in (state["daily_counts"], state["lifetime_counts"]):
        bucket[prov]["calls"] = int(bucket[prov].get("calls", 0)) + 1
        if is_success:
            bucket[prov]["success"] = int(bucket[prov].get("success", 0)) + 1
        else:
            bucket[prov]["errors"] = int(bucket[prov].get("errors", 0)) + 1

    entry: dict[str, Any] = {
        "timestamp_aedt": now_aedt_iso(),
        "task_name": task_name,
        "provider": prov,
        "model": model,
        "status": status,
        "latency_ms": max(0, int(latency_ms)),
        "epistemic_tier": "AI_HYPOTHESIS" if is_success else "VERIFIED_API",
    }
    if fallback_from:
        entry["fallback_from"] = fallback_from
    if error_detail:
        entry["error"] = error_detail[:240]

    state["recent_calls"].append(entry)
    state["recent_calls"] = state["recent_calls"][-TELEMETRY_HISTORY_CAP:]
    save_telemetry(state, path)
    return state


def openrouter_remaining_today(path: Path = TELEMETRY_PATH) -> int:
    state = load_telemetry(path)
    used = int(state.get("daily_counts", {}).get("openrouter", {}).get("calls", 0))
    return max(0, OPENROUTER_DAILY_LIMIT - used)


def parse_json_response(text: str) -> Any:
    """Parse JSON safely, stripping markdown code fences if a model wraps output."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"(\{.*\}|\[.*\])", cleaned, re.DOTALL)
        if match:
            return json.loads(match.group(1))
        raise


def _call_gemini(
    system_prompt: str,
    user_prompt: str,
    json_mode: bool,
    temperature: float,
    max_tokens: int,
) -> tuple[str, str]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")
    if genai is None:
        raise RuntimeError("google-genai package is not installed")

    client = genai.Client(api_key=api_key)
    last_err: Exception | None = None

    for model_name in DEFAULT_GEMINI_MODELS:
        try:
            config_kwargs: dict[str, Any] = {
                "temperature": temperature,
                "max_output_tokens": max_tokens,
            }
            if system_prompt.strip():
                config_kwargs["system_instruction"] = system_prompt.strip()
            if json_mode:
                config_kwargs["response_mime_type"] = "application/json"

            cfg = genai_types.GenerateContentConfig(**config_kwargs) if genai_types else None
            response = client.models.generate_content(
                model=model_name,
                contents=user_prompt,
                config=cfg,
            )
            text = (getattr(response, "text", None) or "").strip()
            if not text:
                raise RuntimeError(f"Empty response from Gemini model {model_name}")
            return text, model_name
        except Exception as exc:
            last_err = exc

    raise RuntimeError(f"Gemini tier exhausted: {last_err}")


def _call_groq(
    system_prompt: str,
    user_prompt: str,
    json_mode: bool,
    temperature: float,
    max_tokens: int,
) -> tuple[str, str]:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured")
    if Groq is None:
        raise RuntimeError("groq package is not installed")

    client = Groq(api_key=api_key)
    sys_msg = system_prompt.strip()
    usr_msg = user_prompt.strip()
    if json_mode and "json" not in (sys_msg + " " + usr_msg).lower():
        sys_msg = (sys_msg + "\nReturn valid JSON only.").strip()

    messages: list[dict[str, str]] = []
    if sys_msg:
        messages.append({"role": "system", "content": sys_msg})
    messages.append({"role": "user", "content": usr_msg})

    last_err: Exception | None = None
    for model_name in DEFAULT_GROQ_MODELS:
        try:
            kwargs: dict[str, Any] = {
                "model": model_name,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            resp = client.chat.completions.create(**kwargs)
            text = (resp.choices[0].message.content or "").strip()
            if not text:
                raise RuntimeError(f"Empty response from Groq model {model_name}")
            return text, model_name
        except Exception as exc:
            last_err = exc

    raise RuntimeError(f"Groq tier exhausted: {last_err}")


def _post_openrouter(payload: dict[str, Any], api_key: str) -> dict[str, Any]:
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub/",
            "X-Title": "Project Sovereign LLM Router",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _call_openrouter(
    system_prompt: str,
    user_prompt: str,
    json_mode: bool,
    temperature: float,
    max_tokens: int,
) -> tuple[str, str]:
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is not configured")
    if openrouter_remaining_today() <= 0:
        raise RuntimeError(
            f"OpenRouter daily safety guard reached ({OPENROUTER_DAILY_LIMIT} calls/day AEDT)"
        )

    effective_max_tokens = max(OPENROUTER_MIN_MAX_TOKENS, int(max_tokens))
    sys_msg = system_prompt.strip()
    if json_mode and "json" not in sys_msg.lower():
        sys_msg = (sys_msg + "\nRespond with strict, valid JSON only. No prose or markdown.").strip()

    messages: list[dict[str, str]] = []
    if sys_msg:
        messages.append({"role": "system", "content": sys_msg})
    messages.append({"role": "user", "content": user_prompt.strip()})

    payload: dict[str, Any] = {
        "model": OPENROUTER_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": effective_max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    try:
        body = _post_openrouter(payload, api_key)
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        # Some routed free models reject explicit response_format; retry once without it
        if json_mode and exc.code in (400, 422):
            payload.pop("response_format", None)
            try:
                body = _post_openrouter(payload, api_key)
            except urllib.error.HTTPError as exc2:
                err2 = exc2.read().decode("utf-8", errors="replace")
                raise RuntimeError(f"OpenRouter HTTP {exc2.code}: {err2[:200]}") from exc2
        else:
            raise RuntimeError(f"OpenRouter HTTP {exc.code}: {err_body[:200]}") from exc
    except Exception as exc:
        raise RuntimeError(f"OpenRouter request error: {exc}") from exc

    choices = body.get("choices") or []
    if not choices:
        raise RuntimeError(f"OpenRouter returned no choices: {body}")
    content = (choices[0].get("message", {}).get("content") or "").strip()
    if not content:
        raise RuntimeError("OpenRouter returned empty content")
    resolved_model = str(body.get("model") or OPENROUTER_MODEL)
    return content, resolved_model


def route_llm_call(
    task_name: str,
    system_prompt: str,
    user_prompt: str,
    preferred_tier: str = "gemini",
    json_mode: bool = False,
    temperature: float = 0.2,
    max_tokens: int = 1600,
) -> dict[str, Any]:
    tier_key = (preferred_tier or "gemini").strip().lower()
    order = TIER_ORDERS.get(tier_key, TIER_ORDERS["gemini"])

    dispatch = {
        "gemini": _call_gemini,
        "groq": _call_groq,
        "openrouter": _call_openrouter,
    }

    errors: list[str] = []
    previous_provider: str | None = None

    for provider in order:
        fn = dispatch[provider]
        started = time.perf_counter()
        try:
            text, model_used = fn(system_prompt, user_prompt, json_mode, temperature, max_tokens)
            latency_ms = int((time.perf_counter() - started) * 1000)
            record_telemetry(
                task_name=task_name,
                provider=provider,
                model=model_used,
                status="success",
                latency_ms=latency_ms,
                fallback_from=previous_provider,
            )
            return {
                "text": text,
                "provider": provider,
                "model": model_used,
                "latency_ms": latency_ms,
                "epistemic_tier": "AI_HYPOTHESIS",
            }
        except Exception as exc:
            latency_ms = int((time.perf_counter() - started) * 1000)
            err_msg = str(exc)
            errors.append(f"{provider}: {err_msg}")
            record_telemetry(
                task_name=task_name,
                provider=provider,
                model=OPENROUTER_MODEL if provider == "openrouter" else provider,
                status="error",
                latency_ms=latency_ms,
                fallback_from=previous_provider,
                error_detail=err_msg,
            )
            previous_provider = provider

    raise RuntimeError(f"All LLM router tiers failed for '{task_name}': " + " | ".join(errors))


if __name__ == "__main__":
    summary = load_telemetry()
    print(
        json.dumps(
            {
                "date_aedt": summary["current_date_aedt"],
                "daily_counts": summary["daily_counts"],
                "openrouter_remaining_today": openrouter_remaining_today(),
            },
            indent=2,
        )
    )
