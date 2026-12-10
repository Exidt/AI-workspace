"""Disk format version 1: json для модели, txt для чтения, база галлюцинаций."""

from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from app.config import FOLDER_NAME
from app.models import Json, disk_model

MOSCOW = ZoneInfo("Europe/Moscow")


class DatabaseError(Exception):
    def __init__(self, message: str, code: str | None = None):
        super().__init__(message)
        self.code = code


def database_root() -> str | None:
    """Folder for json/database.json.

    Production: Windows uses E:\\AI DATA BASE, Linux uses /mnt/e/AI DATA BASE when
    that mount exists. Tests set AI_DATABASE_ROOT to a temp directory so they
    never touch the operator's real database and do not need drive E:.
    """
    override = os.environ.get("AI_DATABASE_ROOT", "").strip()
    if override:
        return override
    if os.name == "nt":
        return os.path.join("E:\\", FOLDER_NAME)
    if os.path.isdir("/mnt/e"):
        return os.path.join("/mnt/e", FOLDER_NAME)
    return None


def stamp(ts) -> str:
    if not ts:
        return "—"
    try:
        moment = datetime.fromtimestamp(float(ts) / 1000, tz=MOSCOW)
        return moment.strftime("%d.%m.%Y, %H:%M")
    except (OSError, OverflowError, ValueError):
        return str(ts)


def file_safe(title, id_) -> str:
    base = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(title or "чат"))
    base = re.sub(r"\s+", " ", base).strip()[:80]
    return f"{base or 'чат'} - {id_}.txt"


def dumps(payload) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _role_line(message: Json, models: list[Json]) -> str:
    if message.get("role") == "user":
        return "Вопрос оператора"
    model = next((item for item in models if item.get("id") == message.get("modelId")), None)
    who = (model or {}).get("name") or "Модель"
    if message.get("modelRole") == "judge":
        return f"Ответ судьи · {who}"
    if message.get("modelRole") == "scientist":
        return f"Ответ учёного · {who}"
    return f"Ответ · {who}"


def _chat_text(chat: Json, conference_name: str, models: list[Json]) -> str:
    lines = [
        chat.get("title") or "",
        f"Конференция: {conference_name}",
        f"Создан: {stamp(chat.get('createdAt'))}",
        f"Обновлён: {stamp(chat.get('updatedAt'))}",
    ]
    if chat.get("deletedAt"):
        lines.append(f"В корзине с: {stamp(chat.get('deletedAt'))}")
    lines.append("")
    messages = sorted(chat.get("messages") or [], key=lambda item: item.get("timestamp") or 0)
    if not messages:
        lines.append("Сообщений нет.")
    for message in messages:
        lines.append(f"--- {stamp(message.get('timestamp'))} · {_role_line(message, models)} ---")
        lines.append(message.get("content") or "")
        mark = (chat.get("marks") or {}).get(message.get("id"))
        if mark and mark.get("hallucination") not in (None, "", "unmarked", "ok"):
            who = ""
            if mark.get("flaggedBy"):
                who = f" · {'ИИ' if mark.get('flaggedBy') == 'auto' else 'оператор'}"
            lines.append(f"Отметка: {mark.get('hallucination')}{who}")
            note = ((mark.get("report") or {}).get("checkerNote") or "")
            if note:
                lines.append("Заметка ИИ: " + re.sub(r"\s+", " ", note))
            body = (mark.get("report") or {}).get("body") or ""
            if body:
                lines.append(f"Комментарий: {body}")
        issue = (chat.get("questionIssues") or {}).get(message.get("id"))
        if issue and (issue.get("flagged") or issue.get("status") == "false"):
            status = issue.get("status") or ("possible" if issue.get("flagged") else "false")
            who = ""
            if issue.get("flaggedBy"):
                who = f" · {'ИИ' if issue.get('flaggedBy') == 'auto' else 'оператор'}"
            lines.append(f"Вопрос: {status}{who}")
            if issue.get("checkerNote"):
                lines.append("Заметка ИИ: " + re.sub(r"\s+", " ", issue.get("checkerNote") or ""))
            if issue.get("note"):
                lines.append(f"Комментарий: {issue.get('note')}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _conference_for_disk(conference: Json) -> Json:
    return {key: value for key, value in conference.items() if key != "apiKeys"}


def build_database_snapshot(snapshot: Json) -> Json:
    """Машиночитаемая база — её читает модель и восстановление. Один файл json/database.json."""
    conferences = snapshot.get("conferences") or []
    models = snapshot.get("models") or []
    chats = snapshot.get("chats") or []
    return {
        "name": FOLDER_NAME,
        "version": 1,
        "updatedAt": iso_now(),
        "conferences": [_conference_for_disk(item) for item in conferences],
        "models": [disk_model(item) for item in models],
        "chats": chats,
    }


def build_database_files(snapshot: Json) -> Json:
    from app.folders import collect_hallucination_cases

    conferences = snapshot.get("conferences") or []
    models = snapshot.get("models") or []
    chats = snapshot.get("chats") or []
    names = {item.get("id"): item.get("name") for item in conferences}
    database = build_database_snapshot(snapshot)
    updated_at = database["updatedAt"]
    files: list[Json] = []
    index = [
        "AI DATA BASE",
        f"Обновлено: {stamp(int(datetime.now(tz=timezone.utc).timestamp() * 1000))}",
        "",
        "Если сайт пустой: кнопка диска → «Восстановить».",
        "Читать чаты: папка txt. Для модели: json/database.json.",
        "Каждое сообщение отдельно: папка messages.",
        "Маркнутые галлюцинации, контекст до метки и ответы: папка hallucination-base.",
        "",
        "Чаты",
        "",
    ]

    def write_chat(chat: Json) -> tuple[str, str]:
        filename = file_safe(chat.get("title"), chat.get("id"))
        if chat.get("conferenceId"):
            conference = names.get(chat.get("conferenceId")) or chat.get("conferenceId")
        else:
            conference = "Несортированные"
        files.append({"path": f"json/chats/{chat.get('id')}.json", "text": dumps(chat)})
        for message in chat.get("messages") or []:
            files.append(
                {
                    "path": f"messages/{chat.get('id')}/{message.get('id')}.json",
                    "text": dumps(
                        {
                            "chatId": chat.get("id"),
                            "chatTitle": chat.get("title"),
                            "conferenceId": chat.get("conferenceId"),
                            "message": message,
                        }
                    ),
                }
            )
        files.append({"path": f"txt/{filename}", "text": _chat_text(chat, conference, models)})
        return filename, conference

    for chat in chats:
        if chat.get("deletedAt"):
            continue
        filename, conference = write_chat(chat)
        index.extend(
            [
                f"- {chat.get('title')}",
                f"  {conference} · {stamp(chat.get('updatedAt'))}",
                f"  txt/{filename}",
                "",
            ]
        )
    trashed = [chat for chat in chats if chat.get("deletedAt")]
    if trashed:
        index.extend(["Корзина", ""])
        for chat in trashed:
            filename, _conference = write_chat(chat)
            index.extend([f"- {chat.get('title')}", f"  txt/{filename}", ""])

    cases = collect_hallucination_cases(chats, models)
    hall_index = [
        "База галлюцинаций",
        f"Случаев: {len(cases)}",
        "Полный контекст — в файле чата, не в копии случая.",
        "",
    ]
    for item in cases:
        label = _kind_label(item.get("kind"))
        filename = file_safe(f"{item.get('chatTitle')} {label}", str(item.get("id") or "").replace(":", "-"))
        files.append({"path": f"hallucination-base/txt/{filename}", "text": _case_text(item)})
        hall_index.extend(
            [
                f"- {item.get('timeLabel')} · {item.get('chatTitle')}",
                f"  {label} · {item.get('modelName')}",
                f"  {filename}",
                "",
            ]
        )
    files.append({"path": "hallucination-base/txt/index.txt", "text": "\n".join(hall_index) + "\n"})
    files.append(
        {
            "path": "hallucination-base/json/cases.json",
            "text": dumps({"updatedAt": updated_at, "cases": cases}),
        }
    )
    index.extend(["", f"База галлюцинаций: {len(cases)} случаев", "hallucination-base/txt/index.txt", ""])
    index.append("Для модели: json/database.json")
    files.append({"path": "txt/index.txt", "text": "\n".join(index) + "\n"})
    files.append({"path": "json/database.json", "text": dumps(database)})
    return {"files": files, "updatedAt": updated_at, "chats": len(chats)}


def _kind_label(kind: str | None) -> str:
    if kind == "hallucination":
        return "подтверждена"
    if kind == "possible":
        return "на проверке"
    return "ложное срабатывание"


def _case_text(item: Json) -> str:
    lines = [
        "База галлюцинаций",
        item.get("chatTitle") or "",
        f"Время метки: {item.get('timeLabel')}",
        f"Метка: {_kind_label(item.get('kind'))} · {'оператор' if item.get('source') == 'operator' else 'ИИ'}",
        f"Модель: {item.get('modelName')} · {'судья' if item.get('modelRole') == 'judge' else 'учёный'}",
        "",
        "Вопрос",
        item.get("question") or "—",
        (
            f"До первой галлюцинации: {item.get('questionsUntil')} вопросов включительно, "
            f"≈{item.get('tokensUntil')} токенов до неё, галлюцинаций {item.get('hallucinations') if item.get('hallucinations') is not None else ''}"
        ),
        "",
        "Полный контекст — чат целиком:",
        item.get("chatFile") or "",
    ]
    return "\n".join(lines).rstrip() + "\n"


def _write_text(path: str, text: str, attempts: int = 4) -> None:
    """Запись файла с повторами: на диске файл может быть временно занят (антивирус, синхронизация)."""
    last: OSError | None = None
    for index in range(attempts):
        try:
            Path(path).write_text(text, encoding="utf-8")
            return
        except OSError as exc:
            last = exc
            time.sleep(0.08 * (index + 1))
    if last:
        raise last
    raise OSError(f"не удалось записать {path}")


def _file_rank(path: str) -> int:
    """json/database.json пишем первым, остальные json — раньше txt."""
    if path == "json/database.json":
        return 0
    return 1 if path.startswith("json/") else 2


# Полные экспорты (txt/messages) сериализуются между собой; быстрая запись json их не ждёт.
_EXPORT_LOCK = threading.Lock()


def _write_files(root: str, files: list[Json]) -> list[str]:
    """Пишет файлы (json первыми). Удаляет устаревшие txt. Возвращает ошибки записи для json/."""
    txt_dir = os.path.join(root, "txt")
    os.makedirs(os.path.join(root, "json"), exist_ok=True)
    os.makedirs(txt_dir, exist_ok=True)
    for stale_dir in (txt_dir, os.path.join(root, "hallucination-base", "txt")):
        if not os.path.isdir(stale_dir):
            continue
        for name in os.listdir(stale_dir):
            if not name.endswith(".txt"):
                continue
            try:
                os.remove(os.path.join(stale_dir, name))
            except OSError:
                pass
    # Сначала машиночитаемая база (метки галлюцинаций), затем текстовые экспорты:
    # отметки сохраняются даже если какой-то txt временно заблокирован.
    ordered = sorted(files, key=lambda item: _file_rank(str(item["path"])))
    critical: list[str] = []
    for file in ordered:
        full = os.path.join(root, *str(file["path"]).split("/"))
        try:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            _write_text(full, file["text"])
        except OSError as exc:
            if str(file["path"]).startswith("json/"):
                critical.append(f"{file['path']}: {exc}")
    return critical


def write_database_json(snapshot: Json) -> Json:
    """Быстрая запись авторитетной базы: только json/database.json. Без полного экспорта."""
    root = database_root()
    if not root:
        raise DatabaseError("Диск E не подключён. База пишется в E:\\AI DATA BASE", "NO_DISK_E")
    database = build_database_snapshot(snapshot)
    target = os.path.join(root, "json", "database.json")
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        _write_text(target, dumps(database))
    except OSError as exc:
        raise DatabaseError(f"json/database.json: {exc}", "WRITE_FAILED") from exc
    return {"root": root, "chats": len(database.get("chats") or []), "updatedAt": database["updatedAt"]}


def write_exports(snapshot: Json, root: str | None = None) -> Json:
    """Полный текстовый экспорт (txt/messages/hallucination-base). json/database.json не трогает.

    root is captured when the export is queued. A later change of AI_DATABASE_ROOT
    must not redirect this write onto the operator's real database.
    """
    if root is None:
        root = database_root()
    if not root:
        raise DatabaseError("Диск E не подключён. База пишется в E:\\AI DATA BASE", "NO_DISK_E")
    built = build_database_files(snapshot)
    files = [item for item in built["files"] if str(item["path"]) != "json/database.json"]
    with _EXPORT_LOCK:
        critical = _write_files(root, files)
    if critical:
        raise DatabaseError("Не сохранено: " + "; ".join(critical[:3]), "WRITE_FAILED")
    return {"root": root, "chats": built["chats"], "updatedAt": built["updatedAt"]}


def write_ai_database(snapshot: Json) -> Json:
    """Полная запись: json/database.json и все текстовые экспорты."""
    root = database_root()
    if not root:
        raise DatabaseError("Диск E не подключён. База пишется в E:\\AI DATA BASE", "NO_DISK_E")
    built = build_database_files(snapshot)
    with _EXPORT_LOCK:
        critical = _write_files(root, built["files"])
    if critical:
        raise DatabaseError("Не сохранено: " + "; ".join(critical[:3]), "WRITE_FAILED")
    return {"root": root, "chats": built["chats"], "updatedAt": built["updatedAt"]}


def _read_json(path: str):
    return json.loads(Path(path).read_text(encoding="utf-8") or "{}")


def _load_from_root(root: str) -> tuple[list | None, list | None, list | None]:
    chats = None
    conferences = None
    models = None
    explicit_empty = False
    database_path = os.path.join(root, "json", "database.json")
    if os.path.isfile(database_path):
        try:
            raw = _read_json(database_path)
            if isinstance(raw, dict):
                if isinstance(raw.get("conferences"), list):
                    conferences = raw["conferences"]
                if isinstance(raw.get("models"), list):
                    models = raw["models"]
                if isinstance(raw.get("chats"), list):
                    if raw["chats"]:
                        chats = raw["chats"]
                    else:
                        explicit_empty = True
                        chats = []
        except (OSError, json.JSONDecodeError):
            chats = None
    if not chats and not explicit_empty:
        folder = os.path.join(root, "json", "chats")
        loaded = []
        if os.path.isdir(folder):
            try:
                for name in os.listdir(folder):
                    if name.endswith(".json"):
                        loaded.append(_read_json(os.path.join(folder, name)))
            except (OSError, json.JSONDecodeError):
                loaded = []
        if loaded:
            chats = loaded
    if not chats and not explicit_empty:
        messages_root = os.path.join(root, "messages")
        by_chat: dict[str, Json] = {}
        if os.path.isdir(messages_root):
            for chat_id in os.listdir(messages_root):
                folder = os.path.join(messages_root, chat_id)
                if not os.path.isdir(folder):
                    continue
                for name in os.listdir(folder):
                    if not name.endswith(".json"):
                        continue
                    try:
                        row = _read_json(os.path.join(folder, name))
                    except (OSError, json.JSONDecodeError):
                        continue
                    item_id = row.get("chatId") or chat_id
                    bucket = by_chat.setdefault(
                        item_id,
                        {
                            "title": row.get("chatTitle") or item_id,
                            "conferenceId": row.get("conferenceId"),
                            "messages": [],
                        },
                    )
                    if row.get("message"):
                        bucket["messages"].append(row["message"])
        if by_chat:
            from app.models import now_ms

            moment = now_ms()
            chats = [
                {
                    "id": item_id,
                    "title": bucket["title"],
                    "conferenceId": bucket["conferenceId"],
                    "messages": bucket["messages"],
                    "viewMode": "compact",
                    "modelIds": [],
                    "createdAt": moment,
                    "updatedAt": moment,
                }
                for item_id, bucket in by_chat.items()
            ]
    return chats, conferences, models


def enrich_models(raw_models: list | None) -> list[Json]:
    from app.seed import MOCK_MODELS

    catalog = {item["id"]: item for item in MOCK_MODELS}
    if raw_models is None:
        return [dict(item) for item in MOCK_MODELS]
    if not raw_models:
        return []
    enriched = []
    for model in raw_models:
        item = dict(model)
        seed = catalog.get(item.get("id")) or {}
        if "systemPrompt" not in item:
            item["systemPrompt"] = seed.get("systemPrompt") or ""
        elif item.get("systemPrompt") is None:
            item["systemPrompt"] = ""
        if not item.get("color"):
            item["color"] = seed.get("color") or "#3b82f6"
        if "isCrossProvider" not in item and seed.get("isCrossProvider"):
            item["isCrossProvider"] = True
        enriched.append(item)
    return enriched


def prepare_conferences(raw: list | None) -> list[Json]:
    from app.seed import seed_conferences

    if raw is None:
        conferences = seed_conferences()
    else:
        conferences = [dict(item) for item in raw]
    for conference in conferences:
        conference["apiKeys"] = {}
    return conferences


def load_workspace() -> Json:
    """Same order as restoreDatabaseFromFolder. Does not write.

    An empty or missing database stays empty. Sample conferences and the
    chat-bench rows are loaded only when the operator posts /workspace/sample.
    """
    root = database_root()
    chats = None
    conferences = None
    models = None
    if root and os.path.isdir(root):
        chats, conferences, models = _load_from_root(root)
    if not chats and conferences is None and models is None:
        return {
            "chats": [],
            "conferences": [],
            "models": [],
            "seeded": False,
            "root": root,
        }
    if conferences is None and chats:
        conferences = prepare_conferences(None)
    else:
        conferences = prepare_conferences(conferences if conferences is not None else [])
    if models is None and chats:
        models = enrich_models(None)
    else:
        models = enrich_models(models if models is not None else [])
    return {
        "chats": chats or [],
        "conferences": conferences,
        "models": models,
        "seeded": False,
        "root": root,
    }
