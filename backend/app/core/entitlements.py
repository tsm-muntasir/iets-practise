"""Plan entitlements: schema, validation and resolution. Standard library only.

Entitlement values live in the database (`subscription_plans.entitlements`, optional
`user_entitlement_overrides`, global caps in `system_settings`) so admins change them
without code. This module defines which keys exist and how they combine.

Resolution order, lowest to highest precedence:
  1. plan value
  2. per-user override (support goodwill, institutional arrangements)
  3. global cap: numeric keys are clamped to the cap (the more restrictive value wins)

`None` for a numeric key means "no limit configured". It is only valid for
`monthly_cost_ceiling_usd`. Every AI-metered key must be a finite number (PRD: no plan
advertises unlimited AI usage).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

KeyType = Literal["int", "float", "bool", "enum"]


@dataclass(frozen=True)
class KeySpec:
    type: KeyType
    nullable: bool = False
    choices: tuple[str, ...] = ()
    # For numeric keys, True if a larger value is more generous (so a cap clamps downward).
    higher_is_more: bool = True


KEY_SPECS: dict[str, KeySpec] = {
    "speaking_minutes_per_day": KeySpec("int"),
    "mock_tests_per_month": KeySpec("int"),
    "ai_text_requests_per_day": KeySpec("int"),
    "max_concurrent_sessions": KeySpec("int"),
    "vocabulary_notebook_limit": KeySpec("int"),
    "history_days": KeySpec("int", nullable=True),  # None = no time limit
    "monthly_cost_ceiling_usd": KeySpec("float", nullable=True),  # None = inactive
    "report_detail": KeySpec("enum", choices=("basic", "detailed")),
    "grammar_vocab_analysis": KeySpec("enum", choices=("basic", "full")),
    "analytics_level": KeySpec("enum", choices=("basic", "standard", "advanced")),
    "pronunciation_lab": KeySpec("bool"),
    "study_plan": KeySpec("bool"),
    "priority_processing": KeySpec("bool"),
}

# Initial provisional values (docs/QUOTAS.md). Seeded by migration 0002 and editable by admins.
DEFAULT_PLAN_ENTITLEMENTS: dict[str, dict[str, Any]] = {
    "free": {
        "speaking_minutes_per_day": 10,
        "mock_tests_per_month": 1,
        "report_detail": "basic",
        "grammar_vocab_analysis": "basic",
        "pronunciation_lab": False,
        "analytics_level": "basic",
        "study_plan": False,
        "priority_processing": False,
        "history_days": 7,
        "vocabulary_notebook_limit": 100,
        "ai_text_requests_per_day": 30,
        "max_concurrent_sessions": 1,
        "monthly_cost_ceiling_usd": None,
    },
    "pro": {
        "speaking_minutes_per_day": 45,
        "mock_tests_per_month": 8,
        "report_detail": "detailed",
        "grammar_vocab_analysis": "full",
        "pronunciation_lab": True,
        "analytics_level": "standard",
        "study_plan": False,
        "priority_processing": False,
        "history_days": None,
        "vocabulary_notebook_limit": 5000,
        "ai_text_requests_per_day": 200,
        "max_concurrent_sessions": 1,
        "monthly_cost_ceiling_usd": None,
    },
    "premium": {
        "speaking_minutes_per_day": 120,
        "mock_tests_per_month": 20,
        "report_detail": "detailed",
        "grammar_vocab_analysis": "full",
        "pronunciation_lab": True,
        "analytics_level": "advanced",
        "study_plan": True,
        "priority_processing": True,
        "history_days": None,
        "vocabulary_notebook_limit": 5000,
        "ai_text_requests_per_day": 600,
        "max_concurrent_sessions": 2,
        "monthly_cost_ceiling_usd": None,
    },
}


def validate_entitlements(values: Mapping[str, Any], *, partial: bool = False) -> list[str]:
    """Return a list of problems. `partial=True` allows missing keys (override documents)."""
    problems: list[str] = []
    for key in values:
        if key not in KEY_SPECS:
            problems.append(f"Unknown entitlement key: {key}")
    if not partial:
        for key in KEY_SPECS:
            if key not in values:
                problems.append(f"Missing entitlement key: {key}")
    for key, spec in KEY_SPECS.items():
        if key not in values:
            continue
        value = values[key]
        if value is None:
            if not spec.nullable:
                problems.append(f"{key} must not be null")
            continue
        if spec.type == "bool":
            if not isinstance(value, bool):
                problems.append(f"{key} must be true or false")
        elif spec.type == "int":
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                problems.append(f"{key} must be a non-negative integer")
        elif spec.type == "float":
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                problems.append(f"{key} must be a non-negative number")
        elif spec.type == "enum" and value not in spec.choices:
            problems.append(f"{key} must be one of {', '.join(spec.choices)}")
    return problems


def resolve_entitlements(
    plan: Mapping[str, Any],
    override: Mapping[str, Any] | None = None,
    global_caps: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    resolved: dict[str, Any] = dict(plan)
    if override:
        resolved.update({k: v for k, v in override.items() if k in KEY_SPECS})
    for key, cap in (global_caps or {}).items():
        spec = KEY_SPECS.get(key)
        if spec is None or spec.type not in ("int", "float") or cap is None:
            continue
        current = resolved.get(key)
        if current is None:
            resolved[key] = cap
        else:
            resolved[key] = min(current, cap)
    return resolved
