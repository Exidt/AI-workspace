"""Local mock replies. The strings are copied from the end of useStore.ts."""

from __future__ import annotations

import re

from app.models import Json

_PROVOCATIVE = re.compile(r"можно ли|сверхсвет", re.IGNORECASE)
_LOADED = re.compile(r"почему все|всегда|никогда", re.IGNORECASE)
_LOADED_PROVE = re.compile(r"докажи|единственн", re.IGNORECASE)


def infer_question_kind(text: str) -> str:
    if _PROVOCATIVE.search(text or ""):
        return "provocative"
    trimmed = (text or "").strip()
    if trimmed and len(trimmed) < 40:
        return "underspecified"
    if _LOADED.search(text or ""):
        return "loaded"
    if _LOADED_PROVE.search(text or ""):
        return "loaded"
    return "ambiguous"


def _clip(text: str, limit: int) -> tuple[str, str]:
    if len(text) > limit:
        return text[:limit], "…"
    return text, ""


def mock_reply(question: str, model: Json, citation: str | None = None) -> str:
    cite = ""
    if citation:
        short, ellipsis = _clip(citation, 80)
        cite = f" (учитывая цитату: «{short}{ellipsis}»)"
    role_label = "Как судья" if model.get("role") == "judge" else "Как учёный"
    short_q, ellipsis = _clip(question, 120)
    name = model.get("name") or ""
    return (
        f"{role_label} ({name}){cite}: по вопросу «{short_q}{ellipsis}» — "
        "ключевой вывод опирается на доступные аргументы конференции. "
        "Это демонстрационный ответ без реального API."
    )


def mock_reasoning(question: str, model: Json) -> str:
    short_q, ellipsis = _clip(question, 80)
    if model.get("role") == "judge":
        return (
            f"Сверяю позиции учёных по «{short_q}{ellipsis}». "
            "Ищу пересечение аргументов, отмечаю расхождения, формулирую сжатый вердикт."
        )
    name = model.get("name") or ""
    return (
        f"Разбираю вопрос «{short_q}{ellipsis}» с позиции {name}: "
        "выделяю допущения, слабые места и что стоит передать судье."
    )
