"""Buttons, disk format, and the review fixes. The database is the temp root."""

from __future__ import annotations

import json
from pathlib import Path

from app.models import now_ms
from app.scores import hallucination_scores
from app.state import workspace


def _db(tmp_path):
    return json.loads((tmp_path / "json" / "database.json").read_text(encoding="utf-8"))


def _chat_id(response) -> str:
    return response.url.path.rstrip("/").split("/")[-1]


def _model(client, **extra):
    data = {
        "name": "Судья",
        "model": "gpt-4o",
        "provider": "openai",
        "role": "judge",
        "system_prompt": "KEEP ME",
        "color": "#ef4444",
        "next": "/",
    }
    data.update(extra)
    response = client.post("/models", data=data)
    assert response.status_code == 200
    return response


def _chat(client, conference_id=""):
    response = client.post("/chats", data={"conference_id": conference_id})
    assert response.status_code == 200
    return _chat_id(response)


def test_empty_start_does_not_seed_or_touch_disk(client, tmp_path):
    page = client.get("/")
    assert page.status_code == 200
    assert "Создать чат" in page.text
    assert "Загрузить пример" in page.text
    assert "chat-bench" not in page.text
    assert workspace.chats == []
    assert workspace.conferences == []
    assert workspace.models == []
    assert not (tmp_path / "json" / "database.json").exists()
    reloaded = client.post("/workspace/reload")
    assert "База прочитана с диска" in reloaded.text
    assert workspace.chats == []
    assert not (tmp_path / "json" / "database.json").exists()
    probe = client.get("/api/ai-database")
    body = probe.json()
    assert body["ok"] is True
    assert body["root"] == str(tmp_path)
    assert not str(body["root"]).startswith("E:")
    assert "/mnt/e" not in str(body["root"])


def test_sample_is_explicit_and_excluded_from_own_stats(client):
    first = client.post("/workspace/sample")
    assert "Загружен пример" in first.text
    assert any(str(chat.get("id", "")).startswith("chat-bench-") for chat in workspace.chats)
    raw_confirmed = sum(row["confirmed"] for row in hallucination_scores(workspace.chats, workspace.models))
    assert raw_confirmed > 0
    page = client.get("/benchmark")
    assert "Подтверждено 0" in page.text
    assert "Стандартный профиль" in page.text
    before = len(workspace.chats)
    second = client.post("/workspace/sample")
    assert "Пример не загружен" in second.text
    assert len(workspace.chats) == before


def test_benchmark_sets_are_not_the_same_page(client):
    question = client.get("/benchmark?set=question")
    assert 'data-active-set="question"' in question.text
    assert "На типе «Вопросы»" in question.text
    assert "Стандартный профиль" not in question.text
    hall = client.get("/benchmark?set=hallucination")
    assert 'data-active-set="hallucination"' in hall.text
    assert "На типе «Галлюцинации»" in hall.text
    assert "Стандартный профиль" not in hall.text


def test_custom_task_button_persists_without_hidden_title(client):
    client.post("/conferences", data={"name": "Лаборатория"})
    added = client.post(
        "/benchmark",
        data={
            "set": "custom",
            "add_task": "1",
            "task_label": "Тема",
            "task_topic": "custom",
            "task_prompt": "Разбери формулировку",
            "task_title": "",
        },
    )
    assert "Разбери формулировку" in added.text
    assert workspace.custom_tasks[-1]["prompt"] == "Разбери формулировку"
    assert workspace.custom_tasks[-1]["title"] == "Тема"
    client.post("/workspace/reload")
    assert workspace.custom_tasks[-1]["prompt"] == "Разбери формулировку"
    empty = client.post(
        "/benchmark",
        data={"set": "custom", "add_task": "1", "task_label": "Тема", "task_prompt": "", "task_title": ""},
    )
    assert "Нужен текст задания" in empty.text


def test_benchmark_count_persists(client):
    _model(client, name="Счёт", system_prompt="x")
    client.post("/conferences", data={"name": "Лаборатория"})
    model_id = workspace.models[-1]["id"]
    client.post("/benchmark", data={"set": "standard", f"count_{model_id}": "4"})
    assert workspace.benchmark_counts[model_id] == "4"
    client.post("/workspace/reload")
    assert workspace.benchmark_counts[model_id] == "4"
    page = client.get("/benchmark")
    assert 'value="4"' in page.text


def test_system_prompt_color_and_cross_survive_reload(client, tmp_path):
    folder = tmp_path / "json"
    folder.mkdir(parents=True)
    (folder / "database.json").write_text(
        json.dumps(
            {
                "name": "AI DATA BASE",
                "version": 1,
                "updatedAt": "2026-01-01T00:00:00.000Z",
                "conferences": [],
                "models": [
                    {
                        "id": "m-cross",
                        "name": "Кастомный Claude@OpenAI",
                        "provider": "openai",
                        "role": "scientist",
                        "model": "claude-4-sonnet",
                    }
                ],
                "chats": [
                    {
                        "id": "chat-user-1",
                        "title": "Свой",
                        "conferenceId": None,
                        "messages": [],
                        "viewMode": "compact",
                        "modelIds": ["m-cross"],
                        "createdAt": 1,
                        "updatedAt": 1,
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    client.post("/workspace/reload")
    loaded = workspace.model("m-cross")
    assert loaded["systemPrompt"].startswith("Экспериментальный")
    assert loaded["isCrossProvider"] is True
    client.post(
        "/models/m-cross",
        data={
            "name": loaded["name"],
            "model": "claude-4-sonnet",
            "provider": "openai",
            "role": "scientist",
            "system_prompt": "",
            "color": "#ec4899",
            "next": "/",
        },
    )
    saved = _db(tmp_path)["models"][0]
    assert saved["systemPrompt"] == ""
    assert saved["isCrossProvider"] is False
    assert saved["color"] == "#ec4899"
    assert _db(tmp_path)["version"] == 1
    client.post("/workspace/reload")
    again = workspace.model("m-cross")
    assert again["systemPrompt"] == ""
    assert again["isCrossProvider"] is False
    assert again["color"] == "#ec4899"


def test_new_model_prompt_and_empty_name(client, tmp_path):
    _model(client, name="Зонд", system_prompt="KEEP ME", color="#22c55e", is_cross_provider="1")
    stored = next(item for item in _db(tmp_path)["models"] if item["name"] == "Зонд")
    assert stored["systemPrompt"] == "KEEP ME"
    assert stored["isCrossProvider"] is True
    assert stored["color"] == "#22c55e"
    client.post("/workspace/reload")
    assert next(item["systemPrompt"] for item in workspace.models if item["name"] == "Зонд") == "KEEP ME"
    _model(client, name="", system_prompt="", role="scientist")
    assert any(item["name"] == "gpt-4o · учёный" for item in workspace.models)


def test_api_keys_stay_off_disk_and_version_stays_1(client, tmp_path):
    created = client.post("/conferences", data={"name": "Физика оператора"})
    assert "Физика оператора" in created.text
    conference_id = workspace.conferences[-1]["id"]
    client.post(
        f"/conferences/{conference_id}",
        data={
            "name": "Физика новая",
            "description": "заметки",
            "accuracy": "0.5",
            "coherence": "0.2",
            "novelty": "0.2",
            "conciseness": "0.1",
            "key_openai": "sk-test-not-real",
        },
    )
    raw = (tmp_path / "json" / "database.json").read_text(encoding="utf-8")
    assert "sk-test-not-real" not in raw
    assert "apiKeys" not in raw
    disk = json.loads(raw)
    assert disk["version"] == 1
    assert workspace.conference(conference_id)["name"] == "Физика новая"
    assert workspace.conference(conference_id)["apiKeys"]["openai"] == "sk-test-not-real"
    other = client.request("PUT", "/api/ai-database")
    assert other.status_code == 405
    assert other.text == "Method not allowed"


def test_save_and_reload_roundtrip_chat(client, tmp_path):
    _model(client)
    chat_id = _chat(client)
    database = tmp_path / "json" / "database.json"
    assert database.is_file()
    database.unlink()
    saved = client.post("/workspace/save", data={"next": f"/chats/{chat_id}"})
    assert "База записана" in saved.text
    assert database.is_file()
    payload = _db(tmp_path)
    payload["chats"][0]["title"] = "С диска"
    database.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    restored = client.post("/workspace/reload", data={"next": f"/chats/{chat_id}"})
    assert "С диска" in restored.text
    assert workspace.chat(chat_id)["title"] == "С диска"


def test_chat_buttons(client, tmp_path):
    _model(client)
    alpha = client.post("/conferences", data={"name": "Альфа"})
    assert "Альфа" in alpha.text
    client.post("/conferences", data={"name": "Бета"})
    alpha_id = workspace.conferences[0]["id"]
    beta_id = workspace.conferences[1]["id"]
    settings = client.get(f"/?settings={alpha_id}")
    assert "Настройки конференции" in settings.text
    assert "Альфа" in settings.text
    chat_id = _chat(client, alpha_id)
    model_id = workspace.models[0]["id"]
    client.post(f"/chats/{chat_id}/models/{model_id}")
    assert model_id in workspace.chat(chat_id)["modelIds"]
    assert 'draggable="true"' in client.get(f"/chats/{chat_id}").text
    renamed = client.post(f"/chats/{chat_id}/title", data={"title": "Переименован"})
    assert "Переименован" in renamed.text
    sent = client.post(f"/chats/{chat_id}/messages", data={"content": "Как устроены часы на этой конференции?"})
    assert "Это демонстрационный ответ без реального API." in sent.text
    assert "Как судья" in sent.text
    blank = client.post(f"/chats/{chat_id}/messages", data={"content": "   "})
    assert "Сообщение не записано" in blank.text
    chat = workspace.chat(chat_id)
    assistant = next(item for item in chat["messages"] if item["role"] == "assistant")
    quoted = client.post(
        f"/chats/{chat_id}/messages",
        data={
            "content": "Уточни этот фрагмент",
            "citation_message_id": assistant["id"],
            "citation_text": "фрагмент",
            "start_offset": "0",
            "end_offset": "8",
        },
    )
    assert "фрагмент" in quoted.text
    regenerated = client.post(f"/chats/{chat_id}/messages/{assistant['id']}/regenerate")
    assert "[переген.]" in regenerated.text
    expanded = client.post(f"/chats/{chat_id}/view", data={"mode": "expanded"})
    assert "Расширенный" in expanded.text
    client.post(f"/chats/{chat_id}/view", data={"mode": "compact"})
    marked = client.post(
        f"/chats/{chat_id}/marks/{assistant['id']}",
        data={"hallucination": "unmarked", "quality": "40"},
    )
    assert marked.status_code == 200
    assert workspace.chat(chat_id)["marks"][assistant["id"]]["quality"] == 40
    client.post(
        f"/chats/{chat_id}/reports/{assistant['id']}",
        data={"mode": "hallucination", "draft": "выдумано", "issue_kind": "other", "checker_note": ""},
    )
    assert workspace.chat(chat_id)["marks"][assistant["id"]]["hallucination"] == "hallucination"
    client.post(
        f"/chats/{chat_id}/reports/{assistant['id']}",
        data={"mode": "hallucination", "clear": "1", "draft": "", "issue_kind": "other", "checker_note": ""},
    )
    assert workspace.chat(chat_id)["marks"][assistant["id"]]["hallucination"] == "false"
    user = next(item for item in workspace.chat(chat_id)["messages"] if item["role"] == "user")
    client.post(
        f"/chats/{chat_id}/reports/{user['id']}",
        data={"mode": "question", "draft": "смешано", "issue_kind": "ambiguous", "checker_note": "заметка"},
    )
    assert workspace.chat(chat_id)["questionIssues"][user["id"]]["status"] == "confirmed"
    before_ids = list(workspace.chat(chat_id)["modelIds"])
    client.post(f"/chats/{chat_id}/models/{model_id}")
    after_ids = workspace.chat(chat_id)["modelIds"]
    assert (model_id in before_ids) != (model_id in after_ids)
    moved = client.post(f"/chats/{chat_id}/move", data={"conference_id": beta_id})
    assert moved.status_code == 200
    assert workspace.chat(chat_id)["conferenceId"] == beta_id
    client.post(f"/chats/{chat_id}/move", data={"conference_id": ""})
    assert workspace.chat(chat_id)["conferenceId"] is None
    page = client.get(f"/chats/{chat_id}")
    assert 'draggable="true"' in page.text
    assert f'data-chat-id="{chat_id}"' in page.text
    forked = client.post(f"/chats/{chat_id}/fork")
    assert "Ветка A" in forked.text
    assert "Ветка B" in forked.text
    forks = workspace.chat(chat_id)["forks"]
    kept = workspace.chat(chat_id)["activeForkId"]
    rejected = client.post(f"/chats/{chat_id}/fork/active", data={"fork_id": "missing"})
    assert "Ветка не выбрана" in rejected.text
    assert workspace.chat(chat_id)["activeForkId"] == kept
    client.post(f"/chats/{chat_id}/fork/active", data={"fork_id": forks[1]["id"]})
    assert workspace.chat(chat_id)["activeForkId"] == forks[1]["id"]
    client.post(f"/chats/{chat_id}/unfork")
    assert not workspace.chat(chat_id).get("isForked")
    log = client.get(f"/chats/{chat_id}/log")
    assert 'data-log-nav="prev"' in log.text
    assert 'data-log-nav="next"' in log.text
    assert 'href="#log-prev"' not in log.text
    script = (Path(__file__).resolve().parents[1] / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert '[data-log-nav]' in script
    assert ".log-card.possible, .log-card.hallucination" in script
    trashed = client.post(f"/chats/{chat_id}/trash")
    assert "Переименован" in trashed.text
    assert workspace.chat(chat_id)["deletedAt"]
    client.post(f"/chats/{chat_id}/restore")
    assert not workspace.chat(chat_id).get("deletedAt")
    client.post(f"/chats/{chat_id}/trash")
    workspace.chat(chat_id)["deletedAt"] = now_ms() - 31 * 24 * 60 * 60 * 1000
    client.post("/trash/purge")
    assert workspace.chat(chat_id) is None
    deleted = client.post(f"/models/{model_id}/delete", data={"next": "/"})
    assert deleted.status_code == 200
    assert workspace.model(model_id) is None
    disk = _db(tmp_path)
    assert disk["version"] == 1
    assert "apiKeys" not in json.dumps(disk)


def test_compare_uses_only_the_open_chat(client):
    _model(client, name="Один")
    first = _chat(client)
    second = _chat(client)
    client.post(f"/chats/{first}/messages", data={"content": "Первый вопрос для сравнения ответов."})
    client.post(f"/chats/{second}/messages", data={"content": "Второй вопрос для сравнения ответов."})
    assistant = next(item for item in workspace.chat(first)["messages"] if item["role"] == "assistant")
    client.post(
        f"/chats/{first}/marks/{assistant['id']}",
        data={"hallucination": "hallucination", "quality": "10"},
    )
    page = client.get(f"/chats/{second}?compare=1")
    assert "Открытый чат" in page.text
    assert 'data-inverse="100.0"' in page.text
    assert 'data-inverse="75.0"' not in page.text
    own = client.get(f"/chats/{first}?compare=1")
    assert 'data-inverse="50.0"' in own.text


def test_checks_cover_the_requested_chat_including_the_other_fork(client):
    _model(client)
    target = _chat(client)
    other = _chat(client)
    client.post(f"/chats/{target}/messages", data={"content": "Объясни, чем факт отличается от интерпретации в этом длинном вопросе."})
    client.post(f"/chats/{other}/messages", data={"content": "Зачем?"})
    client.post(f"/chats/{target}/fork")
    forks = workspace.chat(target)["forks"]
    client.post(f"/chats/{target}/fork/active", data={"fork_id": forks[1]["id"]})
    client.post(f"/chats/{target}/messages", data={"content": "Это доказано всегда и без исключений."})
    client.post(f"/chats/{target}/fork/active", data={"fork_id": forks[0]["id"]})
    branch_b = forks[1]["id"]
    hidden = [
        item
        for item in workspace.chat(target)["messages"]
        if item.get("branchId") == branch_b and item.get("role") == "assistant"
    ]
    assert hidden
    checked = client.post(f"/chats/{target}/checks/hallucinations")
    assert "есть в другой ветке" in checked.text
    marks = workspace.chat(target)["marks"]
    assert any(marks.get(item["id"], {}).get("hallucination") == "possible" for item in hidden)
    assert not workspace.chat(other).get("marks")
    questions = client.post(f"/chats/{target}/checks/questions")
    assert questions.status_code == 200
    assert workspace.chat(target).get("questionIssues")
    risky_user = next(
        item
        for item in workspace.chat(target)["messages"]
        if item.get("role") == "user" and "доказано" in item.get("content", "")
    )
    assert workspace.chat(target)["questionIssues"][risky_user["id"]]["flagged"] is True
    plain = next(item for item in workspace.chat(target)["messages"] if item.get("role") == "user" and "факт" in item.get("content", ""))
    assert plain["id"] not in workspace.chat(target)["questionIssues"]
    assert not workspace.chat(other).get("questionIssues")
    client.post(f"/chats/{other}/checks/questions")
    other_user = next(item for item in workspace.chat(other)["messages"] if item.get("role") == "user")
    assert workspace.chat(other)["questionIssues"][other_user["id"]]["flagged"] is True
