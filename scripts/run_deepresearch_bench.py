#!/usr/bin/env python3
"""Run AIQ DeepResearch Bench for selected DRB question ids."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BENCH_DIR = REPO_ROOT / "frontends/benchmarks/deepresearch_bench"
CONFIG_BY_PROVIDER = {
    "gemini": BENCH_DIR / "configs/config_ensemble_gemini_2_5_flash_lite_medium_c5.yml",
    "gpt": BENCH_DIR / "configs/config_ensemble_gpt_5_5_xhigh_c5.yml",
}
DEFAULT_MODEL_BY_PROVIDER = {
    "gemini": "gemini-2.5-flash-lite",
    "gpt": "gpt-5.5",
}
# Presets checked against official model docs on 2026-05-28:
# - OpenAI model catalog: https://developers.openai.com/api/docs/models
# - Gemini model catalog: https://ai.google.dev/gemini-api/docs/models
MODEL_PRESETS = {
    "gpt": [
        "gpt-5.5",
        "gpt-5.4",
        "gpt-5.4-mini",
        "gpt-5.4-nano",
        "gpt-5.2",
        "gpt-5.2-pro",
        "gpt-5.1",
        "gpt-5",
        "gpt-5-mini",
        "gpt-5-nano",
        "gpt-5-pro",
    ],
    "gemini": [
        "gemini-3.5-flash",
        "gemini-3-flash",
        "gemini-3.1-pro",
        "gemini-2.5-pro",
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-pro-latest",
        "gemini-flash-latest",
        "gemini-flash-lite-latest",
    ],
}
MODEL_ALIASES = {
    "gpt": DEFAULT_MODEL_BY_PROVIDER["gpt"],
    "gpt-latest": DEFAULT_MODEL_BY_PROVIDER["gpt"],
    "gpt-full": DEFAULT_MODEL_BY_PROVIDER["gpt"],
    "gpt-mini": "gpt-5.4-mini",
    "gpt-nano": "gpt-5.4-nano",
    "mini": "gpt-5.4-mini",
    "nano": "gpt-5.4-nano",
    "gemini": DEFAULT_MODEL_BY_PROVIDER["gemini"],
    "gemini-lite": DEFAULT_MODEL_BY_PROVIDER["gemini"],
    "gemini-flash": "gemini-2.5-flash",
    "gemini-pro": "gemini-2.5-pro",
    "gemini-2.5": "gemini-2.5-flash",
    "gemini-2.5-lite": "gemini-2.5-flash-lite",
}
DEFAULT_DATASET = BENCH_DIR / "data/drb_full_dataset.json"
DEFAULT_DOTENV = REPO_ROOT / "deploy/.env"


def parse_ids(value: str) -> list[int] | None:
    if value.strip().lower() == "all":
        return None
    ids: list[int] = []
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            ids.append(int(part))
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"invalid id: {part}") from exc
    if not ids:
        raise argparse.ArgumentTypeError("at least one id is required")
    return ids


def load_dataset(dataset_path: Path, ids: list[int] | None) -> list[dict]:
    with dataset_path.open(encoding="utf-8") as f:
        data = json.load(f)

    if ids is None:
        return data

    wanted = set(ids)
    subset = [item for item in data if int(item.get("id")) in wanted]
    found = {int(item.get("id")) for item in subset}
    missing = sorted(wanted - found)
    if missing:
        raise SystemExit(f"missing DRB ids in dataset: {missing}")
    return subset


def extract_output_dir(config_text: str) -> Path:
    match = re.search(r"^\s*output_dir:\s*(.+?)\s*$", config_text, re.MULTILINE)
    if not match:
        raise SystemExit("config has no output_dir")
    raw = match.group(1).strip().strip('"').strip("'")
    return Path(raw)


def slugify(value: str) -> str:
    value = value.replace("gemini/", "").replace("openai/", "")
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", value)
    return value.strip("-")


def default_output_dir(config_text: str, ids: list[int] | None, run_slug: str | None = None) -> Path:
    base = extract_output_dir(config_text)
    if run_slug:
        base = base.parent / f"drb-ensemble-{run_slug}"
    suffix = "full" if ids is None else "ids-" + "-".join(str(i) for i in ids)
    output = Path(f"{base}-{suffix}")
    if output.exists():
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        output = Path(f"{output}-{stamp}")
    return output


def force_console_log_level(config_text: str, level: str) -> str:
    lines = config_text.splitlines()
    output: list[str] = []
    in_console = False
    console_indent = -1
    level_seen = False

    for line in lines:
        stripped = line.strip()
        indent_len = len(line) - len(line.lstrip())

        if in_console and stripped and indent_len <= console_indent and not stripped.startswith("#"):
            if not level_seen:
                output.append(f"{' ' * (console_indent + 2)}level: {level}")
            in_console = False

        if re.match(r"^\s*console:\s*$", line):
            in_console = True
            console_indent = indent_len
            level_seen = False

        if in_console and re.match(r"^\s*level:\s*", line):
            indent = line[: len(line) - len(line.lstrip())]
            output.append(f"{indent}level: {level}")
            level_seen = True
            continue

        output.append(line)

    if in_console and not level_seen:
        output.append(f"{' ' * (console_indent + 2)}level: {level}")

    return "\n".join(output) + "\n"


def replace_config(
    config_text: str,
    dataset_path: Path,
    output_dir: Path,
    concurrency: int,
    model_name: str | None,
    reasoning_effort: str | None,
    console_log_level: str | None = "INFO",
) -> str:
    replaced_dataset = False
    replaced_output = False
    replaced_concurrency = False
    replaced_model = model_name is None
    replaced_reasoning = reasoning_effort is None
    lines: list[str] = []

    for line in config_text.splitlines():
        if "file_path:" in line and "drb_full_dataset.json" in line:
            indent = line[: len(line) - len(line.lstrip())]
            lines.append(f"{indent}file_path: {dataset_path}")
            replaced_dataset = True
        elif re.match(r"^\s*output_dir:\s*", line):
            indent = line[: len(line) - len(line.lstrip())]
            lines.append(f"{indent}output_dir: {output_dir.as_posix()}")
            replaced_output = True
        elif re.match(r"^\s*max_concurrency:\s*", line):
            indent = line[: len(line) - len(line.lstrip())]
            lines.append(f"{indent}max_concurrency: {concurrency}")
            replaced_concurrency = True
        elif model_name is not None and re.match(r"^\s*model_name:\s*", line):
            indent = line[: len(line) - len(line.lstrip())]
            lines.append(f'{indent}model_name: "{model_name}"')
            replaced_model = True
        elif reasoning_effort is not None and re.match(r"^\s*reasoning_effort:\s*", line):
            indent = line[: len(line) - len(line.lstrip())]
            lines.append(f'{indent}reasoning_effort: "{reasoning_effort}"')
            replaced_reasoning = True
        else:
            lines.append(line)

    missing = [
        name
        for name, ok in [
            ("dataset file_path", replaced_dataset),
            ("output_dir", replaced_output),
            ("max_concurrency", replaced_concurrency),
            ("model_name", replaced_model),
            ("reasoning_effort", replaced_reasoning),
        ]
        if not ok
    ]
    if missing:
        raise SystemExit(f"config rewrite failed; missing: {', '.join(missing)}")

    generated = "\n".join(lines) + "\n"
    if console_log_level is None:
        return generated
    return force_console_log_level(generated, console_log_level)


def resolve_nat_command() -> list[str]:
    local_nat = REPO_ROOT / ".venv/bin/nat"
    if local_nat.exists():
        return [str(local_nat)]
    nat = shutil.which("nat")
    if nat:
        return [nat]
    uv = shutil.which("uv")
    if uv:
        return [uv, "run", "nat"]
    raise SystemExit("Could not find nat. Expected .venv/bin/nat, nat on PATH, or uv on PATH.")


def build_command(config_path: Path, dotenv_file: Path, no_dotenv: bool) -> list[str]:
    base = [*resolve_nat_command(), "eval", "--config_file", str(config_path)]
    if no_dotenv:
        return base
    if dotenv_file.exists() and shutil.which("dotenv"):
        return ["dotenv", "-f", str(dotenv_file), "run", *base]
    return base


def build_run_env(enable_trace_logs: bool) -> dict[str, str]:
    env = os.environ.copy()
    env["AIQ_VERBOSE"] = "1" if enable_trace_logs else "0"
    env["LITELLM_LOG"] = "ERROR"
    env["LITELLM_SUPPRESS_DEBUG_INFO"] = "true"
    return env


def resolve_model_alias(model: str | None) -> str | None:
    if model is None:
        return None
    return MODEL_ALIASES.get(model, model)


def print_model_presets() -> None:
    print("GPT presets:")
    for model in MODEL_PRESETS["gpt"]:
        print(f"  {model}")
    print("\nGemini presets:")
    for model in MODEL_PRESETS["gemini"]:
        print(f"  {model}")
    print("\nAliases:")
    for alias, model in sorted(MODEL_ALIASES.items()):
        print(f"  {alias} -> {model}")


def infer_provider(model: str | None, provider: str | None) -> str:
    if provider is not None:
        return provider
    if model in CONFIG_BY_PROVIDER:
        return model
    if model and model.startswith(("gemini", "gemini/")):
        return "gemini"
    if model and model.startswith(("gpt", "openai/gpt")):
        return "gpt"
    return "gemini"


def validate_model_provider(model: str | None, provider: str) -> None:
    if model in (None, provider):
        return
    if provider == "gemini" and model.startswith(("gpt", "openai/gpt")):
        raise SystemExit(f"model {model!r} does not match provider 'gemini'")
    if provider == "gpt" and model.startswith(("gemini", "gemini/")):
        raise SystemExit(f"model {model!r} does not match provider 'gpt'")


def normalize_model_name(provider: str, model: str | None) -> str:
    if model in (None, provider):
        model = DEFAULT_MODEL_BY_PROVIDER[provider]
    if provider == "gemini" and not model.startswith("gemini/"):
        return f"gemini/{model}"
    if provider == "gpt" and model.startswith("openai/"):
        return model.removeprefix("openai/")
    return model


def resolve_config_path(provider: str, config: Path | None) -> Path:
    if config is not None:
        return config if config.is_absolute() else REPO_ROOT / config
    return CONFIG_BY_PROVIDER[provider]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AIQ DeepResearch Bench for selected DRB ids")
    parser.add_argument(
        "--ids",
        type=parse_ids,
        default=parse_ids("1"),
        help="Comma-separated DRB ids, or 'all' (default: 1)",
    )
    parser.add_argument(
        "--provider",
        choices=sorted(CONFIG_BY_PROVIDER),
        help="Config template provider. Inferred from --model when omitted",
    )
    parser.add_argument(
        "--model",
        help=(
            "Concrete model name, e.g. gemini-2.5-flash or gpt-5.5. "
            "Aliases include gpt, gpt-mini, gpt-nano, gemini, gemini-flash, gemini-lite"
        ),
    )
    parser.add_argument("--list-models", action="store_true", help="Print known GPT/Gemini presets and aliases")
    parser.add_argument("--reasoning-effort", help="Override config reasoning_effort, e.g. low, medium, high, xhigh")
    parser.add_argument("--config", type=Path, help="Base NAT config. Overrides provider template when set")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET, help="Full DRB dataset JSON")
    parser.add_argument("--output-dir", type=Path, help="Result output directory")
    parser.add_argument("--concurrency", type=int, default=1, help="NAT eval max_concurrency")
    parser.add_argument("--dotenv-file", type=Path, default=DEFAULT_DOTENV, help="dotenv file used for API keys")
    parser.add_argument("--no-dotenv", action="store_true", help="Run nat directly without dotenv")
    parser.add_argument("--no-trace-logs", action="store_true", help="Disable AIQ LLM/tool trace logs")
    parser.add_argument("--dry-run", action="store_true", help="Print resolved paths and command without running")
    args = parser.parse_args()

    if args.list_models:
        print_model_presets()
        return 0

    model_arg = resolve_model_alias(args.model)
    provider = infer_provider(model_arg, args.provider)
    validate_model_provider(model_arg, provider)
    model_name = normalize_model_name(provider, model_arg)
    config_path = resolve_config_path(provider, args.config)
    dataset_path = args.dataset if args.dataset.is_absolute() else REPO_ROOT / args.dataset
    dotenv_file = args.dotenv_file if args.dotenv_file.is_absolute() else REPO_ROOT / args.dotenv_file

    if not config_path.exists():
        raise SystemExit(f"config not found: {config_path}")
    dataset_missing = not dataset_path.exists()
    if dataset_missing and not args.dry_run:
        raise SystemExit(f"dataset not found: {dataset_path}")

    config_text = config_path.read_text(encoding="utf-8")
    run_slug = slugify(model_name)
    if args.reasoning_effort:
        run_slug = f"{run_slug}-{slugify(args.reasoning_effort)}"
    output_dir = args.output_dir or default_output_dir(config_text, args.ids, run_slug)
    if not output_dir.is_absolute():
        output_dir = REPO_ROOT / output_dir

    data = [] if dataset_missing else load_dataset(dataset_path, args.ids)

    with tempfile.TemporaryDirectory(prefix="aiq-drb-") as tmp:
        tmp_dir = Path(tmp)
        tmp_dataset = tmp_dir / "dataset.json"
        tmp_config = tmp_dir / "config.yml"
        tmp_dataset.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_config.write_text(
            replace_config(
                config_text,
                tmp_dataset,
                output_dir,
                args.concurrency,
                model_name,
                args.reasoning_effort,
                None if args.no_trace_logs else "INFO",
            ),
            encoding="utf-8",
        )

        command = build_command(tmp_config, dotenv_file, args.no_dotenv)
        env = build_run_env(enable_trace_logs=not args.no_trace_logs)
        print(f"Provider: {provider}")
        print(f"Model: {model_name}")
        if args.reasoning_effort:
            print(f"Reasoning effort: {args.reasoning_effort}")
        print(f"Config: {config_path}")
        if dataset_missing:
            print(f"Dataset: missing ({dataset_path})")
        print(f"DRB ids: {'all' if args.ids is None else ','.join(str(i) for i in args.ids)}")
        print(f"Items: {'unknown' if dataset_missing else len(data)}")
        print(f"Output: {output_dir}")
        print(f"Trace logs: {'disabled' if args.no_trace_logs else 'enabled'}")
        print(f"AIQ_VERBOSE: {env['AIQ_VERBOSE']}")
        print("Command:", " ".join(command))

        if args.dry_run:
            return 0

        subprocess.run(command, cwd=REPO_ROOT, check=True, env=env)

    print(f"Done. workflow_output.json: {output_dir / 'workflow_output.json'}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as exc:
        raise SystemExit(exc.returncode) from exc
