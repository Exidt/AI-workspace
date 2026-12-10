"""Branch logs. Target ids must match logs.ts, including msg::rN."""

from __future__ import annotations

from app.database import stamp
from app.models import Json

format_msg_time = stamp


def empty_mark() -> Json:
    return {"hallucination": "unmarked", "quality": None}


def get_mark(chat: Json, target_id: str) -> Json:
    marks = chat.get("marks") or {}
    found = marks.get(target_id)
    return dict(found) if found else empty_mark()


def mark_targets_for_message(chat: Json, message_id: str) -> list[str]:
    root = message_id.split("::", 1)[0] if "::" in message_id else message_id
    keys = list((chat.get("marks") or {}).keys())
    related = [key for key in keys if key == root or key.startswith(f"{root}::")]
    if root not in related:
        related.insert(0, root)
    return related


def resolve_hall_target(chat: Json, preferred_id: str) -> str:
    preferred = get_mark(chat, preferred_id)
    if preferred.get("hallucination") in ("hallucination", "possible", "false"):
        return preferred_id
    related = mark_targets_for_message(chat, preferred_id)
    for target_id in related:
        if get_mark(chat, target_id).get("hallucination") == "hallucination":
            return target_id
    for target_id in related:
        if get_mark(chat, target_id).get("hallucination") == "possible":
            return target_id
    for target_id in related:
        if get_mark(chat, target_id).get("hallucination") == "false":
            return target_id
    return preferred_id


def model_title(models: list[Json], model_id: str | None, fallback: str = "Модель") -> str:
    model = next((item for item in models if model_id and item.get("id") == model_id), None)
    if not model:
        return fallback
    role = "судья" if model.get("role") == "judge" else "учёный"
    return f"{model.get('name')} · {role}"


def build_entries_for_messages(models: list[Json], messages: list[Json]) -> list[Json]:
    entries: list[Json] = []
    for message in messages:
        if message.get("role") == "user":
            entries.append(
                {
                    "id": f"le-{message.get('id')}",
                    "messageId": message.get("id"),
                    "kind": "user",
                    "title": "Вопрос оператора",
                    "content": message.get("content") or "",
                    "timestamp": message.get("timestamp") or 0,
                    "markTargetId": message.get("id"),
                }
            )
            continue
        if message.get("role") != "assistant":
            continue
        reasoning = message.get("conferenceReasoning") or []
        if reasoning:
            for index, entry in enumerate(reasoning):
                kind = "judge" if entry.get("modelRole") == "judge" else "scientist"
                target_id = f"{message.get('id')}::r{index}"
                if kind == "judge":
                    title = f"Ход мыслей судьи · {model_title(models, entry.get('modelId'))}"
                else:
                    fallback = entry.get("label") or f"учёный {index + 1}"
                    title = f"Ответ ИИ · {model_title(models, entry.get('modelId'), fallback)}"
                entries.append(
                    {
                        "id": f"le-{target_id}",
                        "messageId": message.get("id"),
                        "kind": kind,
                        "modelId": entry.get("modelId"),
                        "modelRole": entry.get("modelRole"),
                        "title": title,
                        "content": entry.get("text") or "",
                        "timestamp": (message.get("timestamp") or 0) + index,
                        "markTargetId": target_id,
                    }
                )
            entries.append(
                {
                    "id": f"le-{message.get('id')}-final",
                    "messageId": message.get("id"),
                    "kind": "judge",
                    "modelId": message.get("modelId"),
                    "modelRole": "judge",
                    "title": f"Итог судьи · {model_title(models, message.get('modelId'))}",
                    "content": message.get("content") or "",
                    "timestamp": (message.get("timestamp") or 0) + 100,
                    "markTargetId": message.get("id"),
                }
            )
            continue
        kind = "judge" if message.get("modelRole") == "judge" else "scientist"
        if message.get("reasoning"):
            body = f"{message.get('reasoning')}\n\n—\n\n{message.get('content') or ''}"
        else:
            body = message.get("content") or ""
        if kind == "judge":
            title = f"Ответ судьи · {model_title(models, message.get('modelId'))}"
        else:
            title = f"Ответ ИИ · {model_title(models, message.get('modelId'))}"
        entries.append(
            {
                "id": f"le-{message.get('id')}",
                "messageId": message.get("id"),
                "kind": kind,
                "modelId": message.get("modelId"),
                "modelRole": message.get("modelRole"),
                "title": title,
                "content": body,
                "timestamp": message.get("timestamp") or 0,
                "markTargetId": message.get("id"),
            }
        )
    return entries


def build_branch_logs(chat: Json, models: list[Json]) -> list[Json]:
    forks = chat.get("forks") or []
    if chat.get("isForked") and forks:
        logs = []
        for fork in forks:
            ids = set(fork.get("messageIds") or [])
            messages = [
                message
                for message in chat.get("messages") or []
                if not message.get("branchId") or message.get("branchId") == fork.get("id") or message.get("id") in ids
            ]
            logs.append(
                {
                    "id": f"log-{chat.get('id')}-{fork.get('id')}",
                    "chatId": chat.get("id"),
                    "branchId": fork.get("id"),
                    "branchName": fork.get("name"),
                    "entries": build_entries_for_messages(models, messages),
                    "updatedAt": chat.get("updatedAt"),
                }
            )
        return logs
    return [
        {
            "id": f"log-{chat.get('id')}-main",
            "chatId": chat.get("id"),
            "branchId": None,
            "branchName": "Основная ветка",
            "entries": build_entries_for_messages(models, chat.get("messages") or []),
            "updatedAt": chat.get("updatedAt"),
        }
    ]


def iter_assistant_entries(chat: Json, models: list[Json]):
    """Scientist and judge targets in every branch of this chat, once each."""
    seen: set[str] = set()
    for log in build_branch_logs(chat, models):
        for entry in log.get("entries") or []:
            if entry.get("kind") not in ("scientist", "judge"):
                continue
            target_id = entry.get("markTargetId")
            if not target_id or target_id in seen:
                continue
            seen.add(target_id)
            yield entry


def count_hall_kind(chat: Json, models: list[Json], flag: str) -> int:
    return sum(
        1
        for entry in iter_assistant_entries(chat, models)
        if get_mark(chat, entry.get("markTargetId")).get("hallucination") == flag
    )


def active_mark_ids(chat: Json, models: list[Json]) -> set[str]:
    log = _active_log(chat, models)
    return {entry.get("markTargetId") for entry in (log or {}).get("entries") or []}


def _active_log(chat: Json, models: list[Json]) -> Json | None:
    logs = build_branch_logs(chat, models)
    active_id = chat.get("activeForkId") if chat.get("isForked") else None
    found = next((item for item in logs if item.get("branchId") == active_id), None)
    if found is None and logs:
        return logs[0]
    return found


def list_hall_flags(chat: Json, models: list[Json], flag: str) -> list[Json]:
    log = _active_log(chat, models)
    if not log:
        return []
    return [
        entry
        for entry in log.get("entries") or []
        if get_mark(chat, entry.get("markTargetId")).get("hallucination") == flag
    ]


def list_hallucinations(chat: Json, models: list[Json]) -> list[Json]:
    return list_hall_flags(chat, models, "hallucination")


def list_possible_hallucinations(chat: Json, models: list[Json]) -> list[Json]:
    return list_hall_flags(chat, models, "possible")


def list_false_hallucinations(chat: Json, models: list[Json]) -> list[Json]:
    return list_hall_flags(chat, models, "false")


def list_hall_attention(chat: Json, models: list[Json]) -> list[Json]:
    log = _active_log(chat, models)
    if not log:
        return []
    return [
        entry
        for entry in log.get("entries") or []
        if get_mark(chat, entry.get("markTargetId")).get("hallucination") in ("hallucination", "possible")
    ]
