"""POST actions. A successful change writes the database, then redirects."""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from app.database import DatabaseError
from app.models import PROVIDERS, uid
from app.state import workspace

router = APIRouter()


def _goto(path: str) -> RedirectResponse:
    return RedirectResponse(path, status_code=303)


def _safe_next(raw: str, default: str) -> str:
    path = (raw or "").strip()
    if not path.startswith("/") or path.startswith("//") or "\\" in path or "\n" in path:
        return default
    return path


def _chat_path(chat_id: str) -> str:
    return f"/chats/{quote(chat_id, safe='')}"


def _write_or_notice() -> str | None:
    try:
        workspace.write()
        workspace.request_export()
    except DatabaseError as exc:
        return str(exc)
    except Exception as exc:  # noqa: BLE001
        return str(exc) or "write failed"
    return None


def _form_citation(form) -> dict | None:
    message_id = str(form.get("citation_message_id") or "").strip()
    text = str(form.get("citation_text") or "").strip()
    if not message_id or not text:
        return None
    try:
        start = int(form.get("start_offset") or 0)
        end = int(form.get("end_offset") or 0)
    except ValueError:
        start, end = 0, 0
    return {"messageId": message_id, "text": text, "startOffset": start, "endOffset": end}


@router.post("/chats")
async def create_chat(request: Request):
    form = await request.form()
    conference_id = str(form.get("conference_id") or "").strip() or None
    with workspace.lock:
        if conference_id and not workspace.conference(conference_id):
            workspace.notice = "Конференция не найдена"
            return _goto("/")
        chat_id = workspace.create_chat(conference_id)
        error = _write_or_notice()
        if error:
            workspace.notice = error
    return _goto(_chat_path(chat_id))


@router.post("/chats/{chat_id}/title")
async def rename_chat(chat_id: str, request: Request):
    form = await request.form()
    title = str(form.get("title") or "").strip()
    with workspace.lock:
        if not title:
            workspace.notice = "Пустое название"
            from app.routes.pages import render_chat

            return render_chat(request, chat_id)
        if not workspace.rename_chat(chat_id, title):
            workspace.notice = "Чат не найден"
            return _goto("/")
        error = _write_or_notice()
        if error:
            workspace.notice = error
    return _goto(_chat_path(chat_id))


@router.post("/chats/{chat_id}/messages")
async def send_message(chat_id: str, request: Request):
    form = await request.form()
    from app.routes.pages import render_chat

    content = str(form.get("content") or "")
    with workspace.lock:
        chat = workspace.chat(chat_id)
        if not chat or chat.get("deletedAt") or not content.strip():
            workspace.notice = "Сообщение не записано"
            return render_chat(request, chat_id)
        if not workspace.send_message(chat_id, content, _form_citation(form)):
            workspace.notice = "Сообщение не записано"
            return render_chat(request, chat_id)
        error = _write_or_notice()
        if error:
            workspace.notice = error
            return render_chat(request, chat_id)
    return _goto(_chat_path(chat_id))


@router.post("/chats/{chat_id}/messages/{message_id}/regenerate")
async def regenerate_message(chat_id: str, message_id: str, request: Request):
    with workspace.lock:
        if not workspace.regenerate_message(chat_id, message_id):
            workspace.notice = "Нечего перегенерировать"
            from app.routes.pages import render_chat

            return render_chat(request, chat_id)
        error = _write_or_notice()
        if error:
            workspace.notice = error
    return _goto(_chat_path(chat_id))


@router.post("/chats/{chat_id}/view")
async def set_view(chat_id: str, request: Request):
    form = await request.form()
    mode = str(form.get("mode") or "")
    with workspace.lock:
        if not workspace.set_view_mode(chat_id, mode):
            workspace.notice = "Режим не изменён"
            from app.routes.pages import render_chat

            return render_chat(request, chat_id)
        error = _write_or_notice()
        if error:
            workspace.notice = error
    return _goto(_chat_path(chat_id))


@router.post("/chats/{chat_id}/move")
async def move_chat(chat_id: str, request: Request):
    form = await request.form()
    raw = str(form.get("conference_id") or "").strip()
    conference_id = raw or None
    with workspace.lock:
        if not workspace.move_chat(chat_id, conference_id):
            workspace.notice = "Не удалось перенести"
            from app.routes.pages import render_chat

            return render_chat(request, chat_id)
        error = _write_or_notice()
        if error:
            workspace.notice = error
    return _goto(_chat_path(chat_id))


@router.post("/chats/{chat_id}/trash")
async def trash_chat(chat_id: str):
    with workspace.lock:
        if not workspace.delete_chat(chat_id):
            workspace.notice = "Чат не найден"
            return _goto("/")
        error = _write_or_notice()
        if error:
            workspace.notice = error
    return _goto("/trash")


@router.post("/chats/{chat_id}/restore")
async def restore_chat(chat_id: str):
    with workspace.lock:
        if not workspace.restore_chat(chat_id):
            workspace.notice = "Чат не найден"
            return _goto("/trash")
        error = _write_or_notice()
        if error:
            workspace.notice = error
    return _goto(_chat_path(chat_id))


@router.post("/trash/purge")
async def purge_trash():
    with workspace.lock:
        removed = workspace.purge_expired()
        if removed:
            error = _write_or_notice()
            if error:
                workspace.notice = error
        else:
            workspace.notice = "Устаревших чатов нет"
    return _goto("/trash")


@router.post("/chats/{chat_id}/fork")
async def fork_chat(chat_id: str):
    with workspace.lock:
        if not workspace.fork_chat(chat_id):
            workspace.notice = "Форк уже есть или чат не найден"
        else:
            error = _write_or_notice()
            if error:
                workspace.notice = error
    return _goto(_chat_path(chat_id))


@router.post("/chats/{chat_id}/unfork")
async def unfork_chat(chat_id: str):
    with workspace.lock:
        if not workspace.unfork_chat(chat_id):
            workspace.notice = "Чат не форкнут"
        else:
            error = _write_or_notice()
            if error:
                workspace.notice = error
    return _goto(_chat_path(chat_id))


@router.post("/chats/{chat_id}/fork/active")
async def active_fork(chat_id: str, request: Request):
    form = await request.form()
    fork_id = str(form.get("fork_id") or "").strip()
    with workspace.lock:
        if not fork_id or not workspace.set_active_fork(chat_id, fork_id):
            workspace.notice = "Ветка не выбрана"
        else:
            error = _write_or_notice()
            if error:
                workspace.notice = error
    return _goto(_chat_path(chat_id))


@router.post("/conferences")
async def create_conference(request: Request):
    form = await request.form()
    with workspace.lock:
        conference_id = workspace.create_conference(str(form.get("name") or ""))
        if not conference_id:
            workspace.notice = "Нужно имя конференции"
            return _goto("/")
        error = _write_or_notice()
        if error:
            workspace.notice = error
    return _goto("/")


@router.post("/conferences/{conference_id}")
async def update_conference(conference_id: str, request: Request):
    form = await request.form()
    from app.routes.pages import render_chat

    def _num(key: str, default: float) -> float:
        try:
            return float(form.get(key))
        except (TypeError, ValueError):
            return default

    with workspace.lock:
        conference = workspace.conference(conference_id)
        if not conference:
            workspace.notice = "Конференция не найдена"
            return _goto("/")
        keys = dict(conference.get("apiKeys") or {})
        for provider in PROVIDERS:
            value = str(form.get(f"key_{provider}") or "")
            if value:
                keys[provider] = value
        ok = workspace.update_conference(
            conference_id,
            str(form.get("name") or ""),
            str(form.get("description") or ""),
            [str(item) for item in form.getlist("model_ids")],
            {
                "accuracy": _num("accuracy", 0.25),
                "coherence": _num("coherence", 0.25),
                "novelty": _num("novelty", 0.25),
                "conciseness": _num("conciseness", 0.25),
            },
            keys,
        )
        if not ok:
            workspace.notice = "Не удалось сохранить конференцию"
            first = workspace.first_live()
            if first:
                return render_chat(request, first["id"])
            return _goto("/")
        error = _write_or_notice()
        if error:
            workspace.notice = error
        target = next(
            (chat.get("id") for chat in workspace.conference_chats(conference_id)),
            None,
        )
    if target:
        return _goto(_chat_path(target))
    return _goto("/")


@router.post("/models")
async def create_model(request: Request):
    return await _save_model(None, request)


@router.post("/models/{model_id}")
async def update_model(model_id: str, request: Request):
    return await _save_model(model_id, request)


async def _save_model(model_id: str | None, request: Request):
    form = await request.form()
    back = str(form.get("next") or "").strip() or "/"
    data = {
        "name": str(form.get("name") or ""),
        "model": str(form.get("model") or ""),
        "provider": str(form.get("provider") or ""),
        "role": str(form.get("role") or ""),
        "systemPrompt": str(form.get("system_prompt") or ""),
        "color": str(form.get("color") or "#3b82f6"),
        "isCrossProvider": bool(form.get("is_cross_provider")),
    }
    with workspace.lock:
        saved = workspace.save_model(model_id, data)
        if not saved:
            workspace.notice = "Модель не сохранена"
            return _goto(back)
        error = _write_or_notice()
        if error:
            workspace.notice = error
    return _goto(back)


@router.post("/models/{model_id}/delete")
async def delete_model(model_id: str, request: Request):
    form = await request.form()
    back = str(form.get("next") or "").strip() or "/"
    with workspace.lock:
        if not workspace.delete_model(model_id):
            workspace.notice = "Модель не найдена"
            return _goto(back)
        error = _write_or_notice()
        if error:
            workspace.notice = error
    return _goto(back)


@router.post("/chats/{chat_id}/models/{model_id}")
async def toggle_model(chat_id: str, model_id: str):
    with workspace.lock:
        if not workspace.toggle_chat_model(chat_id, model_id):
            workspace.notice = "Модель не переключена"
        else:
            error = _write_or_notice()
            if error:
                workspace.notice = error
    return _goto(_chat_path(chat_id))


@router.post("/chats/{chat_id}/marks/{target_id}")
async def set_mark(chat_id: str, target_id: str, request: Request):
    form = await request.form()
    with workspace.lock:
        if form.get("cycle"):
            ok = workspace.cycle_hallucination(chat_id, target_id)
        else:
            patch = {}
            if form.get("hallucination"):
                patch["hallucination"] = str(form.get("hallucination"))
            if "quality" in form:
                raw = str(form.get("quality") or "").strip()
                if raw == "":
                    patch["quality"] = None
                else:
                    try:
                        patch["quality"] = max(0, min(100, int(float(raw))))
                    except ValueError:
                        workspace.notice = "Качество — число от 0 до 100"
                        from app.routes.pages import render_chat

                        return render_chat(request, chat_id)
            if "flagged_by" in form:
                flagged = str(form.get("flagged_by") or "")
                patch["flaggedBy"] = flagged if flagged in ("auto", "operator") else None
            ok = workspace.set_mark(chat_id, target_id, patch) if patch else False
        if not ok:
            workspace.notice = "Метка не сохранена"
        else:
            error = _write_or_notice()
            if error:
                workspace.notice = error
    return _goto(f"{_chat_path(chat_id)}#m-{quote(target_id.split('::', 1)[0], safe='')}")


@router.post("/chats/{chat_id}/reports/{target_id}")
async def save_report(chat_id: str, target_id: str, request: Request):
    form = await request.form()
    mode = str(form.get("mode") or "")
    with workspace.lock:
        if form.get("clear"):
            ok = workspace.clear_mark(chat_id, target_id, mode)
        else:
            ok = workspace.save_report(
                chat_id,
                target_id,
                mode,
                str(form.get("draft") or ""),
                str(form.get("issue_kind") or "other"),
                str(form.get("checker_note") or ""),
            )
        if not ok:
            workspace.notice = "Репорт не сохранён"
            from app.routes.pages import render_chat

            return render_chat(request, chat_id)
        error = _write_or_notice()
        if error:
            workspace.notice = error
    return _goto(f"{_chat_path(chat_id)}#m-{quote(target_id.split('::', 1)[0], safe='')}")


@router.post("/chats/{chat_id}/checks/questions")
async def check_questions(chat_id: str):
    with workspace.lock:
        changed = workspace.check_questions(chat_id)
        if changed:
            error = _write_or_notice()
            if error:
                workspace.notice = error
        elif not workspace.chat(chat_id):
            workspace.notice = "Чат не найден"
    return _goto(_chat_path(chat_id))


@router.post("/chats/{chat_id}/checks/hallucinations")
async def check_hallucinations(chat_id: str):
    with workspace.lock:
        changed = workspace.check_hallucinations(chat_id)
        if changed:
            error = _write_or_notice()
            if error:
                workspace.notice = error
        elif not workspace.chat(chat_id):
            workspace.notice = "Чат не найден"
    return _goto(f"{_chat_path(chat_id)}/log")


async def _next_from_form(request: Request, default: str = "/") -> str:
    content_type = request.headers.get("content-type", "")
    if "form" not in content_type:
        return default
    form = await request.form()
    return _safe_next(str(form.get("next") or ""), default)


@router.post("/workspace/reload")
async def reload_workspace(request: Request):
    target = await _next_from_form(request)
    with workspace.lock:
        workspace.reload_from_disk()
        workspace.notice = "База прочитана с диска"
    return _goto(target)


@router.post("/workspace/save")
async def save_workspace(request: Request):
    target = await _next_from_form(request)
    with workspace.lock:
        error = _write_or_notice()
        workspace.notice = error or "База записана"
    return _goto(target)


@router.post("/workspace/sample")
async def load_sample():
    with workspace.lock:
        if not workspace.load_sample():
            workspace.notice = "Пример не загружен: в базе уже есть свои данные"
            return _goto("/")
        error = _write_or_notice()
        if error:
            workspace.reload_from_disk()
            workspace.notice = error
            return _goto("/")
        workspace.notice = "Загружен пример. Это не ваши чаты и не ваша статистика."
    return _goto("/")


@router.post("/benchmark")
async def update_benchmark(request: Request):
    form = await request.form()
    chosen = str(form.get("set") or "standard")
    if chosen not in ("standard", "question", "hallucination", "custom"):
        chosen = "standard"
    with workspace.lock:
        counts = {}
        for model in workspace.models:
            raw = form.get(f"count_{model.get('id')}")
            if raw is not None:
                counts[model.get("id")] = str(raw).strip() or "1"
        title = str(form.get("task_title") or "").strip()
        label = str(form.get("task_label") or "").strip()
        prompt = str(form.get("task_prompt") or "").strip()
        if not title:
            title = label or (prompt[:80] if prompt else "")
        task = None
        notice = None
        if form.get("add_task") and not prompt:
            notice = "Нужен текст задания"
        elif title and prompt:
            task = {
                "id": uid("task"),
                "topic": str(form.get("task_topic") or "custom"),
                "topicLabel": label or "Своя тема",
                "title": title,
                "prompt": prompt,
            }
            chosen = "custom"
        stored = workspace.save_benchmark(counts, task)
        notice = notice or stored
        if workspace.conferences:
            error = _write_or_notice()
            if error:
                notice = error
        if notice:
            workspace.notice = notice
    return _goto(f"/benchmark?set={chosen}")
