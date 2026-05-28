# SPDX-FileCopyrightText: Copyright (c) 2025-2026, NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from __future__ import annotations

import logging
import os
import re
import time
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult

logger = logging.getLogger(__name__)

TRACE_SUPPRESSED_LOGGERS = (
    "httpx",
    "httpcore",
    "LiteLLM",
    "litellm",
    "openai",
    "google_genai",
    "google.generativeai",
)
SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_-]{12,}"),
    re.compile(r"tvly-[A-Za-z0-9_-]{12,}"),
    re.compile(r"AIza[A-Za-z0-9_-]{12,}"),
    re.compile(r"nvapi-[A-Za-z0-9_-]{12,}"),
    re.compile(r"jina_[A-Za-z0-9_-]{12,}"),
    re.compile(r"ydc-sk-[A-Za-z0-9_-]{12,}"),
    re.compile(r"(key=)[^\s\"'&]+"),
)


YELLOW = "\033[33m"
CYAN = "\033[36m"
GREEN = "\033[32m"
MAGENTA = "\033[35m"
RED = "\033[31m"
RESET = "\033[39m"
BOLD = "\033[1m"
DIM = "\033[2m"
RESET_ALL = "\033[0m"


def is_verbose_enabled() -> bool:
    return os.environ.get("AIQ_VERBOSE", "").lower() in ("1", "true", "yes")


def suppress_trace_noise() -> None:
    """Keep verbose AIQ traces useful without emitting provider request URLs."""
    for logger_name in TRACE_SUPPRESSED_LOGGERS:
        logging.getLogger(logger_name).setLevel(logging.WARNING)


class ResearchLogger:
    """Colored logging utilities for research agents."""

    def __init__(self, logger_instance: logging.Logger, verbose: bool | None = None):
        self.logger = logger_instance
        self.verbose = verbose if verbose is not None else is_verbose_enabled()

    def section(self, label: str, message: str, *args):
        self.logger.info(f"{BOLD}[{label}]{RESET_ALL} {message}", *args)

    def success(self, label: str, message: str, *args):
        self.logger.info(f"{GREEN}[{label}]{RESET} {message}", *args)

    def info(self, label: str, message: str, *args):
        self.logger.info(f"{CYAN}[{label}]{RESET} {message}", *args)

    def detail(self, message: str, *args):
        if self.verbose:
            self.logger.info(f"{DIM}  {message}{RESET_ALL}", *args)

    def item(self, label: str, message: str, *args):
        self.logger.info(f"{MAGENTA}[{label}]{RESET} {message}", *args)

    def result(self, label: str, message: str, *args):
        self.logger.info(f"{GREEN}[{label}]{RESET} {message}", *args)

    def warning(self, label: str, message: str, *args):
        self.logger.warning(f"{YELLOW}[{label}]{RESET} {message}", *args)

    def error(self, label: str, message: str, *args):
        self.logger.error(f"{RED}[{label}]{RESET} {message}", *args)

    def skip(self, label: str, message: str, *args):
        self.logger.info(f"{DIM}[{label}]{RESET_ALL} {message}", *args)

    def query(self, query_id: str, query_text: str):
        self.logger.info(f"{MAGENTA}[Query]{RESET} {query_id}")
        if self.verbose:
            self.logger.info(f"{YELLOW}  Query: {query_text}{RESET}")

    def tool_call(self, tool_name: str, input_preview: str | None = None):
        self.logger.info(f"{GREEN}[Tool Call]{RESET} {tool_name}")
        if self.verbose and input_preview:
            self.logger.info(f"{DIM}  Input: {input_preview[:200]}{RESET_ALL}")

    def tool_result(self, tool_name: str, result_preview: str | None = None, chars: int | None = None):
        msg = f"{tool_name}: {chars} chars" if chars is not None else tool_name
        self.logger.info(f"{GREEN}[Tool Result]{RESET} {msg}")
        if self.verbose and result_preview:
            self.logger.debug(f"{DIM}  Result: {result_preview[:300]}{RESET_ALL}")

    def relevancy(self, relevant: int, total: int, reasoning: str | None = None):
        self.logger.info(f"{CYAN}[Relevancy]{RESET} {relevant}/{total} relevant")
        if self.verbose and reasoning:
            self.logger.info(f"{DIM}  Reasoning: {reasoning}{RESET_ALL}")

    def relevant_item(self, title: str, url: str | None = None):
        if self.verbose:
            self.logger.info(f"{GREEN}    [Relevant]{RESET} {title}")
            if url:
                self.logger.info(f"{DIM}      URL: {url}{RESET_ALL}")

    def banner(self, agent_name: str, query: str, **kwargs):
        self.logger.info("=" * 80)
        self.logger.info(f"{BOLD}[{agent_name}]{RESET_ALL} Starting research")
        self.logger.info(f"{YELLOW}Query:{RESET} {query[:100]}...")
        for key, value in kwargs.items():
            self.logger.info(f"{DIM}{key}: {value}{RESET_ALL}")
        self.logger.info("=" * 80)


class VerboseTraceCallback(BaseCallbackHandler):
    """Callback handler that logs detailed agent traces with live output."""

    def __init__(self, log_reasoning: bool = True, max_chars: int = 5000):
        suppress_trace_noise()
        self.log_reasoning = log_reasoning
        self.max_chars = max_chars
        self.current_input: str | None = None
        self.active_chains: dict[Any, str] = {}
        self.active_llms: dict[Any, float] = {}
        self.active_tools: dict[Any, tuple[float, str, str | None]] = {}
        self.depth = 0

    def _get_indent(self) -> str:
        return "  " * self.depth

    def _preview(self, value: Any, limit: int | None = None) -> str:
        max_chars = self.max_chars if limit is None else limit
        text = value if isinstance(value, str) else str(value)
        text = text.replace("\r", "\\r").replace("\n", "\\n")
        for pattern in SECRET_PATTERNS:
            text = pattern.sub(r"\1[REDACTED]" if pattern.pattern.startswith("(key=") else "[REDACTED]", text)
        if len(text) > max_chars:
            return f"{text[:max_chars]}... [truncated, {len(text)} total chars]"
        return text

    @staticmethod
    def _short_run_id(run_id: Any) -> str | None:
        if run_id is None:
            return None
        return str(run_id)[:8]

    @staticmethod
    def _elapsed_ms(start_time: float | None) -> int | None:
        if start_time is None:
            return None
        return round((time.perf_counter() - start_time) * 1000)

    @staticmethod
    def _format_fields(**fields: Any) -> str:
        parts = []
        for key, value in fields.items():
            if value is None:
                continue
            parts.append(f"{key}={value}")
        return " ".join(parts)

    @staticmethod
    def _usage_from_mapping(value: Any) -> dict[str, Any] | None:
        if not isinstance(value, dict):
            return None
        usage = value.get("token_usage") or value.get("usage_metadata") or value.get("usage")
        if isinstance(usage, dict):
            return usage
        if any(key in value for key in ("prompt_tokens", "input_tokens", "completion_tokens", "output_tokens")):
            return value
        return None

    def _format_token_usage(self, *sources: Any) -> str | None:
        usage = None
        for source in sources:
            usage = self._usage_from_mapping(source)
            if usage is None:
                usage = self._usage_from_mapping(getattr(source, "response_metadata", None))
            if usage is None:
                usage = self._usage_from_mapping(getattr(source, "usage_metadata", None))
            if usage is not None:
                break

        if usage is None:
            return None

        prompt = usage.get("prompt_tokens", usage.get("input_tokens"))
        completion = usage.get("completion_tokens", usage.get("output_tokens"))
        total = usage.get("total_tokens")
        return self._format_fields(prompt_tokens=prompt, completion_tokens=completion, total_tokens=total)

    @staticmethod
    def _finish_reason_from_generation(generation: Any, message: Any | None) -> str | None:
        info = getattr(generation, "generation_info", None)
        if isinstance(info, dict):
            reason = info.get("finish_reason") or info.get("stop_reason")
            if reason:
                return str(reason)
        metadata = getattr(message, "response_metadata", None)
        if isinstance(metadata, dict):
            reason = metadata.get("finish_reason") or metadata.get("stop_reason")
            if reason:
                return str(reason)
        return None

    def _log_model_start(self, serialized: dict | None, prompts: list[str], **kwargs) -> None:
        run_id = kwargs.get("run_id")
        if run_id:
            self.active_llms[run_id] = time.perf_counter()

        if serialized:
            model_name = serialized.get("name") or (
                serialized.get("id", ["LLM"])[-1] if serialized.get("id") else "LLM"
            )
        else:
            model_name = kwargs.get("name", "LLM")

        print(flush=True)
        logger.info(
            "%s[model.request]%s %s",
            BOLD,
            RESET_ALL,
            self._format_fields(model=model_name, run_id=self._short_run_id(run_id), messages=len(prompts)),
        )
        for index, prompt in enumerate(prompts, start=1):
            logger.info(
                "%s[model.input]%s %s preview=%s",
                YELLOW,
                RESET,
                self._format_fields(run_id=self._short_run_id(run_id), index=index, chars=len(prompt)),
                self._preview(prompt, 800),
            )
        if self.current_input and not prompts:
            logger.info(
                "%s[model.input]%s %s preview=%s",
                YELLOW,
                RESET,
                self._format_fields(run_id=self._short_run_id(run_id), chars=len(self.current_input)),
                self._preview(self.current_input, 800),
            )

    def on_chain_start(self, serialized: dict | None, inputs: dict, **kwargs) -> None:
        run_id = kwargs.get("run_id")

        if serialized:
            chain_name = serialized.get("name") or (
                serialized.get("id", ["unknown"])[-1] if serialized.get("id") else "chain"
            )
        else:
            chain_name = kwargs.get("name", "chain")

        if run_id:
            self.active_chains[run_id] = chain_name
            self.depth += 1

        if inputs and "messages" in inputs:
            messages = inputs["messages"]
            if messages and hasattr(messages[-1], "content"):
                self.current_input = messages[-1].content

        if "subagent" in chain_name.lower() or "agent" in chain_name.lower():
            logger.info("%s%s[Chain Start] %s%s", self._get_indent(), CYAN, chain_name, RESET)

    def on_chain_end(self, outputs: dict, **kwargs) -> None:
        run_id = kwargs.get("run_id")
        if run_id and run_id in self.active_chains:
            chain_name = self.active_chains.pop(run_id)
            if "subagent" in chain_name.lower() or "agent" in chain_name.lower():
                logger.info("%s%s[Chain End] %s%s", self._get_indent(), CYAN, chain_name, RESET)
            self.depth = max(0, self.depth - 1)

    def on_llm_start(self, serialized: dict | None, prompts: list[str], **kwargs) -> None:
        self._log_model_start(serialized, prompts, **kwargs)

    def on_chat_model_start(self, serialized: dict | None, messages: list[list[Any]], **kwargs) -> None:
        prompts: list[str] = []
        for batch in messages:
            parts = []
            for message in batch:
                role = getattr(message, "type", getattr(message, "role", "message"))
                content = getattr(message, "content", message)
                parts.append(f"{role}: {content}")
            prompts.append("\n".join(parts))
        self._log_model_start(serialized, prompts, **kwargs)

    def on_llm_end(self, response: LLMResult, **kwargs) -> None:
        run_id = kwargs.get("run_id")
        elapsed_ms = self._elapsed_ms(self.active_llms.pop(run_id, None))
        if not response.generations or not response.generations[0]:
            logger.info(
                "%s[model.response]%s %s",
                CYAN,
                RESET,
                self._format_fields(run_id=self._short_run_id(run_id), elapsed_ms=elapsed_ms, generations=0),
            )
            return

        generation = response.generations[0][0]
        message = generation.message if hasattr(generation, "message") else None
        token_usage = self._format_token_usage(getattr(response, "llm_output", None), message)
        tool_calls = len(getattr(message, "tool_calls", None) or []) if message is not None else 0
        finish_reason = self._finish_reason_from_generation(generation, message)
        logger.info(
            "%s[model.response]%s %s",
            CYAN,
            RESET,
            self._format_fields(
                run_id=self._short_run_id(run_id),
                elapsed_ms=elapsed_ms,
                tool_calls=tool_calls,
                finish_reason=finish_reason,
                tokens=token_usage,
            ),
        )

        if message:
            self._log_message_details(message)
        else:
            text = generation.text if hasattr(generation, "text") else str(generation)
            logger.info("%s[model.text]%s preview=%s", CYAN, RESET, self._preview(text))

        print(flush=True)

    def _log_message_details(self, message: Any) -> None:
        reasoning_content = None
        if hasattr(message, "additional_kwargs"):
            reasoning_content = message.additional_kwargs.get("reasoning_content")

        if reasoning_content and self.log_reasoning:
            logger.info(
                "%s[model.thinking]%s chars=%d preview=%s",
                MAGENTA,
                RESET_ALL,
                len(reasoning_content),
                self._preview(reasoning_content),
            )

        content = getattr(message, "content", "")
        if content:
            logger.info("%s[model.text]%s chars=%d preview=%s", CYAN, RESET, len(content), self._preview(content))

        tool_calls = getattr(message, "tool_calls", None)
        if tool_calls:
            for tc in tool_calls:
                tool_name = tc.get("name", "unknown")
                tool_args = tc.get("args", {})
                tool_call_id = tc.get("id") or tc.get("tool_call_id")
                logger.info(
                    "%s[model.tool_call]%s %s input=%s",
                    GREEN,
                    RESET,
                    self._format_fields(name=tool_name, tool_call_id=tool_call_id),
                    self._preview(tool_args, 500),
                )

        if hasattr(message, "response_metadata"):
            metadata = message.response_metadata
            token_usage = self._format_token_usage(metadata)
            model_name = metadata.get("model_name", "unknown")
            if token_usage:
                logger.info("%s[model.response]%s model=%s tokens=%s", DIM, RESET_ALL, model_name, token_usage)

    def on_llm_error(self, error: BaseException, **kwargs) -> None:
        run_id = kwargs.get("run_id")
        elapsed_ms = self._elapsed_ms(self.active_llms.pop(run_id, None))
        logger.error(
            "%s[model.error]%s %s error=%s",
            RED,
            RESET,
            self._format_fields(run_id=self._short_run_id(run_id), elapsed_ms=elapsed_ms),
            self._preview(error, 1000),
        )

    def on_tool_start(self, serialized: dict | None, input_str: str, **kwargs) -> None:
        run_id = kwargs.get("run_id")
        tool_name = serialized.get("name", "unknown") if serialized else kwargs.get("name", "unknown")
        call_id = kwargs.get("tool_call_id") or kwargs.get("call_id")
        if run_id:
            self.active_tools[run_id] = (time.perf_counter(), tool_name, call_id)
        logger.info(
            "%s[tool.call]%s %s input=%s",
            GREEN,
            RESET,
            self._format_fields(name=tool_name, call_id=call_id, run_id=self._short_run_id(run_id)),
            self._preview(input_str, 800),
        )

    def on_tool_end(self, output: Any, **kwargs) -> None:
        run_id = kwargs.get("run_id")
        active_tool = self.active_tools.pop(run_id, None)
        start_time, tool_name, call_id = active_tool if active_tool else (None, kwargs.get("name"), None)
        elapsed_ms = self._elapsed_ms(start_time)
        output_str = str(output)
        logger.info(
            "%s[tool.result]%s %s preview=%s",
            GREEN,
            RESET,
            self._format_fields(
                name=tool_name,
                call_id=call_id,
                run_id=self._short_run_id(run_id),
                elapsed_ms=elapsed_ms,
                chars=len(output_str),
            ),
            self._preview(output_str, 1000),
        )

    def on_tool_error(self, error: BaseException, **kwargs) -> None:
        run_id = kwargs.get("run_id")
        active_tool = self.active_tools.pop(run_id, None)
        start_time, tool_name, call_id = active_tool if active_tool else (None, kwargs.get("name"), None)
        elapsed_ms = self._elapsed_ms(start_time)
        logger.error(
            "%s[tool.error]%s %s error=%s",
            RED,
            RESET,
            self._format_fields(
                name=tool_name,
                call_id=call_id,
                run_id=self._short_run_id(run_id),
                elapsed_ms=elapsed_ms,
            ),
            self._preview(error, 1000),
        )

    def on_agent_action(self, action: Any, **kwargs) -> None:
        tool_name = getattr(action, "tool", "unknown")
        tool_input = getattr(action, "tool_input", {})
        tool_call_id = getattr(action, "tool_call_id", None)
        if isinstance(tool_input, dict) and "messages" in tool_input:
            msg_content = tool_input["messages"][-1].content if tool_input["messages"] else ""
            tool_input = {"messages": msg_content}
        logger.info(
            "%s[tool.call]%s %s input=%s",
            MAGENTA,
            RESET,
            self._format_fields(name=tool_name, tool_call_id=tool_call_id),
            self._preview(tool_input, 500),
        )

    def on_agent_finish(self, finish: Any, **kwargs) -> None:
        output = getattr(finish, "return_values", {})
        if output:
            output_str = str(output)
            logger.info("%s[model.response]%s finish=%s", GREEN, RESET, self._preview(output_str, 500))
