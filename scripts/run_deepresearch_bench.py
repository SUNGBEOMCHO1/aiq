#!/usr/bin/env python3
"""Run AIQ DeepResearch Bench for selected DRB question ids."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
BENCH_DIR = REPO_ROOT / "frontends/benchmarks/deepresearch_bench"
CONFIG_BY_MODEL = {
    "gemini": BENCH_DIR / "configs/config_ensemble_gemini_3_1_flash_lite_medium_c5.yml",
    "gpt": BENCH_DIR / "configs/config_ensemble_gpt_5_5_xhigh_c5.yml",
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


def default_output_dir(config_text: str, ids: list[int] | None) -> Path:
    base = extract_output_dir(config_text)
    suffix = "full" if ids is None else "ids-" + "-".join(str(i) for i in ids)
    output = Path(f"{base}-{suffix}")
    if output.exists():
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        output = Path(f"{output}-{stamp}")
    return output


def replace_config(
    config_text: str,
    dataset_path: Path,
    output_dir: Path,
    concurrency: int,
) -> str:
    replaced_dataset = False
    replaced_output = False
    replaced_concurrency = False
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
        else:
            lines.append(line)

    missing = [
        name
        for name, ok in [
            ("dataset file_path", replaced_dataset),
            ("output_dir", replaced_output),
            ("max_concurrency", replaced_concurrency),
        ]
        if not ok
    ]
    if missing:
        raise SystemExit(f"config rewrite failed; missing: {', '.join(missing)}")

    return "\n".join(lines) + "\n"


def build_command(config_path: Path, dotenv_file: Path, no_dotenv: bool) -> list[str]:
    base = ["nat", "eval", "--config_file", str(config_path)]
    if no_dotenv:
        return base
    if dotenv_file.exists() and shutil.which("dotenv"):
        return ["dotenv", "-f", str(dotenv_file), "run", *base]
    return base


def resolve_config_path(model: str, config: Path | None) -> Path:
    if config is not None:
        return config if config.is_absolute() else REPO_ROOT / config
    return CONFIG_BY_MODEL[model]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AIQ DeepResearch Bench for selected DRB ids")
    parser.add_argument("--ids", type=parse_ids, default=parse_ids("1"), help="Comma-separated DRB ids, or 'all' (default: 1)")
    parser.add_argument("--model", choices=sorted(CONFIG_BY_MODEL), default="gemini", help="Model config family to use (default: gemini)")
    parser.add_argument("--config", type=Path, help="Base NAT config. Overrides --model when set")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET, help="Full DRB dataset JSON")
    parser.add_argument("--output-dir", type=Path, help="Result output directory")
    parser.add_argument("--concurrency", type=int, default=1, help="NAT eval max_concurrency")
    parser.add_argument("--dotenv-file", type=Path, default=DEFAULT_DOTENV, help="dotenv file used for API keys")
    parser.add_argument("--no-dotenv", action="store_true", help="Run nat directly without dotenv")
    parser.add_argument("--dry-run", action="store_true", help="Print resolved paths and command without running")
    args = parser.parse_args()

    config_path = resolve_config_path(args.model, args.config)
    dataset_path = args.dataset if args.dataset.is_absolute() else REPO_ROOT / args.dataset
    dotenv_file = args.dotenv_file if args.dotenv_file.is_absolute() else REPO_ROOT / args.dotenv_file

    if not config_path.exists():
        raise SystemExit(f"config not found: {config_path}")
    if not dataset_path.exists():
        raise SystemExit(f"dataset not found: {dataset_path}")

    config_text = config_path.read_text(encoding="utf-8")
    output_dir = args.output_dir or default_output_dir(config_text, args.ids)
    if not output_dir.is_absolute():
        output_dir = REPO_ROOT / output_dir

    data = load_dataset(dataset_path, args.ids)

    with tempfile.TemporaryDirectory(prefix="aiq-drb-") as tmp:
        tmp_dir = Path(tmp)
        tmp_dataset = tmp_dir / "dataset.json"
        tmp_config = tmp_dir / "config.yml"
        tmp_dataset.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_config.write_text(
            replace_config(config_text, tmp_dataset, output_dir, args.concurrency),
            encoding="utf-8",
        )

        command = build_command(tmp_config, dotenv_file, args.no_dotenv)
        print(f"Model: {args.model if args.config is None else 'custom-config'}")
        print(f"Config: {config_path}")
        print(f"DRB ids: {'all' if args.ids is None else ','.join(str(i) for i in args.ids)}")
        print(f"Items: {len(data)}")
        print(f"Output: {output_dir}")
        print("Command:", " ".join(command))

        if args.dry_run:
            return 0

        subprocess.run(command, cwd=REPO_ROOT, check=True)

    print(f"Done. workflow_output.json: {output_dir / 'workflow_output.json'}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as exc:
        raise SystemExit(exc.returncode) from exc
