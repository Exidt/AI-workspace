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


_BUG_KINDS = ("hallucination", "possible")


def _is_bug_mark(mark: Json | None) -> bool:
    return (mark or {}).get("hallucination") in _BUG_KINDS


def marked_bug_count(chat: Json) -> int:
    """Confirmed and possible hallucination marks already stored on this chat."""
    return sum(1 for mark in (chat.get("marks") or {}).values() if _is_bug_mark(mark))


def prior_bugs_before(chat: Json | None, message_id: str | None) -> int:
    """Bug marks on messages that appear before this user message."""
    if not chat or not message_id:
        return 0
    messages = chat.get("messages") or []
    positions = {message.get("id"): index for index, message in enumerate(messages) if message.get("id")}
    here = positions.get(message_id)
    if here is None:
        return 0
    total = 0
    for key, mark in (chat.get("marks") or {}).items():
        if not _is_bug_mark(mark):
            continue
        root = str(key).split("::", 1)[0]
        pos = positions.get(root)
        if pos is not None and pos < here:
            total += 1
    return total


def _bug_class(mark: Json) -> str:
    report = (mark or {}).get("report") or {}
    for source in (mark, report):
        for key in ("bugClass", "class"):
            value = str((source or {}).get(key) or "").strip()
            if value:
                return value
    return ""


def _bug_pattern(mark: Json) -> str:
    report = (mark or {}).get("report") or {}
    text = str(report.get("body") or report.get("checkerNote") or "").strip()
    return re.sub(r"\s+", " ", text).lower()


SIMILAR_BUG_NOTICE = (
    "Больше трёх похожих ошибок. Сделайте компактную копию чата и продолжите в новой вкладке."
)


def similar_bug_limit_reached(chat: Json) -> bool:
    """More than three similar confirmed/possible marks.

    Same class, or the same marked text. With no class, every such mark in the
    chat is one similar set.
    """
    bugs = [mark for mark in (chat.get("marks") or {}).values() if _is_bug_mark(mark)]
    if len(bugs) <= 3:
        return False
    classes = [_bug_class(mark) for mark in bugs]
    if not any(classes):
        return True
    from collections import Counter

    if any(count > 3 for count in Counter(item for item in classes if item).values()):
        return True
    patterns = [_bug_pattern(mark) for mark in bugs]
    if any(count > 3 for count in Counter(item for item in patterns if item).values()):
        return True
    bare = sum(1 for mark in bugs if not _bug_class(mark))
    return bare > 3


def bug_mark_sentence(count: int) -> str:
    if count <= 0:
        return ""
    mod10 = count % 10
    mod100 = count % 100
    if mod10 == 1 and mod100 != 11:
        return f"В этом чате уже отмечена {count} ошибка."
    if 2 <= mod10 <= 4 and not 12 <= mod100 <= 14:
        return f"В этом чате уже отмечены {count} ошибки."
    return f"В этом чате уже отмечено {count} ошибок."


def mock_reply(question: str, model: Json, citation: str | None = None, marked_bugs: int = 0) -> str:
    cite = ""
    if citation:
        short, ellipsis = _clip(citation, 80)
        cite = f" (учитывая цитату: «{short}{ellipsis}»)"
    role_label = "Как судья" if model.get("role") == "judge" else "Как учёный"
    short_q, ellipsis = _clip(question, 120)
    name = model.get("name") or ""
    text = (
        f"{role_label} ({name}){cite}: по вопросу «{short_q}{ellipsis}» — "
        "ключевой вывод опирается на доступные аргументы конференции. "
        "Это демонстрационный ответ без реального API."
    )
    note = bug_mark_sentence(marked_bugs)
    if note:
        text = f"{text} {note}"
    return text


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
