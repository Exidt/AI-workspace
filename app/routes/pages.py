"""HTML pages. The sidebar is on every one of them."""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from markupsafe import Markup

from app.database import MOSCOW, database_root, stamp
from app.folders import case_label, format_token_count, group_hallucination_chats, question_label, until_first_hallucination
from app.mock_replies import prior_bugs_before
from app.logs import (
    build_branch_logs,
    count_hall_kind,
    list_false_hallucinations,
    list_hall_attention,
    list_hallucinations,
    list_possible_hallucinations,
)
from app.models import Json, is_deleted
from app.scores import (
    _slots,
    collect_cases,
    combined_progression,
    expand_rows,
    hallucination_scores,
    optimum_index,
    rank_models,
    rank_on_cases,
)
from app.seed import AVAILABLE_MODELS, BENCHMARK_TASKS, MODEL_COLORS, is_sample_chat
from app.state import workspace

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


def _quote(value) -> str:
    return quote(str(value), safe="")


def provider_label(provider: str | None) -> str:
    return {
        "openai": "OpenAI",
        "anthropic": "Anthropic",
        "google": "Google",
        "qwen": "Qwen",
        "deepseek": "DeepSeek",
    }.get(provider or "", "Custom")


def days_left(deleted_at: int) -> int:
    expires = deleted_at + 30 * 24 * 60 * 60 * 1000
    return max(0, math.ceil((expires - datetime.now().timestamp() * 1000) / (24 * 60 * 60 * 1000)))


def days_left_label(days: int) -> str:
    if days <= 0:
        return "истекает сегодня"
    mod10 = days % 10
    mod100 = days % 100
    if mod10 == 1 and mod100 != 11:
        word = "день"
    elif 2 <= mod10 <= 4 and not 12 <= mod100 <= 14:
        word = "дня"
    else:
        word = "дней"
    return f"ещё {days} {word}"


def _tojson(value) -> Markup:
    """JSON для вставки в <script>/атрибут: без HTML-экранирования кавычек, но с безопасными спецсимволами."""
    text = json.dumps(value, ensure_ascii=False)
    text = text.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e").replace("'", "\\u0027")
    return Markup(text)


templates.env.filters["q"] = _quote
templates.env.filters["tojson"] = _tojson
templates.env.filters["stamp"] = stamp
templates.env.globals["provider_label"] = provider_label
templates.env.globals["question_label"] = question_label
templates.env.globals["case_label"] = case_label
templates.env.globals["days_left_label"] = days_left_label
templates.env.globals["prior_bugs_before"] = prior_bugs_before
templates.env.globals["format_token_count"] = format_token_count
templates.env.globals["until_first"] = until_first_hallucination


def _respond(request: Request, name: str, context: dict):
    context = dict(context)
    context["request"] = request
    try:
        return templates.TemplateResponse(request, name, context)
    except TypeError:
        return templates.TemplateResponse(name, context)


_MONTHS = ["янв.", "февр.", "март", "апр.", "май", "июнь", "июль", "авг.", "сент.", "окт.", "нояб.", "дек."]


def _qcolor(count: int) -> str:
    def mix(start: str, end: str, t: float) -> str:
        def parts(h: str) -> list[int]:
            n = int(h[1:], 16)
            return [(n >> 16) & 255, (n >> 8) & 255, n & 255]

        a, b = parts(start), parts(end)
        c = [round(a[i] + (b[i] - a[i]) * t) for i in range(3)]
        return f"rgb({c[0]}, {c[1]}, {c[2]})"

    if count <= 0:
        return "#ebedf0"
    if count >= 10:
        return "#22c55e"
    if count <= 4:
        return mix("#ebedf0", "#eab308", count / 4)
    return mix("#eab308", "#22c55e", (count - 4) / 6)


def _question_calendar(chats: list[Json]) -> dict:
    by_day: dict[str, list[Json]] = {}
    for chat in chats:
        if is_deleted(chat):
            continue
        per_day: dict[str, Json] = {}
        for message in chat.get("messages") or []:
            if message.get("role") != "user" or not message.get("timestamp"):
                continue
            stamp_day = datetime.fromtimestamp(message["timestamp"] / 1000, tz=MOSCOW)
            key = f"{stamp_day.year}-{stamp_day.month}-{stamp_day.day}"
            row = per_day.get(key)
            if row is None:
                per_day[key] = {"count": 1, "messageId": message.get("id"), "ts": message["timestamp"]}
            else:
                row["count"] += 1
                if message["timestamp"] < row["ts"]:
                    row["ts"] = message["timestamp"]
                    row["messageId"] = message.get("id")
        for key, row in per_day.items():
            by_day.setdefault(key, []).append(
                {
                    "chatId": chat.get("id"),
                    "title": chat.get("title"),
                    "count": row["count"],
                    "messageId": row["messageId"],
                }
            )
    for rows in by_day.values():
        rows.sort(key=lambda item: (-item["count"], item.get("title") or ""))
    today = datetime.now(MOSCOW)
    end = datetime(today.year, today.month, today.day, tzinfo=timezone.utc)
    shift = (end.weekday())  # Monday = 0
    start = end - timedelta(days=shift + 15 * 7)
    weeks = []
    labels = []
    last_month = -1
    cursor = start
    while cursor <= end:
        column = []
        for index in range(7):
            key = f"{cursor.year}-{cursor.month}-{cursor.day}"
            if index == 0 and cursor.month != last_month:
                labels.append({"index": len(weeks), "name": _MONTHS[cursor.month - 1]})
                last_month = cursor.month
            count = sum(item["count"] for item in by_day.get(key, []))
            column.append(
                {
                    "key": key,
                    "count": count,
                    "color": _qcolor(count),
                    "label": cursor.strftime("%d.%m.%Y"),
                }
            )
            cursor += timedelta(days=1)
        weeks.append(column)
    return {"calendar_weeks": weeks, "calendar_labels": labels, "calendar_days": by_day}


def shell_context() -> dict:
    with workspace.lock:
        notice = workspace.notice
        workspace.notice = ""
        derived = workspace.derived()
        groups = []
        for conference in workspace.conferences:
            public = {key: value for key, value in conference.items() if key != "apiKeys"}
            groups.append({"conference": public, "chats": workspace.conference_chats(conference.get("id"))})
        return {
            "groups": groups,
            "unsorted": workspace.unsorted_chats(),
            "trash": workspace.trash_chats(),
            "derived": derived,
            "hall_groups": group_hallucination_chats(derived["cases"]),
            "models": workspace.models,
            "jobs": workspace.background_jobs,
            "notice": notice,
            "db_root": database_root(),
            "db_ok": bool(database_root()),
            "focus_message_id": workspace.focus_message_id,
            "search_query": "",
            "hits": [],
            "active_chat_id": None,
            **_question_calendar(workspace.chats),
        }


def _chat_bundle(chat: Json) -> dict:
    messages = chat.get("messages") or []
    forked = bool(chat.get("isForked") and chat.get("forks"))
    columns = []
    if forked:
        for fork in chat.get("forks") or []:
            ids = set(fork.get("messageIds") or [])
            visible = [
                message
                for message in messages
                if not message.get("branchId") or message.get("branchId") == fork.get("id") or message.get("id") in ids
            ]
            columns.append(
                {
                    "fork": fork,
                    "messages": visible,
                    "active": fork.get("id") == chat.get("activeForkId"),
                }
            )
    rounds = []
    if not forked and chat.get("viewMode") == "expanded":
        current = {"user": None, "scientists": [], "judges": []}
        for message in messages:
            if message.get("role") == "user":
                if current["user"] or current["scientists"] or current["judges"]:
                    rounds.append(current)
                current = {"user": message, "scientists": [], "judges": []}
            elif message.get("modelRole") == "judge":
                current["judges"].append(message)
            else:
                current["scientists"].append(message)
        if current["user"] or current["scientists"] or current["judges"]:
            rounds.append(current)
    days: dict[str, int] = {}
    for message in messages:
        if message.get("role") != "user" or not message.get("timestamp"):
            continue
        label = datetime.fromtimestamp(message["timestamp"] / 1000, tz=MOSCOW).strftime("%d.%m.%Y")
        days[label] = days.get(label, 0) + 1
    # Сквозная нумерация вопросов и ответов: #1, #2, #3… в порядке ленты.
    numbering = {message["id"]: index for index, message in enumerate(messages, 1) if message.get("id")}
    hall_counts = {
        "confirmed": count_hall_kind(chat, workspace.models, "hallucination"),
        "possible": count_hall_kind(chat, workspace.models, "possible"),
        "false": count_hall_kind(chat, workspace.models, "false"),
    }
    # Ошибки нумеруются по порядку в ленте: «первая», «вторая» и т. д.
    error_numbers: dict[str, int] = {}
    for position, entry in enumerate(list_hall_attention(chat, workspace.models), 1):
        target = entry.get("markTargetId")
        if target and target not in error_numbers:
            error_numbers[target] = position
    return {
        "chat": chat,
        "forked": forked,
        "columns": columns,
        "rounds": rounds,
        "messages": messages,
        "numbering": numbering,
        "calendar": list(days.items()),
        "model_map": {item.get("id"): item for item in workspace.models},
        "until": until_first_hallucination(chat),
        "hall_counts": hall_counts,
        "error_numbers": error_numbers,
        "error_total": len(error_numbers),
        "counters": {
            "questions": sum(1 for message in messages if message.get("role") == "user"),
            "answers": sum(1 for message in messages if message.get("role") == "assistant"),
            # Ошибки в ответах — зарегистрированные системой (на проверку) и оператором (подтверждённые).
            "registered": hall_counts["confirmed"] + hall_counts["possible"],
            "confirmed": hall_counts["confirmed"],
            "possible": hall_counts["possible"],
        },
        "question_count": sum(1 for issue in (chat.get("questionIssues") or {}).values() if issue.get("flagged")),
    }


def render_chat(request: Request, chat_id: str, **extra):
    with workspace.lock:
        context = shell_context()
        chat = workspace.chat(chat_id)
        if not chat:
            context["notice"] = context["notice"] or "Чат не найден"
            return _respond(request, "chat.html", {**context, "missing": True, **extra})
        bundle = _chat_bundle(chat)
        report = None
        mode = request.query_params.get("report")
        target = request.query_params.get("target")
        if mode in ("hallucination", "question") and target:
            report = _report_form(chat, mode, target)
        context.update(bundle)
        context.update(_dialog_context(request, f"/chats/{quote(chat_id, safe='')}"))
        context.update(
            {
                "active_chat_id": chat_id,
                "report": report,
                "missing": False,
                "compare_open": request.query_params.get("compare") == "1",
            }
        )
        if extra.get("log_page"):
            logs = build_branch_logs(chat, workspace.models)
            active_id = chat.get("activeForkId") if chat.get("isForked") else None
            active_log = next((item for item in logs if item.get("branchId") == active_id), None) or (logs[0] if logs else None)
            context.update(
                {
                    "logs": logs,
                    "active_log": active_log,
                    "log_possible": list_possible_hallucinations(chat, workspace.models),
                    "log_confirmed": list_hallucinations(chat, workspace.models),
                    "log_false": list_false_hallucinations(chat, workspace.models),
                    "log_attention": list_hall_attention(chat, workspace.models),
                }
            )
        if request.query_params.get("compare") == "1":
            context["compare_rows"] = _compare_rows([chat], workspace.models)
        context.update(extra)
        return _respond(request, "chat.html", context)


def _compare_rows(chats: list[Json], models: list[Json]) -> list[Json]:
    by_id = {item.get("id"): item for item in models}
    rows: dict[str, Json] = {}

    def ensure(model_id: str | None) -> Json:
        key = model_id or "unknown"
        model = by_id.get(model_id)
        row = rows.get(key)
        if row is None:
            row = {
                "id": key,
                "name": (model or {}).get("name") or "Модель",
                "color": (model or {}).get("color") or "#a3a3a3",
                "answers": 0,
                "possible": 0,
                "confirmed": 0,
                "falseMarks": 0,
                "qualitySum": 0,
                "qualityN": 0,
            }
            rows[key] = row
        return row

    for chat in chats:
        if is_deleted(chat):
            continue
        marks = chat.get("marks") or {}
        for message in chat.get("messages") or []:
            if message.get("role") != "assistant":
                continue
            for slot in _slots(message, marks):
                row = ensure(slot.get("modelId"))
                row["answers"] += 1
                mark = marks.get(slot.get("markId")) or {}
                kind = mark.get("hallucination")
                if kind == "possible":
                    row["possible"] += 1
                elif kind == "hallucination":
                    row["confirmed"] += 1
                elif kind == "false":
                    row["falseMarks"] += 1
                if mark.get("quality") is not None:
                    row["qualitySum"] += mark["quality"]
                    row["qualityN"] += 1
    ready = [row for row in rows.values() if row["answers"] > 0]
    ready.sort(key=lambda row: -row["answers"])
    for row in ready:
        answers = row["answers"]
        row["inverse"] = round((1000 * (answers - row["possible"] - row["confirmed"])) / answers) / 10 if answers else 0
        row["quality"] = (row["qualitySum"] / row["qualityN"]) if row["qualityN"] else 0
    return ready


def _report_form(chat: Json, mode: str, target: str) -> dict:
    from app.checks import detach_checker_note
    from app.mock_replies import infer_question_kind

    if mode == "hallucination":
        mark = (chat.get("marks") or {}).get(target) or {}
        report = mark.get("report") or {}
        checker, human = detach_checker_note(report.get("body") or "", report.get("checkerNote"))
        return {
            "mode": mode,
            "target": target,
            "draft": human,
            "checker_note": checker,
            "issue_kind": "other",
        }
    issue = (chat.get("questionIssues") or {}).get(target) or {}
    message = next((item for item in chat.get("messages") or [] if item.get("id") == target), None)
    text = (message or {}).get("content") or ""
    checker, human = detach_checker_note(issue.get("note") or "", issue.get("checkerNote"))
    kind = issue.get("kind") or infer_question_kind(text)
    if not checker:
        from app.checks import stock_question_note

        checker = stock_question_note(kind, text)
    return {
        "mode": mode,
        "target": target,
        "draft": human,
        "checker_note": checker,
        "issue_kind": kind,
    }


def _dialog_context(request: Request, back_path: str) -> dict:
    settings = None
    settings_id = request.query_params.get("settings")
    if settings_id:
        found = workspace.conference(settings_id)
        if found:
            settings = {key: value for key, value in found.items() if key != "apiKeys"}
    editing = None
    edit_id = request.query_params.get("edit_model")
    if edit_id == "new":
        editing = {
            "id": "",
            "name": "",
            "model": "gpt-4o",
            "provider": "openai",
            "role": "scientist",
            "systemPrompt": "",
            "color": "#3b82f6",
        }
    elif edit_id:
        editing = workspace.model(edit_id)
    return {
        "settings": settings,
        "editing": editing,
        "back_path": back_path,
        "providers": AVAILABLE_MODELS,
        "colors": MODEL_COLORS,
    }


@router.get("/")
def home(request: Request, q: str = ""):
    with workspace.lock:
        context = shell_context()
        context["home"] = True
        context.update(_dialog_context(request, "/"))
        if q.strip():
            context["search_query"] = q
            context["hits"] = workspace.search_all(q)
        return _respond(request, "chat.html", context)


@router.get("/chats/{chat_id}")
def chat_page(request: Request, chat_id: str):
    return render_chat(request, chat_id)


@router.get("/chats/{chat_id}/log")
def chat_log(request: Request, chat_id: str):
    return render_chat(request, chat_id, log_page=True)


def _folder_page(request: Request, title: str, kind: str, chats: list[Json] | None = None):
    with workspace.lock:
        context = shell_context()
        context["folder_title"] = title
        context["folder_kind"] = kind
        if chats is not None:
            context["folder_chats"] = chats
        return _respond(request, "chat.html", context)


@router.get("/folders/hallucinations")
def folder_hallucinations(request: Request):
    return _folder_page(request, "База галлюцинаций", "hall")


@router.get("/folders/bugfix")
def folder_bugfix(request: Request):
    return _folder_page(request, "Bug fix", "bug")


@router.get("/folders/prompts")
def folder_prompts(request: Request):
    return _folder_page(request, "Prompt engineering", "prompt")


@router.get("/folders/unsorted")
def folder_unsorted(request: Request):
    with workspace.lock:
        chats = workspace.unsorted_chats()
    return _folder_page(request, "Несортированные", "unsorted", chats)


@router.get("/trash")
def trash_page(request: Request):
    with workspace.lock:
        context = shell_context()
        context["trash_page"] = True
        context["trash_rows"] = [
            {"chat": chat, "days": days_left(chat.get("deletedAt") or 0)} for chat in workspace.trash_chats()
        ]
        return _respond(request, "chat.html", context)


def _chart(points: list[Json], y_key: str, mark_optimum: bool = False) -> dict | None:
    if not points:
        return None
    xs = [point.get("tokens", index) for index, point in enumerate(points)]
    ys = [point.get(y_key, 0) for point in points]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    left, top, width, height = 56, 28, 520, 160
    optimum = optimum_index(points) if mark_optimum else -1

    def x_of(value, index):
        if max_x == min_x:
            return left + width / 2
        return left + ((value - min_x) / (max_x - min_x)) * width

    def y_of(value):
        span = max(max_y - min_y, 1)
        return top + (1 - (value - min_y) / span) * height

    coords = []
    for index, point in enumerate(points):
        coords.append(
            {
                "x": round(x_of(xs[index], index), 1),
                "y": round(y_of(ys[index]), 1),
                "label": point.get("label") or point.get("name") or "",
                "value": ys[index],
                "optimum": index == optimum,
                "color": point.get("color") or "#7aa2e3",
            }
        )
    poly = " ".join(f"{'M' if index == 0 else 'L'} {item['x']} {item['y']}" for index, item in enumerate(coords))
    return {"coords": coords, "poly": poly, "left": left, "top": top, "width": width, "height": height}


@router.get("/benchmark")
def benchmark_page(request: Request):
    with workspace.lock:
        context = shell_context()
        data_set = request.query_params.get("set") or "standard"
        if data_set not in ("standard", "question", "hallucination", "custom"):
            data_set = "standard"
        use_custom = data_set == "custom"
        tasks = workspace.custom_tasks if use_custom else BENCHMARK_TASKS
        rows = rank_models(workspace.models, tasks)
        counts = dict(workspace.benchmark_counts)
        expanded = expand_rows(rows, counts)
        scientists = sum(1 for row in expanded if row["model"].get("role") == "scientist")
        judges = sum(1 for row in expanded if row["model"].get("role") == "judge")
        points = combined_progression(expanded, scientists, judges) if scientists >= 1 and judges >= 1 else []
        own_chats = [chat for chat in workspace.chats if not is_sample_chat(chat)]
        shares = hallucination_scores(own_chats, workspace.models)
        share_points = [
            {
                "label": row["model"].get("name"),
                "name": row["model"].get("name"),
                "tokens": index,
                "accuracy": row["inverse"],
                "color": row["model"].get("color") or "#7aa2e3",
            }
            for index, row in enumerate(shares)
        ]
        context.update(
            {
                "benchmark": True,
                "data_set": data_set,
                "task_list": tasks,
                "use_custom": use_custom,
                "custom_tasks": workspace.custom_tasks,
                "rows": rows,
                "scientists": [row for row in rows if row["model"].get("role") == "scientist"],
                "judges": [row for row in rows if row["model"].get("role") == "judge"],
                "counts": counts,
                "scientist_count": scientists,
                "judge_count": judges,
                "ensemble": _chart(points, "accuracy", mark_optimum=True),
                "ensemble_caption": "База 2 учёных + 1 судья. Подпись точки — учёные+судьи.",
                "shares": shares,
                "inverse": _chart(share_points, "accuracy"),
                "question_rank": rank_on_cases(workspace.models, collect_cases(own_chats, "question")),
                "hall_rank": rank_on_cases(workspace.models, collect_cases(own_chats, "hallucination")),
                "question_cases": len(collect_cases(own_chats, "question")),
                "hall_cases": len(collect_cases(own_chats, "hallucination")),
                "providers": AVAILABLE_MODELS,
            }
        )
        return _respond(request, "benchmark.html", context)


@router.get("/{name}")
def folder_by_name(request: Request, name: str):
    """Страница папки: конференцию открываем по имени или id прямо в адресе (например /Физика)."""
    with workspace.lock:
        target = name.strip().lower()
        conference = next(
            (
                item
                for item in workspace.conferences
                if str(item.get("id", "")).lower() == target or str(item.get("name", "")).lower() == target
            ),
            None,
        )
        if conference is None:
            context = shell_context()
            context["missing"] = True
            return _respond(request, "chat.html", context)
        chats = workspace.conference_chats(conference.get("id"))
        title = conference.get("name")
    return _folder_page(request, title, "conf", chats)

