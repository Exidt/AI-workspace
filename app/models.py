"""Chat structures. JSON keys stay camelCase — так же, как в файлах базы на диске."""

from __future__ import annotations

import math
import random
import time
from typing import Any

Json = dict[str, Any]

HALLUCINATION_MARKS = ("unmarked", "possible", "hallucination", "false", "ok")
QUESTION_KINDS = ("ambiguous", "provocative", "underspecified", "loaded", "other")
PROVIDERS = ("openai", "anthropic", "google", "qwen", "deepseek", "custom")
ROLES = ("scientist", "judge")


def now_ms() -> int:
    return int(time.time() * 1000)


def js_round(value: float) -> int:
    """Math.round: half rounds toward +infinity."""
    return math.floor(value + 0.5)


def i32(value: int) -> int:
    value &= 0xFFFFFFFF
    if value >= 0x80000000:
        return value - 0x100000000
    return value


def u32(value: int) -> int:
    return value & 0xFFFFFFFF


def imul(left: int, right: int) -> int:
    return i32(i32(left) * i32(right))


def base36(value: int) -> str:
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    if value <= 0:
        return "0"
    chars: list[str] = []
    while value:
        value, rem = divmod(value, 36)
        chars.append(digits[rem])
    return "".join(reversed(chars))


def uid(prefix: str) -> str:
    """prefix + base36 milliseconds + 5 characters, same shape as useStore.uid."""
    tail = "".join(random.choice("0123456789abcdefghijklmnopqrstuvwxyz") for _ in range(5))
    return f"{prefix}-{base36(now_ms())}-{tail}"


def is_deleted(chat: Json) -> bool:
    return bool(chat.get("deletedAt"))


def model_by_id(models: list[Json]) -> dict[str, Json]:
    return {item["id"]: item for item in models if item.get("id")}


def public_conference(conference: Json) -> Json:
    return {key: value for key, value in conference.items() if key != "apiKeys"}


def disk_model(model: Json) -> Json:
    """Version-1 model record. systemPrompt, color, and isCrossProvider stay on disk.

    apiKeys are not a model field. Conferences strip them separately.
    """
    prompt = model.get("systemPrompt")
    return {
        "id": model.get("id"),
        "name": model.get("name"),
        "provider": model.get("provider"),
        "role": model.get("role"),
        "model": model.get("model"),
        "systemPrompt": "" if prompt is None else prompt,
        "color": model.get("color") or "#3b82f6",
        "isCrossProvider": bool(model.get("isCrossProvider")),
    }
