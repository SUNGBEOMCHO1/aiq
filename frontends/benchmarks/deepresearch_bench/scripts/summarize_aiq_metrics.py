#!/usr/bin/env python3
"""Summarize AIQ benchmark probe metrics JSONL."""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter, defaultdict
from pathlib import Path


DEFAULT_PRICES_PER_1M = {
    "gpt-5.5": {
        "input": 5.0,
        "cached_input": 0.5,
        "output": 30.0,
    }
}


def load_events(path: Path) -> list[dict]:
    events = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            events.append(json.loads(line))
    return events


def peak_concurrency(events: list[dict], predicate) -> int:
    points = []
    for event in events:
        if not predicate(event):
            continue
        start = event.get("start_monotonic")
        end = event.get("end_monotonic")
        if start is None or end is None:
            continue
        points.append((start, 1))
        points.append((end, -1))
    active = 0
    peak = 0
    for _, delta in sorted(points, key=lambda item: (item[0], -item[1])):
        active += delta
        peak = max(peak, active)
    return peak


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round((len(ordered) - 1) * pct)))
    return ordered[index]


def load_config_caps(config_path: Path | None) -> dict:
    if not config_path:
        return {}
    try:
        import yaml

        data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except Exception:
        return {}

    caps = {}
    for name, cfg in (data.get("functions") or {}).items():
        if not isinstance(cfg, dict):
            continue
        tool_type = cfg.get("_type")
        if tool_type == "paper_search":
            caps["serper"] = {"tool": name, "max_results": cfg.get("max_results")}
        elif tool_type == "tavily_web_search":
            caps["tavily"] = {"tool": name, "max_results": cfg.get("max_results")}
        elif tool_type == "you_com_web_search":
            caps["you.com"] = {"tool": name, "search_effort": cfg.get("search_effort")}
    return caps


def price_for_model(model: str) -> dict:
    input_price = os.getenv("OPENAI_INPUT_USD_PER_1M")
    cached_price = os.getenv("OPENAI_CACHED_INPUT_USD_PER_1M")
    output_price = os.getenv("OPENAI_OUTPUT_USD_PER_1M")
    if input_price and cached_price and output_price:
        return {
            "input": float(input_price),
            "cached_input": float(cached_price),
            "output": float(output_price),
            "source": "env",
        }
    defaults = DEFAULT_PRICES_PER_1M.get(model)
    if not defaults:
        return {"source": "unknown"}
    return {**defaults, "source": "default"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("metrics_jsonl", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    events = load_events(args.metrics_jsonl)
    http_events = [e for e in events if e.get("type") == "http_call"]
    llm_events = [e for e in events if e.get("type") == "llm_call"]
    search_events = [e for e in http_events if e.get("is_search")]

    providers = Counter(e.get("provider", "unknown") for e in http_events)
    search_providers = Counter(e.get("provider", "unknown") for e in search_events)
    http_statuses = Counter(f"{e.get('provider', 'unknown')}:{e.get('status')}" for e in http_events)
    errors = [e for e in events if e.get("error")]

    token_totals = defaultdict(int)
    model_tokens = defaultdict(lambda: defaultdict(int))
    for event in llm_events:
        model = event.get("model") or "unknown"
        usage = event.get("usage") or {}
        for key in ("input_tokens", "output_tokens", "total_tokens", "cached_input_tokens", "reasoning_tokens"):
            token_totals[key] += int(usage.get(key) or 0)
            model_tokens[model][key] += int(usage.get(key) or 0)

    model_costs = {}
    total_cost = 0.0
    for model, usage in model_tokens.items():
        price = price_for_model(model)
        if price.get("source") == "unknown":
            model_costs[model] = {"price_source": "unknown"}
            continue
        cached = min(usage["cached_input_tokens"], usage["input_tokens"])
        uncached_input = max(usage["input_tokens"] - cached, 0)
        cost = (
            uncached_input * price["input"]
            + cached * price["cached_input"]
            + usage["output_tokens"] * price["output"]
        ) / 1_000_000
        total_cost += cost
        model_costs[model] = {
            "usd": round(cost, 6),
            "price_source": price["source"],
            "input_usd_per_1m": price["input"],
            "cached_input_usd_per_1m": price["cached_input"],
            "output_usd_per_1m": price["output"],
        }

    durations = [float(e.get("duration_s") or 0.0) for e in http_events]
    llm_durations = [float(e.get("duration_s") or 0.0) for e in llm_events]
    process_durations = [e.get("duration_s") for e in events if e.get("type") == "process_end" and e.get("duration_s")]
    wall_time = max(process_durations) if process_durations else None

    config_caps = load_config_caps(args.config)
    search_summary = {}
    for provider, count in search_providers.items():
        item = {
            "calls": count,
            "duration_total_s": round(sum(float(e.get("duration_s") or 0.0) for e in search_events if e.get("provider") == provider), 3),
            "duration_p50_s": percentile([float(e.get("duration_s") or 0.0) for e in search_events if e.get("provider") == provider], 0.5),
            "configured": config_caps.get(provider, {}),
        }
        max_results = item["configured"].get("max_results")
        if isinstance(max_results, int):
            item["max_result_slots"] = count * max_results
        search_summary[provider] = item

    summary = {
        "events": len(events),
        "wall_time_s": round(wall_time, 3) if wall_time is not None else None,
        "http": {
            "calls": len(http_events),
            "by_provider": dict(providers),
            "status_counts": dict(http_statuses),
            "duration_total_s": round(sum(durations), 3),
            "duration_p50_s": percentile(durations, 0.5),
            "duration_p95_s": percentile(durations, 0.95),
        },
        "search": {
            "calls": len(search_events),
            "by_provider": search_summary,
            "peak_concurrency": peak_concurrency(events, lambda e: e.get("type") == "http_call" and e.get("is_search")),
        },
        "llm": {
            "calls": len(llm_events),
            "peak_concurrency": peak_concurrency(events, lambda e: e.get("type") == "llm_call"),
            "duration_total_s": round(sum(llm_durations), 3),
            "duration_p50_s": percentile(llm_durations, 0.5),
            "duration_p95_s": percentile(llm_durations, 0.95),
            "tokens": dict(token_totals),
            "tokens_by_model": {model: dict(tokens) for model, tokens in model_tokens.items()},
            "estimated_openai_cost_usd": round(total_cost, 6) if model_costs else None,
            "cost_by_model": model_costs,
        },
        "errors": {
            "count": len(errors),
            "sample": [{"type": e.get("type"), "provider": e.get("provider"), "error": e.get("error")} for e in errors[:10]],
        },
    }

    rendered = json.dumps(summary, indent=2, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
