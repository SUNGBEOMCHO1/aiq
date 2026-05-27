"""Runtime metrics hook for AIQ benchmark probes.

Enable with:
  PYTHONPATH=frontends/benchmarks/deepresearch_bench/scripts/aiq_metrics_probe
  AIQ_METRICS_JSONL=/tmp/aiq_metrics.jsonl

The hook writes redacted timing, HTTP, and LangChain OpenAI token events.
"""

from __future__ import annotations

import atexit
import asyncio
import json
import os
import threading
import time
import traceback
from functools import wraps
from urllib.parse import urlsplit

_METRICS_PATH = os.environ.get("AIQ_METRICS_JSONL") or os.environ.get("AIQ_METRICS_PATH")
_LOCK = threading.Lock()
_SEQ = 0
_PROCESS_START = time.perf_counter()


def _emit(event_type: str, **payload):
    if not _METRICS_PATH:
        return
    global _SEQ
    with _LOCK:
        _SEQ += 1
        event = {
            "seq": _SEQ,
            "type": event_type,
            "pid": os.getpid(),
            "time_unix": time.time(),
            **payload,
        }
        os.makedirs(os.path.dirname(_METRICS_PATH) or ".", exist_ok=True)
        with open(_METRICS_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=True, default=str) + "\n")


def _safe_patch(name: str, fn):
    try:
        fn()
        _emit("patch", name=name, ok=True)
    except Exception as exc:  # pragma: no cover - diagnostic hook
        _emit("patch", name=name, ok=False, error=repr(exc), traceback=traceback.format_exc())


def _redacted_url(raw_url) -> str:
    try:
        parsed = urlsplit(str(raw_url))
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    except Exception:
        return "<unparseable>"


def _provider_for_url(raw_url) -> str:
    host = urlsplit(str(raw_url)).netloc.lower()
    if "openai.com" in host:
        return "openai"
    if "generativelanguage.googleapis.com" in host or "aiplatform.googleapis.com" in host:
        return "gemini"
    if "serper.dev" in host:
        return "serper"
    if "tavily" in host:
        return "tavily"
    if "you.com" in host:
        return "you.com"
    return host or "unknown"


def _is_search_provider(provider: str) -> bool:
    return provider in {"serper", "tavily", "you.com"}


def _payload_size(kwargs: dict) -> int | None:
    try:
        if "json" in kwargs and kwargs["json"] is not None:
            return len(json.dumps(kwargs["json"], ensure_ascii=True))
        if "data" in kwargs and kwargs["data"] is not None:
            data = kwargs["data"]
            return len(data if isinstance(data, (bytes, bytearray)) else str(data).encode())
    except Exception:
        return None
    return None


def _normalise_usage(candidate: dict) -> dict:
    input_tokens = (
        candidate.get("input_tokens")
        or candidate.get("prompt_tokens")
        or candidate.get("prompt")
        or 0
    )
    output_tokens = (
        candidate.get("output_tokens")
        or candidate.get("completion_tokens")
        or candidate.get("completion")
        or 0
    )
    total_tokens = candidate.get("total_tokens") or candidate.get("total") or 0

    input_details = candidate.get("input_token_details") or candidate.get("prompt_tokens_details") or {}
    output_details = candidate.get("output_token_details") or candidate.get("completion_tokens_details") or {}
    cached_input_tokens = (
        input_details.get("cache_read")
        or input_details.get("cached_tokens")
        or candidate.get("cached_tokens")
        or 0
    )
    reasoning_tokens = (
        output_details.get("reasoning")
        or output_details.get("reasoning_tokens")
        or candidate.get("reasoning_tokens")
        or 0
    )

    return {
        "input_tokens": int(input_tokens or 0),
        "output_tokens": int(output_tokens or 0),
        "total_tokens": int(total_tokens or (input_tokens or 0) + (output_tokens or 0)),
        "cached_input_tokens": int(cached_input_tokens or 0),
        "reasoning_tokens": int(reasoning_tokens or 0),
    }


def _usage_from_result(result) -> dict:
    candidates: list[dict] = []

    def add(value):
        if isinstance(value, dict):
            if any(k in value for k in ("input_tokens", "prompt_tokens", "output_tokens", "completion_tokens", "total_tokens")):
                candidates.append(value)
            for nested_key in ("token_usage", "usage", "usage_metadata"):
                if isinstance(value.get(nested_key), dict):
                    add(value[nested_key])

    add(getattr(result, "llm_output", None) or {})
    for generation_group in getattr(result, "generations", []) or []:
        if isinstance(generation_group, (list, tuple)):
            generations = generation_group
        else:
            generations = [generation_group]
        for generation in generations:
            add(getattr(generation, "generation_info", None) or {})
            message = getattr(generation, "message", None)
            if message is not None:
                add(getattr(message, "response_metadata", None) or {})
                add(getattr(message, "usage_metadata", None) or {})

    if not candidates:
        return {}
    normalised = [_normalise_usage(candidate) for candidate in candidates]
    return max(normalised, key=lambda item: item.get("total_tokens", 0))


def _usage_from_litellm_response(response) -> dict:
    if response is None:
        return {}

    usage = getattr(response, "usage", None)
    if usage is None and isinstance(response, dict):
        usage = response.get("usage")
    if usage is None:
        return {}

    if hasattr(usage, "model_dump"):
        usage = usage.model_dump()
    elif hasattr(usage, "dict"):
        usage = usage.dict()
    elif not isinstance(usage, dict):
        usage = getattr(usage, "__dict__", {})

    return _normalise_usage(usage if isinstance(usage, dict) else {})


def _patch_langchain_openai():
    from langchain_openai.chat_models.base import ChatOpenAI

    if hasattr(ChatOpenAI, "_aiq_metrics_patched"):
        return

    if hasattr(ChatOpenAI, "_generate"):
        original_generate = ChatOpenAI._generate

        @wraps(original_generate)
        def wrapped_generate(self, *args, **kwargs):
            start = time.perf_counter()
            error = None
            result = None
            try:
                result = original_generate(self, *args, **kwargs)
                return result
            except Exception as exc:
                error = repr(exc)
                raise
            finally:
                _emit(
                    "llm_call",
                    mode="sync",
                    model=getattr(self, "model_name", None) or getattr(self, "model", None),
                    duration_s=time.perf_counter() - start,
                    start_monotonic=start,
                    end_monotonic=time.perf_counter(),
                    usage=_usage_from_result(result) if result is not None else {},
                    error=error,
                )

        ChatOpenAI._generate = wrapped_generate

    if hasattr(ChatOpenAI, "_agenerate"):
        original_agenerate = ChatOpenAI._agenerate

        @wraps(original_agenerate)
        async def wrapped_agenerate(self, *args, **kwargs):
            start = time.perf_counter()
            error = None
            result = None
            try:
                result = await original_agenerate(self, *args, **kwargs)
                return result
            except Exception as exc:
                error = repr(exc)
                raise
            finally:
                _emit(
                    "llm_call",
                    mode="async",
                    model=getattr(self, "model_name", None) or getattr(self, "model", None),
                    duration_s=time.perf_counter() - start,
                    start_monotonic=start,
                    end_monotonic=time.perf_counter(),
                    usage=_usage_from_result(result) if result is not None else {},
                    error=error,
                )

        ChatOpenAI._agenerate = wrapped_agenerate

    ChatOpenAI._aiq_metrics_patched = True


def _patch_litellm():
    import litellm

    if hasattr(litellm, "_aiq_metrics_patched"):
        return

    original_completion = litellm.completion
    original_acompletion = litellm.acompletion

    @wraps(original_completion)
    def wrapped_completion(*args, **kwargs):
        start = time.perf_counter()
        error = None
        response = None
        try:
            response = original_completion(*args, **kwargs)
            return response
        except Exception as exc:
            error = repr(exc)
            raise
        finally:
            end = time.perf_counter()
            model = kwargs.get("model") or (args[0] if args else None)
            _emit(
                "llm_call",
                provider="litellm",
                mode="sync",
                model=model,
                duration_s=end - start,
                start_monotonic=start,
                end_monotonic=end,
                usage=_usage_from_litellm_response(response),
                error=error,
            )

    @wraps(original_acompletion)
    async def wrapped_acompletion(*args, **kwargs):
        start = time.perf_counter()
        error = None
        response = None
        try:
            response = await original_acompletion(*args, **kwargs)
            return response
        except Exception as exc:
            error = repr(exc)
            raise
        finally:
            end = time.perf_counter()
            model = kwargs.get("model") or (args[0] if args else None)
            _emit(
                "llm_call",
                provider="litellm",
                mode="async",
                model=model,
                duration_s=end - start,
                start_monotonic=start,
                end_monotonic=end,
                usage=_usage_from_litellm_response(response),
                error=error,
            )

    litellm.completion = wrapped_completion
    litellm.acompletion = wrapped_acompletion
    litellm._aiq_metrics_patched = True


def _patch_gemini_thought_signatures():
    """Preserve Gemini thoughtSignature fields through LiteLLM's OpenAI bridge."""
    from langchain_core.messages import AIMessage
    import langchain_litellm.chat_models.litellm as lc_litellm
    from litellm.llms.vertex_ai.gemini import transformation as gemini_transform
    from litellm.litellm_core_utils.prompt_templates import factory as prompt_factory
    from litellm.llms.vertex_ai.gemini.vertex_and_google_ai_studio_gemini import VertexGeminiConfig

    if not hasattr(lc_litellm, "_aiq_original_convert_message_to_dict"):
        lc_litellm._aiq_original_convert_message_to_dict = lc_litellm._convert_message_to_dict
        original_convert_message_to_dict = lc_litellm._convert_message_to_dict

        @wraps(original_convert_message_to_dict)
        def convert_message_to_dict_with_raw_tool_calls(message):
            message_dict = original_convert_message_to_dict(message)
            if isinstance(message, AIMessage):
                raw_tool_calls = (message.additional_kwargs or {}).get("tool_calls")
                if isinstance(raw_tool_calls, list) and raw_tool_calls:
                    message_dict["tool_calls"] = raw_tool_calls
            return message_dict

        lc_litellm._convert_message_to_dict = convert_message_to_dict_with_raw_tool_calls

    if not hasattr(prompt_factory, "_aiq_original_convert_to_gemini_tool_call_invoke"):
        prompt_factory._aiq_original_convert_to_gemini_tool_call_invoke = (
            prompt_factory.convert_to_gemini_tool_call_invoke
        )
        original_tool_call_invoke = prompt_factory.convert_to_gemini_tool_call_invoke

        @wraps(original_tool_call_invoke)
        def convert_to_gemini_tool_call_invoke_with_signatures(message):
            parts = original_tool_call_invoke(message)
            tool_calls = message.get("tool_calls") or []
            for tool_call, part in zip(tool_calls, parts):
                if not isinstance(tool_call, dict) or not isinstance(part, dict):
                    continue
                signature = (
                    tool_call.get("thoughtSignature")
                    or tool_call.get("thought_signature")
                    or (tool_call.get("function") or {}).get("thoughtSignature")
                    or (tool_call.get("function") or {}).get("thought_signature")
                )
                if signature:
                    part["thoughtSignature"] = signature
            return parts

        prompt_factory.convert_to_gemini_tool_call_invoke = convert_to_gemini_tool_call_invoke_with_signatures
        gemini_transform.convert_to_gemini_tool_call_invoke = convert_to_gemini_tool_call_invoke_with_signatures

    if not hasattr(VertexGeminiConfig, "_aiq_original_transform_parts"):
        VertexGeminiConfig._aiq_original_transform_parts = VertexGeminiConfig._transform_parts
        original_transform_parts = VertexGeminiConfig._transform_parts

        @staticmethod
        @wraps(original_transform_parts)
        def transform_parts_with_signatures(parts, cumulative_tool_call_idx, is_function_call):
            function, tools, next_idx = original_transform_parts(parts, cumulative_tool_call_idx, is_function_call)
            function_parts = [part for part in parts if isinstance(part, dict) and "functionCall" in part]

            if function is not None and function_parts:
                signature = function_parts[0].get("thoughtSignature") or function_parts[0].get("thought_signature")
                if signature:
                    function["thoughtSignature"] = signature

            if tools:
                for part, tool_call in zip(function_parts, tools):
                    signature = part.get("thoughtSignature") or part.get("thought_signature")
                    if signature:
                        tool_call["thoughtSignature"] = signature

            return function, tools, next_idx

        VertexGeminiConfig._transform_parts = transform_parts_with_signatures


def _patch_requests():
    import requests

    if hasattr(requests.sessions.Session, "_aiq_metrics_patched"):
        return

    original = requests.sessions.Session.request

    @wraps(original)
    def wrapped(self, method, url, **kwargs):
        start = time.perf_counter()
        provider = _provider_for_url(url)
        status = None
        error = None
        try:
            response = original(self, method, url, **kwargs)
            status = getattr(response, "status_code", None)
            return response
        except Exception as exc:
            error = repr(exc)
            raise
        finally:
            end = time.perf_counter()
            _emit(
                "http_call",
                library="requests",
                provider=provider,
                is_search=_is_search_provider(provider),
                method=str(method).upper(),
                url=_redacted_url(url),
                status=status,
                request_bytes=_payload_size(kwargs),
                duration_s=end - start,
                start_monotonic=start,
                end_monotonic=end,
                error=error,
            )

    requests.sessions.Session.request = wrapped
    requests.sessions.Session._aiq_metrics_patched = True


def _patch_httpx():
    import httpx

    def patch_client(cls, mode):
        if hasattr(cls, "_aiq_metrics_patched"):
            return
        original = cls.request

        if asyncio.iscoroutinefunction(original):

            @wraps(original)
            async def wrapped(self, method, url, **kwargs):
                start = time.perf_counter()
                provider = _provider_for_url(url)
                status = None
                error = None
                try:
                    response = await original(self, method, url, **kwargs)
                    status = getattr(response, "status_code", None)
                    return response
                except Exception as exc:
                    error = repr(exc)
                    raise
                finally:
                    end = time.perf_counter()
                    _emit(
                        "http_call",
                        library=f"httpx.{mode}",
                        provider=provider,
                        is_search=_is_search_provider(provider),
                        method=str(method).upper(),
                        url=_redacted_url(url),
                        status=status,
                        request_bytes=_payload_size(kwargs),
                        duration_s=end - start,
                        start_monotonic=start,
                        end_monotonic=end,
                        error=error,
                    )

        else:

            @wraps(original)
            def wrapped(self, method, url, **kwargs):
                start = time.perf_counter()
                provider = _provider_for_url(url)
                status = None
                error = None
                try:
                    response = original(self, method, url, **kwargs)
                    status = getattr(response, "status_code", None)
                    return response
                except Exception as exc:
                    error = repr(exc)
                    raise
                finally:
                    end = time.perf_counter()
                    _emit(
                        "http_call",
                        library=f"httpx.{mode}",
                        provider=provider,
                        is_search=_is_search_provider(provider),
                        method=str(method).upper(),
                        url=_redacted_url(url),
                        status=status,
                        request_bytes=_payload_size(kwargs),
                        duration_s=end - start,
                        start_monotonic=start,
                        end_monotonic=end,
                        error=error,
                    )

        cls.request = wrapped
        cls._aiq_metrics_patched = True

    patch_client(httpx.Client, "sync")
    patch_client(httpx.AsyncClient, "async")


def _patch_aiohttp():
    import aiohttp

    if hasattr(aiohttp.ClientSession, "_aiq_metrics_patched"):
        return

    original = aiohttp.ClientSession._request

    @wraps(original)
    async def wrapped(self, method, url, **kwargs):
        start = time.perf_counter()
        provider = _provider_for_url(url)
        status = None
        error = None
        try:
            response = await original(self, method, url, **kwargs)
            status = getattr(response, "status", None)
            return response
        except Exception as exc:
            error = repr(exc)
            raise
        finally:
            end = time.perf_counter()
            _emit(
                "http_call",
                library="aiohttp",
                provider=provider,
                is_search=_is_search_provider(provider),
                method=str(method).upper(),
                url=_redacted_url(url),
                status=status,
                request_bytes=_payload_size(kwargs),
                duration_s=end - start,
                start_monotonic=start,
                end_monotonic=end,
                error=error,
            )

    aiohttp.ClientSession._request = wrapped
    aiohttp.ClientSession._aiq_metrics_patched = True


def _finish():
    _emit("process_end", duration_s=time.perf_counter() - _PROCESS_START)


if _METRICS_PATH:
    _emit("process_start", cwd=os.getcwd())
    _safe_patch("gemini_thought_signatures", _patch_gemini_thought_signatures)
    _safe_patch("langchain_openai", _patch_langchain_openai)
    _safe_patch("litellm", _patch_litellm)
    _safe_patch("requests", _patch_requests)
    _safe_patch("httpx", _patch_httpx)
    _safe_patch("aiohttp", _patch_aiohttp)
    atexit.register(_finish)
