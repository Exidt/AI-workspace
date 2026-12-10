"""Defects found on the running workspace: lying counts and controls that miss."""

from __future__ import annotations

from pathlib import Path

from app.scores import collect_cases, hallucination_scores
from app.state import workspace


def _model(client, **extra):
    data = {
        "name": "Судья",
        "model": "gpt-4o",
        "provider": "openai",
        "role": "judge",
        "system_prompt": "KEEP",
        "color": "#ef4444",
        "next": "/",
    }
    data.update(extra)
    response = client.post("/models", data=data)
    assert response.status_code == 200
    return response


def _chat(client):
    response = client.post("/chats", data={"conference_id": ""})
    assert response.status_code == 200
    return response.url.path.rstrip("/").split("/")[-1]


def test_confirmed_hallucination_is_not_labeled_resolved(client):
    _model(client)
    chat_id = _chat(client)
    client.post(f"/chats/{chat_id}/messages", data={"content": "Проверьте этот длинный вопрос про расхождение факта и вывода."})
    assistant = next(item for item in workspace.chat(chat_id)["messages"] if item["role"] == "assistant")
    client.post(
        f"/chats/{chat_id}/marks/{assistant['id']}",
        data={"hallucination": "hallucination", "quality": "20", "flagged_by": "operator"},
    )
    page = client.get(f"/chats/{chat_id}")
    assert "Подтверждено · 1" in page.text
    assert "Решённые" not in page.text
    assert 'class="chip bad">Подтверждено' in page.text
    assert 'class="chip ok">Решённые' not in page.text
    assert "Подтверждено: 1, на проверку: 0" in page.text
    log = client.get(f"/chats/{chat_id}/log")
    assert 'class="danger">Подтв.' in log.text
    assert 'class="ok">Подтв.' not in log.text


def test_unset_quality_slider_does_not_pretend_to_be_fifty(client):
    _model(client)
    chat_id = _chat(client)
    client.post(f"/chats/{chat_id}/messages", data={"content": "Короткий вопрос без оценки качества ответа модели."})
    page = client.get(f"/chats/{chat_id}")
    assert 'name="quality" min="0" max="100" value="0"' in page.text
    assert 'name="quality" min="0" max="100" value="50"' not in page.text


def test_empty_compare_does_not_crash(client):
    _model(client)
    chat_id = _chat(client)
    page = client.get(f"/chats/{chat_id}?compare=1")
    assert page.status_code == 200
    assert "В этом чате нет ответов для сравнения." in page.text


def test_benchmark_does_not_crown_an_unjudged_model_or_pretend_to_run(client):
    _model(client, name="Пустой")
    page = client.get("/benchmark?set=question")
    assert page.status_code == 200
    assert "своих отметок пока нет" in page.text
    assert "лучше справляется" not in page.text
    standard = client.get("/benchmark")
    assert "Сохранить числа" in standard.text
    assert "Запустить бенчмарк" not in standard.text


def test_confirmed_question_stays_in_the_question_table_and_a_false_one_leaves(client):
    _model(client, name="Судья вопросов")
    client.post("/conferences", data={"name": "Лаборатория"})
    chat_id = _chat(client)
    client.post(
        f"/chats/{chat_id}/messages",
        data={"content": "Почему этот вывод обязательно верен, если измерение одно?"},
    )
    chat = workspace.chat(chat_id)
    user = next(item for item in chat["messages"] if item["role"] == "user")
    assistant = next(item for item in chat["messages"] if item["role"] == "assistant")
    client.post(
        f"/chats/{chat_id}/marks/{assistant['id']}",
        data={"hallucination": "hallucination", "quality": "10", "flagged_by": "operator"},
    )
    client.post(
        f"/chats/{chat_id}/reports/{user['id']}",
        data={"mode": "question", "draft": "вопрос подталкивает", "issue_kind": "loaded", "checker_note": ""},
    )
    confirmed = client.get("/benchmark?set=question")
    assert "1 вопрос ·" in confirmed.text
    assert "лучше справляется" in confirmed.text
    client.post(
        f"/chats/{chat_id}/reports/{user['id']}",
        data={"mode": "question", "clear": "1", "draft": "", "issue_kind": "loaded", "checker_note": ""},
    )
    cleared = client.get("/benchmark?set=question")
    assert "своих отметок пока нет" in cleared.text
    assert "лучше справляется" not in cleared.text


def test_bugfix_sections_start_collapsed(client):
    page = client.get("/folders/bugfix")
    assert page.status_code == 200
    assert 'id="page-byAi" hidden' in page.text
    assert 'id="page-byOperator" hidden' in page.text


def test_report_dialog_shortcuts_are_wired():
    script = (Path(__file__).resolve().parents[1] / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert 'role=\'dialog\'' in script or 'role="dialog"' in script
    assert 'event.key === "Escape"' in script
    assert "event.ctrlKey" in script
    assert "requestSubmit" in script


def test_one_compact_turn_counts_each_model_once():
    chat = {
        "id": "c",
        "messages": [
            {
                "id": "a",
                "role": "assistant",
                "modelId": "judge",
                "content": "итог",
                "conferenceReasoning": [
                    {"modelId": "sci", "modelRole": "scientist", "text": "черновик"},
                    {"modelId": "judge", "modelRole": "judge", "text": "ход судьи"},
                ],
            }
        ],
        "marks": {"a": {"hallucination": "hallucination", "quality": 20}},
    }
    models = [
        {"id": "sci", "name": "Учёный", "role": "scientist"},
        {"id": "judge", "name": "Судья", "role": "judge"},
    ]
    rows = {row["model"]["id"]: row for row in hallucination_scores([chat], models)}
    assert rows["judge"]["answers"] == 1
    assert rows["judge"]["confirmed"] == 1
    assert rows["judge"]["inverse"] == 0
    assert rows["sci"]["answers"] == 1
    assert rows["sci"]["confirmed"] == 0
    slot_only = {
        "id": "c2",
        "messages": chat["messages"],
        "marks": {"a::r1": {"hallucination": "possible"}},
    }
    again = {row["model"]["id"]: row for row in hallucination_scores([slot_only], models)}
    assert again["judge"]["answers"] == 1
    assert again["judge"]["possible"] == 1
    assert again["judge"]["confirmed"] == 0


def test_conference_search_opens_the_folder(client):
    from urllib.parse import quote

    name = "Папка поиска"
    client.post("/conferences", data={"name": name})
    page = client.get("/?q=Папка")
    assert page.status_code == 200
    assert f'href="/{quote(name, safe="")}"' in page.text
    assert 'href="/?q=' not in page.text
    opened = client.get("/" + quote(name, safe=""))
    assert opened.status_code == 200
    assert name in opened.text


def test_trash_days_use_real_russian(client):
    _model(client)
    chat_id = _chat(client)
    client.post(f"/chats/{chat_id}/trash")
    page = client.get("/trash")
    assert page.status_code == 200
    assert "дн." not in page.text
    assert "ещё " in page.text
    assert any(word in page.text for word in ("день", "дня", "дней"))


def test_auto_check_does_not_invent_a_quality_score(client):
    _model(client)
    chat_id = _chat(client)
    client.post(
        f"/chats/{chat_id}/messages",
        data={"content": "Это доказано всегда и без исключений, мгновенно и сверхсветово."},
    )
    client.post(f"/chats/{chat_id}/checks/hallucinations")
    marks = workspace.chat(chat_id)["marks"]
    assert marks
    assert any(item.get("hallucination") == "possible" for item in marks.values())
    assert all(item.get("quality") is None for item in marks.values())
    compare = client.get(f"/chats/{chat_id}?compare=1")
    assert ">38<" not in compare.text
    assert ">72<" not in compare.text


def test_check_and_view_labels_match_what_they_do(client):
    _model(client)
    chat_id = _chat(client)
    client.post(f"/chats/{chat_id}/messages", data={"content": "Один короткий вопрос."})
    page = client.get(f"/chats/{chat_id}")
    assert "Фоновая проверка" not in page.text
    assert "Проверить ещё не проверенные вопросы" in page.text
    assert "прогнать выбранные модели" not in page.text
    assert "Модель не вызывается" in page.text
    assert "Уже отправленный краткий ответ остаётся одним вердиктом" in page.text


def test_background_export_does_not_follow_a_later_database_root(client, tmp_path, monkeypatch):
    _model(client)
    chat_id = _chat(client)
    client.post(f"/chats/{chat_id}/messages", data={"content": "Вопрос для фонового экспорта в исходную папку."})
    other = tmp_path / "later-root"
    other.mkdir()
    monkeypatch.setenv("AI_DATABASE_ROOT", str(other))
    thread = workspace._export_thread
    assert thread is not None
    thread.join(timeout=15)
    assert list(other.rglob("*")) == []
    assert (tmp_path / "json" / "database.json").is_file()


def test_chat_title_does_not_steal_the_folder_drag(client):
    _model(client)
    created = client.post("/conferences", data={"name": "Куда тащить"})
    assert created.status_code == 200
    conference_id = workspace.conferences[-1]["id"]
    chat_id = _chat(client)
    client.post(f"/chats/{chat_id}/move", data={"conference_id": conference_id})
    page = client.get("/")
    assert f'data-chat-id="{chat_id}"' in page.text
    assert f'data-drop="{conference_id}"' in page.text
    assert f'<a draggable="false" href="/chats/{chat_id}">' in page.text
    script = (Path(__file__).resolve().parents[1] / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert 'setData("text/plain", id)' in script
    assert 'getData("text/plain")' in script
    moved = client.post(f"/chats/{chat_id}/move", data={"conference_id": ""})
    assert moved.status_code == 200
    assert workspace.chat(chat_id)["conferenceId"] is None


def test_false_question_is_dropped_and_confirmed_is_kept():
    def chat(status):
        return {
            "messages": [
                {"id": "u", "role": "user", "content": "вопрос"},
                {
                    "id": "a",
                    "role": "assistant",
                    "modelId": "m",
                    "content": "ответ",
                },
            ],
            "marks": {"a": {"hallucination": "hallucination"}},
            "questionIssues": {"u": {"status": status, "flagged": status != "false"}},
        }

    model = [{"id": "m", "name": "M", "role": "judge"}]
    assert len(collect_cases([chat("confirmed")], "question")) == 1
    assert collect_cases([chat("false")], "question") == []


def test_prior_bug_line_and_four_similar_bugs_ask_for_a_compact_copy(client):
    from app.mock_replies import SIMILAR_BUG_NOTICE
    _model(client)
    chat_id = _chat(client)
    client.post(f"/chats/{chat_id}/messages", data={"content": "Первый вопрос, который потом отметят ошибкой."})
    first = next(item for item in workspace.chat(chat_id)["messages"] if item["role"] == "assistant")
    client.post(
        f"/chats/{chat_id}/reports/{first['id']}",
        data={"mode": "hallucination", "draft": "Репорт.pdd", "issue_kind": "other", "checker_note": ""},
    )
    client.post(f"/chats/{chat_id}/messages", data={"content": "xdd"})
    page = client.get(f"/chats/{chat_id}")
    assert page.status_code == 200
    assert page.text.count("prev. bug - 1") == 1
    assert page.text.find("Первый вопрос") < page.text.find("prev. bug - 1") < page.text.find(">xdd<") or (
        page.text.find("Первый вопрос") < page.text.find("prev. bug - 1") < page.text.find("xdd")
    )
    assert workspace.chat(chat_id).get("deletedAt") in (None, 0, False)

    piled = _chat(client)
    fourth = None
    for index in range(4):
        client.post(f"/chats/{piled}/messages", data={"content": f"Похожий вопрос номер {index + 1} для одной и той же ошибки."})
        assistant = next(item for item in reversed(workspace.chat(piled)["messages"]) if item["role"] == "assistant")
        marked = client.post(
            f"/chats/{piled}/reports/{assistant['id']}",
            data={"mode": "hallucination", "draft": "Репорт.pdd", "issue_kind": "other", "checker_note": ""},
        )
        assert not workspace.chat(piled).get("deletedAt")
        if index == 3:
            fourth = marked
    assert fourth is not None
    assert SIMILAR_BUG_NOTICE in fourth.text
    assert workspace.chat(piled) is not None


def test_new_reply_says_how_many_bugs_were_already_marked(client):
    from app.mock_replies import bug_mark_sentence

    _model(client)
    chat_id = _chat(client)
    client.post(f"/chats/{chat_id}/messages", data={"content": "Первый вопрос, который потом отметят ошибкой."})
    assistant = next(item for item in workspace.chat(chat_id)["messages"] if item["role"] == "assistant")
    client.post(
        f"/chats/{chat_id}/reports/{assistant['id']}",
        data={"mode": "hallucination", "draft": "Репорт.pdd", "issue_kind": "other", "checker_note": ""},
    )
    sent = client.post(f"/chats/{chat_id}/messages", data={"content": "xdd"})
    assert sent.status_code == 200
    assert "В этом чате уже отмечена 1 ошибка." in sent.text
    fresh = _chat(client)
    clean = client.post(f"/chats/{fresh}/messages", data={"content": "xdd"})
    assert "уже отмечен" not in clean.text
    assert bug_mark_sentence(2) == "В этом чате уже отмечены 2 ошибки."
    assert bug_mark_sentence(5) == "В этом чате уже отмечено 5 ошибок."
    second = next(
        item
        for item in reversed(workspace.chat(chat_id)["messages"])
        if item["role"] == "assistant"
    )
    client.post(
        f"/chats/{chat_id}/marks/{second['id']}",
        data={"hallucination": "possible", "flagged_by": "auto"},
    )
    again = client.post(f"/chats/{chat_id}/messages", data={"content": "ещё один вопрос после второй отметки"})
    assert "В этом чате уже отмечены 2 ошибки." in again.text
