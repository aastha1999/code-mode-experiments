"""Turn Gemini usage metadata into recorded counts and an estimated cost.

Cached tokens are a subset of prompt tokens. Reasoning tokens are billed as
output when the API total includes them separately from candidate tokens.
Neither is added on top of a total that already contains it.

Prices are Gemini 3.5 Flash-Lite standard paid rates from
https://aistudio.google.com/docs/models/gemini-3.5-flash-lite (checked 2026-12-20):
text input $0.30 / 1M, context-cache read $0.03 / 1M, output including
thinking $2.50 / 1M. The estimate is not an invoice.
"""

from __future__ import annotations

INPUT_USD_PER_MILLION = 0.30
CACHED_USD_PER_MILLION = 0.03
OUTPUT_USD_PER_MILLION = 2.50


def _count(metadata, name: str) -> int:
    value = getattr(metadata, name, 0)
    return int(value or 0)


def from_metadata(metadata) -> dict:
    if metadata is None:
        blank = empty_usage()
        blank["thoughts_included_in_api_total"] = False
        return blank
    prompt = _count(metadata, "prompt_token_count")
    candidates = _count(metadata, "candidates_token_count")
    thoughts = _count(metadata, "thoughts_token_count")
    cached = min(_count(metadata, "cached_content_token_count"), prompt)
    tool_prompt = _count(metadata, "tool_use_prompt_token_count")
    raw_total = getattr(metadata, "total_token_count", None)
    api_total = int(raw_total) if raw_total is not None else prompt + candidates + thoughts
    thoughts_are_separate = api_total >= prompt + candidates + thoughts
    billable_output = candidates + thoughts if thoughts_are_separate else candidates
    billable_input = prompt - cached
    cost = (
        billable_input / 1_000_000 * INPUT_USD_PER_MILLION
        + cached / 1_000_000 * CACHED_USD_PER_MILLION
        + billable_output / 1_000_000 * OUTPUT_USD_PER_MILLION
    )
    return {
        "input_tokens": prompt,
        "output_tokens": candidates,
        "reasoning_tokens": thoughts,
        "cached_tokens": cached,
        "tool_use_prompt_tokens": tool_prompt,
        "api_total_tokens": api_total,
        "estimated_cost_usd": round(cost, 8),
        "thoughts_included_in_api_total": thoughts_are_separate,
    }


def add_usage(total: dict, item: dict) -> dict:
    for key in (
        "input_tokens",
        "output_tokens",
        "reasoning_tokens",
        "cached_tokens",
        "tool_use_prompt_tokens",
        "api_total_tokens",
        "estimated_cost_usd",
    ):
        total[key] = total.get(key, 0) + item[key]
    return total


def empty_usage() -> dict:
    return {
        "input_tokens": 0,
        "output_tokens": 0,
        "reasoning_tokens": 0,
        "cached_tokens": 0,
        "tool_use_prompt_tokens": 0,
        "api_total_tokens": 0,
        "estimated_cost_usd": 0.0,
    }
