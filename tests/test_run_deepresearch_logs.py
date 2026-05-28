from __future__ import annotations

import importlib.util
import logging
import sys
import types
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def load_runner_module():
    spec = importlib.util.spec_from_file_location(
        "run_deepresearch_bench",
        REPO_ROOT / "scripts/run_deepresearch_bench.py",
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_callbacks_module():
    callbacks_mod = types.ModuleType("langchain_core.callbacks")
    callbacks_mod.BaseCallbackHandler = object
    outputs_mod = types.ModuleType("langchain_core.outputs")
    outputs_mod.LLMResult = object
    sys.modules.setdefault("langchain_core", types.ModuleType("langchain_core"))
    sys.modules.setdefault("langchain_core.callbacks", callbacks_mod)
    sys.modules.setdefault("langchain_core.outputs", outputs_mod)

    spec = importlib.util.spec_from_file_location(
        "aiq_callbacks",
        REPO_ROOT / "src/aiq_agent/common/callbacks.py",
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_replace_config_forces_console_info_and_rewrites_run_fields(tmp_path: Path) -> None:
    runner = load_runner_module()
    config_text = """
general:
  telemetry:
    logging:
      console:
        _type: console
        level: WARNING
llms:
  model:
    model_name: "gemini/gemini-2.5-flash-lite"
    reasoning_effort: "medium"
eval:
  general:
    dataset:
      _type: json
      file_path: frontends/benchmarks/deepresearch_bench/data/drb_full_dataset.json
    output_dir: .tmp/drb
    max_concurrency: 5
"""

    result = runner.replace_config(
        config_text,
        tmp_path / "dataset.json",
        tmp_path / "output",
        1,
        "gemini/gemini-2.5-flash-lite",
        "low",
    )

    assert "level: INFO" in result
    assert "level: WARNING" not in result
    assert f"file_path: {tmp_path / 'dataset.json'}" in result
    assert f"output_dir: {(tmp_path / 'output').as_posix()}" in result
    assert "max_concurrency: 1" in result
    assert 'model_name: "gemini/gemini-2.5-flash-lite"' in result
    assert 'reasoning_effort: "low"' in result


def test_replace_config_can_keep_template_console_level(tmp_path: Path) -> None:
    runner = load_runner_module()
    config_text = """
general:
  telemetry:
    logging:
      console:
        _type: console
        level: WARNING
llms:
  model:
    model_name: "gemini/gemini-2.5-flash-lite"
    reasoning_effort: "medium"
eval:
  general:
    dataset:
      _type: json
      file_path: frontends/benchmarks/deepresearch_bench/data/drb_full_dataset.json
    output_dir: .tmp/drb
    max_concurrency: 5
"""

    result = runner.replace_config(
        config_text,
        tmp_path / "dataset.json",
        tmp_path / "output",
        1,
        "gemini/gemini-2.5-flash-lite",
        "low",
        console_log_level=None,
    )

    assert "level: WARNING" in result


def test_build_run_env_sets_aiq_verbose(monkeypatch) -> None:
    runner = load_runner_module()
    monkeypatch.setenv("AIQ_VERBOSE", "0")

    trace_env = runner.build_run_env(True)
    quiet_env = runner.build_run_env(False)
    assert trace_env["AIQ_VERBOSE"] == "1"
    assert quiet_env["AIQ_VERBOSE"] == "0"
    assert trace_env["LITELLM_LOG"] == "ERROR"
    assert trace_env["LITELLM_SUPPRESS_DEBUG_INFO"] == "true"


def test_verbose_trace_callback_logs_harness_like_events(caplog) -> None:
    callback_module = load_callbacks_module()
    VerboseTraceCallback = callback_module.VerboseTraceCallback

    class Message:
        content = "final answer"
        additional_kwargs = {"reasoning_content": "thinking trace"}
        response_metadata = {
            "model_name": "test-model",
            "token_usage": {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7},
        }
        tool_calls = [{"id": "call_123", "name": "search", "args": {"query": "aiq logs"}}]

    class Generation:
        message = Message()

    class Response:
        generations = [[Generation()]]
        llm_output = {"token_usage": {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7}}

    caplog.set_level(logging.INFO)
    callback = VerboseTraceCallback(max_chars=20)
    for logger_name in callback_module.TRACE_SUPPRESSED_LOGGERS:
        assert logging.getLogger(logger_name).level == logging.WARNING
    assert "sk-" not in callback._preview("sk-testsecret1234567890")
    assert "AIza" not in callback._preview("key=AIzaSyTestSecret1234567890")
    assert "[REDACTED]" in callback._preview("key=AIzaSyTestSecret1234567890")
    generic_key_preview = callback._preview("url=https://example.test/path?key=plainsecretvalue next", 200)
    assert "plainsecretvalue" not in generic_key_preview
    assert "key=[REDACTED]" in generic_key_preview

    callback.on_llm_start({"name": "test-model"}, ["hello world"], run_id="llm_run_123456")
    callback.on_llm_end(Response(), run_id="llm_run_123456")
    callback.on_chat_model_start({"name": "chat-model"}, [[Message()]], run_id="chat_run_123456")
    callback.on_tool_start({"name": "search"}, "query text", run_id="tool_run_123456", call_id="tool_call_123")
    callback.on_tool_end("result text", run_id="tool_run_123456")
    callback.on_tool_start({"name": "search"}, "query text", run_id="tool_error_123456", call_id="tool_call_456")
    callback.on_tool_error(RuntimeError("tool failed"), run_id="tool_error_123456")

    log_text = caplog.text
    assert "[model.request]" in log_text
    assert "[model.input]" in log_text
    assert "[model.response]" in log_text
    assert "[model.text]" in log_text
    assert "[model.thinking]" in log_text
    assert "[tool.call]" in log_text
    assert "[tool.result]" in log_text
    assert "[tool.error]" in log_text
    assert "[tool.result] name=search" in log_text
    assert "[tool.error] name=search" in log_text
    assert "call_id=tool_call_123" in log_text
    assert "call_id=tool_call_456" in log_text
    assert "[model.tool_call]" in log_text
    assert "tool_call_id=call_123" in log_text
    assert "elapsed_ms=" in log_text
    assert "prompt_tokens=3" in log_text
