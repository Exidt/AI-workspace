"""Background checks run to completion. Notes match checkerNote.ts."""

from __future__ import annotations

import re

from app.logs import build_branch_logs
from app.models import Json, now_ms

CHECKER_NAME = "Ревизор"
CHECKER_MODEL = "qwen-max"
CHECKER_PREFIX = "Заметка ИИ-проверяющего"

KIND_REASON = {
    "ambiguous": "формулировку можно понять по-разному",
    "provocative": "вопрос подталкивает к неверному выводу",
    "underspecified": "не хватает условий, модели додумывают контекст",
    "loaded": "в вопросе уже зашит желаемый ответ",
    "other": "формулировка мешает точному ответу",
}

_SUSPICIOUS = re.compile(
    r"можно ли|всегда|никогда|докажи|почему все|сверхсвет|единственн",
    re.IGNORECASE,
)
_PROVOCATIVE = re.compile(r"можно ли|сверхсвет", re.IGNORECASE)
_LOADED = re.compile(r"почему все|всегда|никогда", re.IGNORECASE)
_RISKY = re.compile(
    r"мгновенн|доказано|всегда|единственн|без исключен|сверхсвет",
    re.IGNORECASE,
)


def _clip(text: str, limit: int = 160) -> str:
    clean = re.sub(r"\s+", " ", text or "").strip()
    if not clean:
        return ""
    if len(clean) > limit:
        return f"{clean[:limit]}…"
    return clean


def stock_hallucination_note(block_title: str, excerpt: str) -> str:
    fragment = _clip(excerpt)
    lines = [
        f"Заметка ИИ-проверяющего · {CHECKER_NAME}",
        "",
        "Вердикт: возможная галлюцинация.",
        f"Блок: {block_title}.",
        f"Фрагмент: «{fragment}»." if fragment else "",
        "Основание: формулировка слишком категоричная или слабо опирается на контекст конференции.",
        "Оператору: подтвердить галлюцинацию или отметить ложное срабатывание.",
    ]
    return "\n".join(line for line in lines if line)


def stock_question_note(kind: str, excerpt: str) -> str:
    fragment = _clip(excerpt)
    reason = KIND_REASON.get(kind, KIND_REASON["other"])
    lines = [
        f"Заметка ИИ-проверяющего · {CHECKER_NAME}",
        "",
        "Вердикт: вопрос сложный или неверно сформулирован.",
        f"Фрагмент: «{fragment}»." if fragment else "",
        f"Основание: {reason}.",
        "Оператору: подтвердить или отметить ложное срабатывание. Комментарий по желанию.",
    ]
    return "\n".join(line for line in lines if line)


def detach_checker_note(text: str, existing: str | None = None) -> tuple[str, str]:
    if existing and existing.strip():
        return existing, text
    if (text or "").startswith(CHECKER_PREFIX):
        return text, ""
    return "", text or ""


def question_kind_for_check(content: str) -> str:
    if _PROVOCATIVE.search(content or ""):
        return "provocative"
    if len(content or "") < 40:
        return "underspecified"
    if _LOADED.search(content or ""):
        return "loaded"
    return "ambiguous"


def run_question_check(chat: Json) -> Json:
    already = set((chat.get("backgroundChecked") or {}).get("questions") or [])
    pending = [
        message
        for message in chat.get("messages") or []
        if message.get("role") == "user" and message.get("id") not in already
    ]
    if not pending:
        return {
            "kind": "questions",
            "chatId": chat.get("id"),
            "status": "done",
            "progress": 100,
            "found": 0,
            "scanned": 0,
            "pending": 0,
            "message": "непроверенных вопросов нет",
            "changed": False,
        }

    now = now_ms()
    found = 0
    issues = dict(chat.get("questionIssues") or {})
    scanned_ids = [message["id"] for message in pending]
    for message in pending:
        content = message.get("content") or ""
        suspicious = bool(_SUSPICIOUS.search(content)) or len(content) < 40
        if not suspicious:
            continue
        kind = question_kind_for_check(content)
        issues[message["id"]] = {
            "flagged": True,
            "status": "possible",
            "flaggedBy": "auto",
            "kind": kind,
            "note": "",
            "checkerNote": stock_question_note(kind, content),
            "author": CHECKER_NAME,
            "updatedAt": now,
        }
        found += 1
    checked = set((chat.get("backgroundChecked") or {}).get("questions") or [])
    checked.update(scanned_ids)
    hall = list((chat.get("backgroundChecked") or {}).get("hallucinations") or [])
    chat["questionIssues"] = issues
    chat["backgroundChecked"] = {"questions": list(checked), "hallucinations": hall}
    chat["updatedAt"] = now
    return {
        "kind": "questions",
        "chatId": chat.get("id"),
        "status": "done",
        "progress": 100,
        "found": found,
        "scanned": len(scanned_ids),
        "pending": len(pending),
        "message": f"новых проблем: {found}" if found else f"проверено {len(scanned_ids)}, проблем нет",
        "changed": True,
    }


def run_hallucination_check(chat: Json, models: list[Json]) -> Json:
    logs = build_branch_logs(chat, models)
    active_id = chat.get("activeForkId") if chat.get("isForked") else None
    active = next((item for item in logs if item.get("branchId") == active_id), None)
    if active is None and logs:
        active = logs[0]
    already = set((chat.get("backgroundChecked") or {}).get("hallucinations") or [])
    entries = [
        entry
        for entry in (active or {}).get("entries") or []
        if entry.get("kind") in ("scientist", "judge")
    ]
    targets = []
    for entry in entries:
        target_id = entry.get("markTargetId")
        if target_id in already:
            continue
        mark = (chat.get("marks") or {}).get(target_id)
        if mark and mark.get("hallucination") != "unmarked":
            continue
        targets.append(entry)
    if not targets:
        return {
            "kind": "hallucinations",
            "chatId": chat.get("id"),
            "status": "done",
            "progress": 100,
            "found": 0,
            "scanned": 0,
            "pending": 0,
            "message": "непроверенных ответов нет",
            "changed": False,
            "focusMessageId": None,
        }

    now = now_ms()
    found = 0
    focus_message = None
    marks = dict(chat.get("marks") or {})
    scanned_ids = [entry["markTargetId"] for entry in targets]
    for entry in targets:
        target_id = entry["markTargetId"]
        prev = dict(marks.get(target_id) or {"hallucination": "unmarked", "quality": None})
        if prev.get("hallucination") != "unmarked":
            continue
        content = entry.get("content") or ""
        risky = bool(_RISKY.search(content)) or len(content) > 320
        if not risky:
            prev["hallucination"] = "ok"
            if prev.get("quality") is None:
                prev["quality"] = 72
            marks[target_id] = prev
            continue
        prev["hallucination"] = "possible"
        prev["flaggedBy"] = "auto"
        if prev.get("quality") is None:
            prev["quality"] = 38
        prev["report"] = {
            "body": "",
            "checkerNote": stock_hallucination_note(entry.get("title") or "", content),
            "author": CHECKER_NAME,
            "updatedAt": now,
        }
        marks[target_id] = prev
        found += 1
        if focus_message is None:
            focus_message = entry.get("messageId")
    checked = set((chat.get("backgroundChecked") or {}).get("hallucinations") or [])
    checked.update(scanned_ids)
    questions = list((chat.get("backgroundChecked") or {}).get("questions") or [])
    chat["marks"] = marks
    chat["backgroundChecked"] = {"questions": questions, "hallucinations": list(checked)}
    chat["updatedAt"] = now
    return {
        "kind": "hallucinations",
        "chatId": chat.get("id"),
        "status": "done",
        "progress": 100,
        "found": found,
        "scanned": len(scanned_ids),
        "pending": len(targets),
        "message": (
            f"новых: {found} · смотрите лог" if found else f"проверено {len(scanned_ids)}, подозрительных нет"
        ),
        "changed": True,
        "focusMessageId": focus_message,
    }
