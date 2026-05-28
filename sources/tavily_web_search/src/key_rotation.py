"""Small utilities for process-local API key rotation."""

from __future__ import annotations

import os
import re
import threading
import builtins
from collections.abc import Iterable


_SEPARATOR_RE = re.compile(r"[\s,;]+")
if not hasattr(builtins, "_AIQ_API_KEY_ROTATORS"):
    builtins._AIQ_API_KEY_ROTATORS = {}
if not hasattr(builtins, "_AIQ_API_KEY_ROTATORS_LOCK"):
    builtins._AIQ_API_KEY_ROTATORS_LOCK = threading.Lock()
_ROTATORS: dict[tuple[str, tuple[str, ...]], "ApiKeyRotator"] = builtins._AIQ_API_KEY_ROTATORS
_ROTATORS_LOCK = builtins._AIQ_API_KEY_ROTATORS_LOCK


class ApiKeyRotator:
    """Thread-safe round-robin selector for a fixed key list."""

    def __init__(self, keys: Iterable[str]):
        self._keys = tuple(key for key in keys if key)
        if not self._keys:
            raise ValueError("at least one API key is required")
        self._index = 0
        self._lock = threading.Lock()

    def next(self) -> str:
        with self._lock:
            key = self._keys[self._index % len(self._keys)]
            self._index += 1
            return key


def _split_key_list(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in _SEPARATOR_RE.split(value) if part.strip()]


def _indexed_env_values(prefix: str) -> list[str]:
    values: list[tuple[int, str, str]] = []
    for name, value in os.environ.items():
        if not name.startswith(prefix):
            continue
        suffix = name.removeprefix(prefix)
        if not suffix.isdigit():
            continue
        values.append((int(suffix), name, value))
    values.sort(key=lambda item: (item[0], item[1]))
    return [value for _, _, value in values]


def resolve_api_keys(
    primary_env: str,
    *,
    list_env: str | None = None,
    indexed_env_prefix: str | None = None,
    fallback: str | None = None,
) -> list[str]:
    """Resolve keys from primary/list/indexed envs plus optional fallback."""

    raw_keys: list[str] = []
    raw_keys.extend(_split_key_list(os.environ.get(primary_env)))
    if list_env:
        raw_keys.extend(_split_key_list(os.environ.get(list_env)))
    if indexed_env_prefix:
        for value in _indexed_env_values(indexed_env_prefix):
            raw_keys.extend(_split_key_list(value))
    raw_keys.extend(_split_key_list(fallback))

    keys: list[str] = []
    seen: set[str] = set()
    for key in raw_keys:
        if key in seen:
            continue
        seen.add(key)
        keys.append(key)
    return keys


def get_api_key_rotator(name: str, keys: Iterable[str]) -> ApiKeyRotator:
    key_tuple = tuple(keys)
    if not key_tuple:
        raise ValueError(f"{name} requires at least one API key")
    registry_key = (name, key_tuple)
    with _ROTATORS_LOCK:
        rotator = _ROTATORS.get(registry_key)
        if rotator is None:
            rotator = ApiKeyRotator(key_tuple)
            _ROTATORS[registry_key] = rotator
        return rotator
