"""Derived folders. Bug fix calls build_branch_logs with an empty model list, as bugfix.ts does."""

from __future__ import annotations

import re

from app.database import file_safe, stamp
from app.logs import build_branch_logs
from app.models import Json, js_round


def _is_hallucination(kind) -> bool:
    return kind in ("possible", "hallucination")


def until_first_hallucination(chat: Json) -> Json:
    messages = sorted(chat.get("messages") or [], key=lambda item: item.get("timestamp") or 0)
    marks = chat.get("marks") or {}
    hallucinations = sum(
        1 for mark in marks.values() if _is_hallucination((mark or {}).get("hallucination"))
    )
    questions = 0
    chars = 0
    found = False
    for message in messages:
        if message.get("role") == "user":
            questions += 1
            chars += len(message.get("content") or "")
            continue
        reasoning = message.get("conferenceReasoning") or []
        slot = -1
        for index, _entry in enumerate(reasoning):
            mark = marks.get(f"{message.get('id')}::r{index}") or {}
            if slot == -1 and _is_hallucination(mark.get("hallucination")):
                slot = index
        on_message = _is_hallucination((marks.get(message.get("id")) or {}).get("hallucination"))
        if slot >= 0:
            for index in range(slot):
                chars += len((reasoning[index] or {}).get("text") or "")
            found = True
            break
        if on_message:
            if message.get("reasoning"):
                chars += len(message.get("reasoning") or "")
            for entry in reasoning:
                chars += len((entry or {}).get("text") or "")
            found = True
            break
        chars += len(message.get("content") or "")
        if message.get("reasoning"):
            chars += len(message.get("reasoning") or "")
        for entry in reasoning:
            chars += len((entry or {}).get("text") or "")
    return {
        "found": found,
        "questions": questions if found else 0,
        "tokens": max(1, js_round(chars / 3)) if found else 0,
        "hallucinations": hallucinations,
    }


def _marked_piece(message: Json, target_id, models: dict) -> Json:
    text_id = str(target_id)
    if "::r" in text_id:
        raw_index = text_id.split("::r", 1)[1]
        try:
            index = int(raw_index)
        except ValueError:
            index = -1
        reasoning = message.get("conferenceReasoning") or []
        if 0 <= index < len(reasoning):
            entry = reasoning[index] or {}
            model = models.get(entry.get("modelId"))
            return {
                "text": entry.get("text") or "",
                "modelId": entry.get("modelId"),
                "modelName": (model or {}).get("name") or entry.get("label") or "Модель",
                "modelRole": entry.get("modelRole") or (model or {}).get("role") or "scientist",
            }
    model = models.get(message.get("modelId"))
    return {
        "text": message.get("content") or "",
        "modelId": message.get("modelId"),
        "modelName": (model or {}).get("name") or "Модель",
        "modelRole": message.get("modelRole") or (model or {}).get("role") or "scientist",
    }


def collect_hallucination_cases(chats: list[Json], models: list[Json]) -> list[Json]:
    model_map = {item.get("id"): item for item in models or []}
    cases: list[Json] = []
    for chat in chats or []:
        if chat.get("deletedAt"):
            continue
        messages = sorted(chat.get("messages") or [], key=lambda item: item.get("timestamp") or 0)
        for target_id, mark in (chat.get("marks") or {}).items():
            kind = (mark or {}).get("hallucination")
            if kind not in ("possible", "hallucination", "false"):
                continue
            text_id = str(target_id)
            message_id = text_id.split("::", 1)[0] if "::" in text_id else target_id
            index = next((pos for pos, message in enumerate(messages) if message.get("id") == message_id), -1)
            if index < 0:
                continue
            message = messages[index]
            question = ""
            for cursor in range(index, -1, -1):
                if messages[cursor].get("role") == "user":
                    question = messages[cursor].get("content") or ""
                    break
            piece = _marked_piece(message, target_id, model_map)
            until = until_first_hallucination(chat)
            timestamp = (
                message.get("timestamp")
                or (mark.get("report") or {}).get("updatedAt")
                or chat.get("updatedAt")
            )
            cases.append(
                {
                    "id": f"{chat.get('id')}:{target_id}",
                    "chatId": chat.get("id"),
                    "chatTitle": chat.get("title"),
                    "messageId": message_id,
                    "targetId": target_id,
                    "kind": kind,
                    "source": "operator" if mark.get("flaggedBy") == "operator" else "ai",
                    "timestamp": timestamp,
                    "timeLabel": stamp(timestamp),
                    "question": question,
                    "markedText": piece["text"],
                    "modelId": piece["modelId"],
                    "modelName": piece["modelName"],
                    "modelRole": piece["modelRole"],
                    "checkerNote": ((mark.get("report") or {}).get("checkerNote") or "").strip(),
                    "operatorNote": ((mark.get("report") or {}).get("body") or "").strip(),
                    "chatFile": f"txt/{file_safe(chat.get('title'), chat.get('id'))}",
                    "questionsUntil": until["questions"],
                    "tokensUntil": until["tokens"],
                    "hallucinations": until["hallucinations"],
                }
            )
    cases.sort(key=lambda item: (-(item.get("timestamp") or 0), str(item.get("id"))))
    return cases


def group_hallucination_chats(cases: list[Json]) -> list[tuple[str, list[Json]]]:
    groups: dict[str, list[Json]] = {}
    for item in cases:
        groups.setdefault(item.get("chatId"), []).append(item)
    rows = list(groups.items())
    rows.sort(key=lambda pair: -((pair[1][0].get("timestamp") or 0) if pair[1] else 0))
    return rows


def _first_line(text: str) -> str:
    found = None
    for part in (text or "").split("\n"):
        trimmed = part.strip()
        if trimmed and not trimmed.startswith("Заметка ИИ-проверяющего"):
            found = trimmed
            break
    source = found if found is not None else (text or "")
    return re.sub(r"\s+", " ", source)[:96]


def _by_time(items: list[Json]) -> list[Json]:
    return sorted(items, key=lambda item: (-(item.get("timestamp") or 0), str(item.get("id"))))


def list_bugfix_folders(chats: list[Json]) -> Json:
    false_alarms: list[Json] = []
    by_ai: list[Json] = []
    by_operator: list[Json] = []
    for chat in chats:
        if chat.get("deletedAt"):
            continue
        time_by_message = {message.get("id"): message.get("timestamp") for message in chat.get("messages") or []}
        text_by_message = {message.get("id"): message.get("content") or "" for message in chat.get("messages") or []}
        logs = build_branch_logs(chat, [])
        title_by_target: dict[str, str] = {}
        text_by_target: dict[str, str] = {}
        for log in logs:
            for entry in log.get("entries") or []:
                title_by_target[entry.get("markTargetId")] = entry.get("title") or ""
                text_by_target[entry.get("markTargetId")] = entry.get("content") or ""
        for target_id, mark in (chat.get("marks") or {}).items():
            kind = mark.get("hallucination")
            if kind not in ("possible", "hallucination", "false"):
                continue
            message_id = str(target_id).split("::", 1)[0] if "::" in str(target_id) else target_id
            timestamp = time_by_message.get(message_id) or (mark.get("report") or {}).get("updatedAt") or chat.get("updatedAt")
            note = ((mark.get("report") or {}).get("checkerNote") or (mark.get("report") or {}).get("body") or "").strip()
            source = "operator" if mark.get("flaggedBy") == "operator" else "ai"
            raw = text_by_target.get(target_id) or text_by_message.get(message_id) or title_by_target.get(target_id) or ""
            link = {
                "id": f"{chat.get('id')}:{target_id}",
                "chatId": chat.get("id"),
                "chatTitle": chat.get("title"),
                "messageId": message_id,
                "targetId": target_id,
                "kind": kind,
                "source": source,
                "note": _first_line(note) if note else (title_by_target.get(target_id) or "Сообщение"),
                "excerpt": _first_line(raw) or "Без текста",
                "timestamp": timestamp or 0,
                "timeLabel": stamp(timestamp),
            }
            if kind == "false":
                false_alarms.append(link)
            elif source == "operator":
                by_operator.append(link)
            else:
                by_ai.append(link)
    false_alarms = _by_time(false_alarms)
    by_ai = _by_time(by_ai)
    by_operator = _by_time(by_operator)
    return {
        "falseAlarms": false_alarms,
        "byAi": by_ai,
        "byOperator": by_operator,
        "allHallucinations": _by_time([*by_ai, *by_operator]),
    }


def list_prompt_folders(chats: list[Json]) -> Json:
    false_alarms: list[Json] = []
    by_ai: list[Json] = []
    by_operator: list[Json] = []
    for chat in chats:
        if chat.get("deletedAt"):
            continue
        time_by_message = {message.get("id"): message.get("timestamp") for message in chat.get("messages") or []}
        text_by_message = {message.get("id"): message.get("content") or "" for message in chat.get("messages") or []}
        for message_id, issue in (chat.get("questionIssues") or {}).items():
            status = issue.get("status") or ("possible" if issue.get("flagged") else "false")
            if status not in ("possible", "confirmed", "false"):
                continue
            timestamp = time_by_message.get(message_id) or issue.get("updatedAt") or chat.get("updatedAt")
            source = "operator" if issue.get("flaggedBy") == "operator" else "ai"
            raw = text_by_message.get(message_id) or ""
            note = (issue.get("checkerNote") or issue.get("note") or "").strip()
            link = {
                "id": f"{chat.get('id')}:q:{message_id}",
                "chatId": chat.get("id"),
                "chatTitle": chat.get("title"),
                "messageId": message_id,
                "targetId": message_id,
                "kind": "hallucination" if status == "confirmed" else status,
                "source": source,
                "note": _first_line(note) if note else "Вопрос",
                "excerpt": _first_line(raw) or "Без текста",
                "timestamp": timestamp or 0,
                "timeLabel": stamp(timestamp),
            }
            if status == "false":
                false_alarms.append(link)
            elif source == "operator":
                by_operator.append(link)
            else:
                by_ai.append(link)
    false_alarms = _by_time(false_alarms)
    by_ai = _by_time(by_ai)
    by_operator = _by_time(by_operator)
    return {
        "falseAlarms": false_alarms,
        "byAi": by_ai,
        "byOperator": by_operator,
        "allHallucinations": _by_time([*by_ai, *by_operator]),
    }


def case_label(count: int) -> str:
    mod10 = count % 10
    mod100 = count % 100
    if mod10 == 1 and mod100 != 11:
        return f"{count} случай"
    if 2 <= mod10 <= 4 and (mod100 < 12 or mod100 > 14):
        return f"{count} случая"
    return f"{count} случаев"


def question_label(count: int) -> str:
    mod10 = count % 10
    mod100 = count % 100
    if mod10 == 1 and mod100 != 11:
        return f"{count} вопрос"
    if 2 <= mod10 <= 4 and (mod100 < 12 or mod100 > 14):
        return f"{count} вопроса"
    return f"{count} вопросов"


def format_token_count(value: int) -> str:
    if value >= 1000:
        thousands = value / 1000
        if thousands >= 10:
            return f"{js_round(thousands)}k"
        return f"{thousands:.1f}k"
    return str(value)
