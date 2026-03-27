"""Config inheritance via deep merge with environment chaining."""

from __future__ import annotations

import copy


def merge_configs(base: dict, override: dict) -> dict:
    """Recursively deep merge two dicts. Override values win.

    Lists are replaced, not appended. Both input dicts remain unmodified
    (a new dict is returned).
    """
    result = copy.deepcopy(base)
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = merge_configs(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


# Canonical ordering of environments for inheritance chain.
_ENVIRONMENT_ORDER = ["base", "development", "staging", "production"]


def build_inheritance_chain(configs: dict[str, dict], target: str) -> dict:
    """Build a merged config by following the inheritance chain up to target.

    The chain is: base -> development -> staging -> production.
    Only environments present in *configs* are included, and the chain stops
    at *target* (inclusive).

    For example, if target="staging" and configs has base, development, and
    staging keys, the result is merge(merge(base, development), staging).
    """
    if target not in _ENVIRONMENT_ORDER:
        # Non-standard environment: merge base (if exists) with target.
        result: dict = {}
        if "base" in configs:
            result = merge_configs(result, configs["base"])
        if target in configs:
            result = merge_configs(result, configs[target])
        return result

    target_index = _ENVIRONMENT_ORDER.index(target)
    chain = _ENVIRONMENT_ORDER[: target_index + 1]

    result = {}
    for env in chain:
        if env in configs:
            result = merge_configs(result, configs[env])
    return result
