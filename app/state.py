"""One process-wide workspace. Mutations and disk writes share one lock."""

from __future__ import annotations

import copy
import random
import re
import threading

from app.checks import (
    CHECKER_NAME,
    detach_checker_note,
    run_hallucination_check,
    run_question_check,
    stock_question_note,
)
from app.config import TRASH_TTL_MS
from app.database import database_root, load_workspace, write_database_json, write_exports
from app.folders import collect_hallucination_cases, list_bugfix_folders, list_prompt_folders
from app.mock_replies import (
    infer_question_kind,
    marked_bug_count,
    mock_reasoning,
    mock_reply,
    SIMILAR_BUG_NOTICE,
    similar_bug_limit_reached,
)
from app.models import (
    HALLUCINATION_MARKS,
    Json,
    PROVIDERS,
    QUESTION_KINDS,
    ROLES,
    is_deleted,
    js_round,
    now_ms,
    uid,
)

_AUTO_BACK = re.compile(r"автопроверка|возможн", re.IGNORECASE)


def _is_bug_kind(kind: str | None) -> bool:
    return kind in ("hallucination", "possible")


class Workspace:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.conferences: list[Json] = []
        self.models: list[Json] = []
        self.chats: list[Json] = []
        self.notice = ""
        self.background_jobs: Json = {"questions": None, "hallucinations": None}
        self.custom_tasks: list[Json] = []
        self.benchmark_counts: dict[str, str] = {}
        self.focus_message_id: str | None = None
        self.generation = 0
        self._derived_gen = -1
        self._derived: Json = {}
        self.ready = False
        self._export_lock = threading.Lock()
        self._export_pending = False
        self._export_root: str | None = None
        self._export_thread: threading.Thread | None = None

    def startup(self) -> None:
        with self.lock:
            data = load_workspace()
            self._apply_loaded(data)
            removed = self.purge_expired()
            if removed:
                self.write()
                self.request_export()
            self.ready = True

    def _apply_loaded(self, data: Json) -> None:
        self.chats = data.get("chats") or []
        self.conferences = data.get("conferences") or []
        self.models = data.get("models") or []
        for conference in self.conferences:
            conference["apiKeys"] = {}
        self._pull_benchmark()
        self.generation += 1

    def _pull_benchmark(self) -> None:
        tasks: list[Json] = []
        counts: dict[str, str] = {}
        for conference in self.conferences:
            stored = conference.get("customTasks")
            if not tasks and isinstance(stored, list):
                tasks = [dict(item) for item in stored]
            stored_counts = conference.get("benchmarkCounts")
            if not counts and isinstance(stored_counts, dict):
                counts = {str(key): str(value) for key, value in stored_counts.items()}
        self.custom_tasks = tasks
        self.benchmark_counts = counts
        self._ensure_counts()

    def _ensure_counts(self) -> None:
        for model in self.models:
            self.benchmark_counts.setdefault(model.get("id"), "1")

    def write(self) -> Json:
        """Быстрая запись: только json/database.json. Полный экспорт — в фоне (request_export)."""
        return write_database_json(self.snapshot())

    def export(self, root: str | None = None) -> Json:
        """Полный экспорт txt/messages — тяжёлый, вызывать в фоне, не в обработчике запроса."""
        with self.lock:
            snapshot = copy.deepcopy(self.snapshot())
        return write_exports(snapshot, root)

    def request_export(self) -> None:
        """Запланировать полный экспорт в фоне. Частые правки склеиваются в один прогон."""
        root = database_root()
        with self._export_lock:
            self._export_root = root
            self._export_pending = True
            if self._export_thread is not None and self._export_thread.is_alive():
                return
            self._export_thread = threading.Thread(target=self._export_loop, name="db-export", daemon=True)
            self._export_thread.start()

    def _export_loop(self) -> None:
        while True:
            with self._export_lock:
                if not self._export_pending:
                    return
                self._export_pending = False
                root = self._export_root
            try:
                self.export(root)
            except Exception:  # noqa: BLE001 — фоновый экспорт не должен ронять процесс
                pass

    def snapshot(self) -> Json:
        return {"chats": self.chats, "conferences": self.conferences, "models": self.models}

    def replace_from_snapshot(self, snapshot: Json) -> None:
        from app.database import enrich_models, prepare_conferences

        self.chats = list(snapshot.get("chats") or [])
        self.conferences = prepare_conferences(
            snapshot.get("conferences") if isinstance(snapshot.get("conferences"), list) else []
        )
        raw_models = snapshot.get("models") if isinstance(snapshot.get("models"), list) else []
        self.models = enrich_models(raw_models)
        self._ensure_counts()
        self.generation += 1

    def reload_from_disk(self) -> None:
        """Read the disk again. Does not plant the sample and does not write."""
        data = load_workspace()
        self._apply_loaded(data)

    def load_sample(self) -> bool:
        """Replace an empty workspace with build_seed. Refuses when anything is already stored."""
        if self.chats or self.conferences or self.models:
            return False
        from app.seed import build_seed

        seeded = build_seed()
        for conference in seeded["conferences"]:
            conference["apiKeys"] = {}
        self._apply_loaded(
            {
                "chats": seeded["chats"],
                "conferences": seeded["conferences"],
                "models": seeded["models"],
            }
        )
        return True

    def save_benchmark(self, counts: dict[str, str], task: Json | None) -> str | None:
        """Store counts and an optional task on the first conference. Returns a notice if it cannot."""
        for model_id, raw in counts.items():
            self.benchmark_counts[model_id] = raw
        if task:
            self.custom_tasks.append(task)
        if not self.conferences:
            if task or counts:
                return "Нет конференции: бенчмарк сохранён только в этой сессии и на диск не записан"
            return None
        conference = self.conferences[0]
        conference["customTasks"] = [dict(item) for item in self.custom_tasks]
        conference["benchmarkCounts"] = dict(self.benchmark_counts)
        conference["updatedAt"] = now_ms()
        for other in self.conferences[1:]:
            other.pop("customTasks", None)
            other.pop("benchmarkCounts", None)
        self.touch()
        return None

    def purge_expired(self) -> int:
        cutoff = now_ms() - TRASH_TTL_MS
        before = len(self.chats)
        self.chats = [
            chat for chat in self.chats if not chat.get("deletedAt") or chat.get("deletedAt") > cutoff
        ]
        removed = before - len(self.chats)
        if removed:
            self.generation += 1
        return removed

    def touch(self) -> None:
        self.generation += 1

    def chat(self, chat_id: str) -> Json | None:
        return next((item for item in self.chats if item.get("id") == chat_id), None)

    def conference(self, conference_id: str) -> Json | None:
        return next((item for item in self.conferences if item.get("id") == conference_id), None)

    def model(self, model_id: str) -> Json | None:
        return next((item for item in self.models if item.get("id") == model_id), None)

    def first_live(self) -> Json | None:
        return next((item for item in self.chats if not is_deleted(item)), None)

    def live_chats(self) -> list[Json]:
        return [item for item in self.chats if not is_deleted(item)]

    def conference_chats(self, conference_id: str) -> list[Json]:
        return [
            item
            for item in self.chats
            if item.get("conferenceId") == conference_id and not is_deleted(item)
        ]

    def unsorted_chats(self) -> list[Json]:
        return [item for item in self.chats if item.get("conferenceId") is None and not is_deleted(item)]

    def trash_chats(self) -> list[Json]:
        cutoff = now_ms() - TRASH_TTL_MS
        return [item for item in self.chats if item.get("deletedAt") and item.get("deletedAt") > cutoff]

    def derived(self) -> Json:
        if self._derived_gen == self.generation:
            return self._derived
        self._derived = {
            "cases": collect_hallucination_cases(self.chats, self.models),
            "bug": list_bugfix_folders(self.chats),
            "prompt": list_prompt_folders(self.chats),
        }
        self._derived_gen = self.generation
        return self._derived

    def search_all(self, query: str) -> list[Json]:
        text = (query or "").strip().lower()
        if not text:
            return []
        hits: list[Json] = []
        for conference in self.conferences:
            description = conference.get("description") or ""
            if text in (conference.get("name") or "").lower() or text in description.lower():
                hits.append(
                    {
                        "kind": "conference",
                        "id": conference.get("id"),
                        "title": conference.get("name"),
                        "subtitle": description,
                        "conferenceId": conference.get("id"),
                    }
                )
        for chat in self.chats:
            if is_deleted(chat):
                continue
            if text in (chat.get("title") or "").lower():
                hits.append(
                    {
                        "kind": "chat",
                        "id": chat.get("id"),
                        "title": chat.get("title"),
                        "subtitle": "чат",
                        "conferenceId": chat.get("conferenceId"),
                        "chatId": chat.get("id"),
                    }
                )
            for attachment in chat.get("attachments") or []:
                if text in (attachment.get("name") or "").lower():
                    hits.append(
                        {
                            "kind": "attachment",
                            "id": attachment.get("id"),
                            "title": attachment.get("name"),
                            "subtitle": f"вложение · {chat.get('title')}",
                            "conferenceId": chat.get("conferenceId"),
                            "chatId": chat.get("id"),
                        }
                    )
            for message in chat.get("messages") or []:
                content = message.get("content") or ""
                if text in content.lower():
                    hits.append(
                        {
                            "kind": "message",
                            "id": message.get("id"),
                            "title": content[:72] + ("…" if len(content) > 72 else ""),
                            "subtitle": chat.get("title"),
                            "conferenceId": chat.get("conferenceId"),
                            "chatId": chat.get("id"),
                        }
                    )
        return hits[:40]

    def create_chat(self, conference_id: str | None) -> str:
        chat_id = uid("chat")
        conference = self.conference(conference_id) if conference_id else None
        if conference:
            model_ids = list(conference.get("modelIds") or [])
        else:
            model_ids = [item.get("id") for item in self.models[:2]]
        moment = now_ms()
        chat = {
            "id": chat_id,
            "title": "Новый чат",
            "conferenceId": conference_id,
            "messages": [],
            "viewMode": "compact",
            "modelIds": model_ids,
            "createdAt": moment,
            "updatedAt": moment,
        }
        self.chats.insert(0, chat)
        self.touch()
        return chat_id

    def rename_chat(self, chat_id: str, title: str) -> bool:
        chat = self.chat(chat_id)
        if not chat:
            return False
        chat["title"] = title
        chat["updatedAt"] = now_ms()
        self.touch()
        return True

    def delete_chat(self, chat_id: str) -> bool:
        chat = self.chat(chat_id)
        if not chat:
            return False
        moment = now_ms()
        chat["deletedAt"] = moment
        chat["updatedAt"] = moment
        self.touch()
        return True

    def restore_chat(self, chat_id: str) -> bool:
        chat = self.chat(chat_id)
        if not chat:
            return False
        chat["deletedAt"] = None
        chat["updatedAt"] = now_ms()
        self.touch()
        return True

    def move_chat(self, chat_id: str, conference_id: str | None) -> bool:
        chat = self.chat(chat_id)
        if not chat:
            return False
        if conference_id and not self.conference(conference_id):
            return False
        chat["conferenceId"] = conference_id
        chat["updatedAt"] = now_ms()
        self.touch()
        return True

    def set_view_mode(self, chat_id: str, mode: str) -> bool:
        chat = self.chat(chat_id)
        if not chat or mode not in ("compact", "expanded"):
            return False
        chat["viewMode"] = mode
        self.touch()
        return True

    def _chat_models(self, chat: Json) -> list[Json]:
        found = []
        for model_id in chat.get("modelIds") or []:
            model = self.model(model_id)
            if model:
                found.append(model)
        return found

    def send_message(self, chat_id: str, content: str, citation: Json | None) -> bool:
        chat = self.chat(chat_id)
        text = (content or "").strip()
        if not chat or not text or is_deleted(chat):
            return False
        moment = now_ms()
        user_message: Json = {
            "id": uid("msg"),
            "role": "user",
            "content": text,
            "timestamp": moment,
        }
        if citation and citation.get("messageId") and citation.get("text"):
            user_message["citation"] = {
                "messageId": citation.get("messageId"),
                "text": citation.get("text"),
                "startOffset": int(citation.get("startOffset") or 0),
                "endOffset": int(citation.get("endOffset") or 0),
            }
        if chat.get("isForked"):
            user_message["branchId"] = chat.get("activeForkId")
        chat_models = self._chat_models(chat)
        assistants: list[Json] = []
        cite_text = (citation or {}).get("text") if citation else None
        marked_bugs = marked_bug_count(chat)
        if chat.get("viewMode") == "compact":
            judge = next((item for item in chat_models if item.get("role") == "judge"), None)
            if judge is None and chat_models:
                judge = chat_models[0]
            scientists = [item for item in chat_models if item.get("role") == "scientist"]
            if judge:
                reasoning = [
                    {
                        "modelId": item["id"],
                        "modelRole": "scientist",
                        "text": mock_reasoning(text, item),
                    }
                    for item in scientists
                ]
                reasoning.append(
                    {
                        "modelId": judge["id"],
                        "modelRole": judge.get("role"),
                        "text": mock_reasoning(text, judge),
                    }
                )
                assistant: Json = {
                    "id": uid("msg"),
                    "role": "assistant",
                    "content": mock_reply(text, judge, cite_text, marked_bugs),
                    "modelId": judge.get("id"),
                    "modelRole": judge.get("role"),
                    "timestamp": moment + 1,
                    "conferenceReasoning": reasoning,
                }
                if user_message.get("citation"):
                    assistant["citation"] = dict(user_message["citation"])
                if user_message.get("branchId"):
                    assistant["branchId"] = user_message["branchId"]
                assistants.append(assistant)
        else:
            scientists = [item for item in chat_models if item.get("role") == "scientist"]
            judges = [item for item in chat_models if item.get("role") == "judge"]
            for index, model in enumerate(scientists):
                assistant = {
                    "id": uid("msg"),
                    "role": "assistant",
                    "content": mock_reply(text, model, cite_text, marked_bugs),
                    "modelId": model.get("id"),
                    "modelRole": "scientist",
                    "timestamp": moment + index + 1,
                    "delta": js_round((random.random() * 0.35 + 0.02) * 100) / 100,
                    "reasoning": mock_reasoning(text, model),
                }
                if user_message.get("branchId"):
                    assistant["branchId"] = user_message["branchId"]
                assistants.append(assistant)
            for index, model in enumerate(judges):
                assistant = {
                    "id": uid("msg"),
                    "role": "assistant",
                    "content": f"Синтез: {mock_reply(text, model, cite_text, marked_bugs)}",
                    "modelId": model.get("id"),
                    "modelRole": "judge",
                    "timestamp": moment + len(scientists) + index + 1,
                    "delta": js_round((random.random() * 0.1 + 0.01) * 100) / 100,
                    "reasoning": mock_reasoning(text, model),
                }
                if user_message.get("branchId"):
                    assistant["branchId"] = user_message["branchId"]
                assistants.append(assistant)
        messages = list(chat.get("messages") or [])
        was_empty = len(messages) == 0 and chat.get("title") == "Новый чат"
        messages.extend([user_message, *assistants])
        chat["messages"] = messages
        if chat.get("isForked") and chat.get("activeForkId") and chat.get("forks"):
            extra = [user_message["id"], *[item["id"] for item in assistants]]
            for fork in chat["forks"]:
                if fork.get("id") == chat.get("activeForkId"):
                    fork["messageIds"] = [*(fork.get("messageIds") or []), *extra]
        if was_empty:
            chat["title"] = text[:42] + ("…" if len(text) > 42 else "")
        chat["updatedAt"] = now_ms()
        self.touch()
        return True

    def regenerate_message(self, chat_id: str, message_id: str) -> bool:
        chat = self.chat(chat_id)
        if not chat or is_deleted(chat):
            return False
        messages = chat.get("messages") or []
        index = next((pos for pos, item in enumerate(messages) if item.get("id") == message_id), -1)
        if index < 0:
            return False
        target = messages[index]
        if target.get("role") != "assistant":
            return False
        question = ""
        for cursor in range(index - 1, -1, -1):
            if messages[cursor].get("role") == "user":
                question = messages[cursor].get("content") or ""
                break
        if not question:
            question = "перегенерация ответа"
        model = self.model(target.get("modelId")) or (self.models[0] if self.models else None)
        if not model:
            return False
        scientists = []
        for model_id in chat.get("modelIds") or []:
            found = self.model(model_id)
            if found and found.get("role") == "scientist":
                scientists.append(found)
        moment = now_ms()
        target["content"] = f"[переген.] {mock_reply(question, model, marked_bugs=marked_bug_count(chat))}"
        target["timestamp"] = moment
        if chat.get("viewMode") == "compact" or target.get("conferenceReasoning"):
            target["conferenceReasoning"] = [
                *[
                    {"modelId": item["id"], "modelRole": "scientist", "text": mock_reasoning(question, item)}
                    for item in scientists
                ],
                {
                    "modelId": model.get("id"),
                    "modelRole": model.get("role"),
                    "text": mock_reasoning(question, model),
                },
            ]
        else:
            target["reasoning"] = mock_reasoning(question, model)
            if isinstance(target.get("delta"), (int, float)) and not isinstance(target.get("delta"), bool):
                target["delta"] = js_round((random.random() * 0.3 + 0.02) * 100) / 100
        chat["updatedAt"] = moment
        self.touch()
        return True

    def fork_chat(self, chat_id: str) -> bool:
        chat = self.chat(chat_id)
        if not chat or chat.get("isForked"):
            return False
        moment = now_ms()
        ids = [message.get("id") for message in chat.get("messages") or []]
        fork_a = {"id": uid("fork"), "name": "Ветка A", "messageIds": list(ids), "createdAt": moment}
        fork_b = {"id": uid("fork"), "name": "Ветка B", "messageIds": list(ids), "createdAt": moment}
        chat["isForked"] = True
        chat["forks"] = [fork_a, fork_b]
        chat["activeForkId"] = fork_a["id"]
        chat["updatedAt"] = moment
        self.touch()
        return True

    def unfork_chat(self, chat_id: str) -> bool:
        chat = self.chat(chat_id)
        if not chat or not chat.get("isForked"):
            return False
        keep = chat.get("activeForkId")
        kept = [
            message
            for message in chat.get("messages") or []
            if not message.get("branchId") or message.get("branchId") == keep
        ]
        for message in kept:
            message.pop("branchId", None)
        chat["isForked"] = False
        chat.pop("forks", None)
        chat.pop("activeForkId", None)
        chat["messages"] = kept
        chat["updatedAt"] = now_ms()
        self.touch()
        return True

    def set_active_fork(self, chat_id: str, fork_id: str) -> bool:
        chat = self.chat(chat_id)
        if not chat:
            return False
        forks = chat.get("forks") or []
        if not any(item.get("id") == fork_id for item in forks):
            return False
        chat["activeForkId"] = fork_id
        self.touch()
        return True

    def create_conference(self, name: str) -> str | None:
        cleaned = (name or "").strip()
        if not cleaned:
            return None
        moment = now_ms()
        conference_id = uid("conf")
        self.conferences.append(
            {
                "id": conference_id,
                "name": cleaned,
                "modelIds": [],
                "metricWeights": {"accuracy": 0.25, "coherence": 0.25, "novelty": 0.25, "conciseness": 0.25},
                "apiKeys": {},
                "createdAt": moment,
                "updatedAt": moment,
            }
        )
        self.touch()
        return conference_id

    def update_conference(
        self,
        conference_id: str,
        name: str,
        description: str,
        model_ids: list[str],
        weights: Json,
        api_keys: Json,
    ) -> bool:
        conference = self.conference(conference_id)
        if not conference or not (name or "").strip():
            return False
        conference["name"] = name.strip()
        conference["description"] = description or ""
        conference["modelIds"] = [item for item in model_ids if self.model(item)]
        conference["metricWeights"] = {
            "accuracy": float(weights.get("accuracy", 0.25)),
            "coherence": float(weights.get("coherence", 0.25)),
            "novelty": float(weights.get("novelty", 0.25)),
            "conciseness": float(weights.get("conciseness", 0.25)),
        }
        conference["apiKeys"] = dict(api_keys or {})
        conference["updatedAt"] = now_ms()
        self.touch()
        return True

    def _named_model(self, data: Json) -> tuple[str, str] | None:
        if data.get("provider") not in PROVIDERS or data.get("role") not in ROLES:
            return None
        model_name = (data.get("model") or "").strip()
        name = (data.get("name") or "").strip()
        if not name and model_name:
            role = "судья" if data.get("role") == "judge" else "учёный"
            name = f"{model_name} · {role}"
        if not name or not model_name:
            return None
        return name, model_name

    def save_model(self, model_id: str | None, data: Json) -> str | None:
        named = self._named_model(data)
        if not named:
            return None
        name, model_name = named
        prompt = data.get("systemPrompt")
        if prompt is None:
            prompt = ""
        fields = {
            "name": name,
            "model": model_name,
            "provider": data["provider"],
            "role": data["role"],
            "systemPrompt": prompt,
            "color": data.get("color") or "#3b82f6",
            "isCrossProvider": bool(data.get("isCrossProvider")),
        }
        if model_id:
            current = self.model(model_id)
            if not current:
                return None
            current.update(fields)
            self.touch()
            return model_id
        new_id = uid("m")
        self.models.append({"id": new_id, **fields})
        self.benchmark_counts[new_id] = "1"
        self.touch()
        return new_id

    def delete_model(self, model_id: str) -> bool:
        if not self.model(model_id):
            return False
        self.models = [item for item in self.models if item.get("id") != model_id]
        for conference in self.conferences:
            conference["modelIds"] = [item for item in conference.get("modelIds") or [] if item != model_id]
        for chat in self.chats:
            chat["modelIds"] = [item for item in chat.get("modelIds") or [] if item != model_id]
        self.benchmark_counts.pop(model_id, None)
        self.touch()
        return True

    def toggle_chat_model(self, chat_id: str, model_id: str) -> bool:
        chat = self.chat(chat_id)
        if not chat or not self.model(model_id):
            return False
        ids = list(chat.get("modelIds") or [])
        if model_id in ids:
            ids = [item for item in ids if item != model_id]
        else:
            ids.append(model_id)
        chat["modelIds"] = ids
        chat["updatedAt"] = now_ms()
        self.touch()
        return True

    def get_mark(self, chat: Json, target_id: str) -> Json:
        found = (chat.get("marks") or {}).get(target_id)
        if found:
            return dict(found)
        return {"hallucination": "unmarked", "quality": None}

    def set_mark(self, chat_id: str, target_id: str, patch: Json) -> bool:
        chat = self.chat(chat_id)
        if not chat:
            return False
        if "hallucination" in patch and patch["hallucination"] not in HALLUCINATION_MARKS:
            return False
        marks = dict(chat.get("marks") or {})
        prev = dict(marks.get(target_id) or {"hallucination": "unmarked", "quality": None})
        for key, value in patch.items():
            if key == "flaggedBy" and value is None:
                prev.pop("flaggedBy", None)
            else:
                prev[key] = value
        was_bug = _is_bug_kind((marks.get(target_id) or {}).get("hallucination"))
        marks[target_id] = prev
        chat["marks"] = marks
        chat["updatedAt"] = now_ms()
        self.touch()
        if _is_bug_kind(prev.get("hallucination")) and not was_bug and similar_bug_limit_reached(chat):
            self.notice = SIMILAR_BUG_NOTICE
        return True

    def cycle_hallucination(self, chat_id: str, target_id: str) -> bool:
        chat = self.chat(chat_id)
        if not chat:
            return False
        current = self.get_mark(chat, target_id)
        if current.get("hallucination") == "hallucination":
            body = ((current.get("report") or {}).get("body")) or ""
            back = current.get("flaggedBy") == "auto" or bool(_AUTO_BACK.search(body))
            if back:
                return self.set_mark(
                    chat_id,
                    target_id,
                    {
                        "hallucination": "possible",
                        "flaggedBy": "auto",
                        "report": current.get("report"),
                    },
                )
            return self.set_mark(
                chat_id,
                target_id,
                {"hallucination": "unmarked", "flaggedBy": None, "report": None},
            )
        flagged = (
            "auto"
            if current.get("flaggedBy") == "auto" or current.get("hallucination") == "possible"
            else "operator"
        )
        return self.set_mark(
            chat_id,
            target_id,
            {"hallucination": "hallucination", "flaggedBy": flagged},
        )

    def save_report(self, chat_id: str, target_id: str, mode: str, draft: str, issue_kind: str, checker_note: str) -> bool:
        chat = self.chat(chat_id)
        if not chat or mode not in ("hallucination", "question"):
            return False
        moment = now_ms()
        if mode == "hallucination":
            prev = self.get_mark(chat, target_id)
            stored = (prev.get("report") or {}).get("checkerNote") or ""
            note = checker_note or stored
            report: Json = {"body": (draft or "").strip(), "updatedAt": moment}
            if note:
                report["checkerNote"] = note
            author = (prev.get("report") or {}).get("author")
            if author:
                report["author"] = author
            elif note:
                report["author"] = CHECKER_NAME
            flagged = "auto" if prev.get("flaggedBy") == "auto" else "operator"
            return self.set_mark(
                chat_id,
                target_id,
                {"hallucination": "hallucination", "flaggedBy": flagged, "report": report},
            )
        kind = issue_kind if issue_kind in QUESTION_KINDS else "other"
        issues = dict(chat.get("questionIssues") or {})
        prev = issues.get(target_id) or {}
        note = checker_note or prev.get("checkerNote") or ""
        issue: Json = {
            "flagged": True,
            "status": "confirmed",
            "flaggedBy": "auto" if prev.get("flaggedBy") == "auto" else "operator",
            "kind": kind,
            "note": (draft or "").strip(),
            "updatedAt": moment,
        }
        if note:
            issue["checkerNote"] = note
        author = prev.get("author")
        if author:
            issue["author"] = author
        elif note:
            issue["author"] = CHECKER_NAME
        issues[target_id] = issue
        chat["questionIssues"] = issues
        chat["updatedAt"] = moment
        self.touch()
        return True

    def clear_mark(self, chat_id: str, target_id: str, mode: str) -> bool:
        chat = self.chat(chat_id)
        if not chat:
            return False
        moment = now_ms()
        if mode == "hallucination":
            prev = self.get_mark(chat, target_id)
            body = (prev.get("report") or {}).get("body") or ""
            existing = (prev.get("report") or {}).get("checkerNote")
            checker, human = detach_checker_note(body, existing)
            report: Json = {"body": human, "updatedAt": moment}
            note = checker or existing
            if note:
                report["checkerNote"] = note
            if (prev.get("report") or {}).get("author"):
                report["author"] = prev["report"]["author"]
            return self.set_mark(
                chat_id,
                target_id,
                {
                    "hallucination": "false",
                    "flaggedBy": prev.get("flaggedBy") or "auto",
                    "report": report,
                },
            )
        issues = dict(chat.get("questionIssues") or {})
        prev = issues.get(target_id) or {}
        message = next((item for item in chat.get("messages") or [] if item.get("id") == target_id), None)
        text = (message or {}).get("content") or ""
        kind = prev.get("kind") or infer_question_kind(text)
        issues[target_id] = {
            "flagged": False,
            "status": "false",
            "kind": kind,
            "note": prev.get("note") or "",
            "checkerNote": prev.get("checkerNote") or stock_question_note(kind, text),
            "author": prev.get("author") or CHECKER_NAME,
            "flaggedBy": prev.get("flaggedBy") or "auto",
            "updatedAt": moment,
        }
        chat["questionIssues"] = issues
        chat["updatedAt"] = moment
        self.touch()
        return True

    def check_questions(self, chat_id: str) -> bool:
        chat = self.chat(chat_id)
        if not chat:
            return False
        if (self.background_jobs.get("questions") or {}).get("status") == "running":
            return False
        result = run_question_check(chat)
        changed_flag = bool(result.pop("changed", False))
        self.background_jobs["questions"] = result
        if changed_flag:
            self.touch()
        return changed_flag

    def check_hallucinations(self, chat_id: str) -> bool:
        chat = self.chat(chat_id)
        if not chat:
            return False
        if (self.background_jobs.get("hallucinations") or {}).get("status") == "running":
            return False
        result = run_hallucination_check(chat, self.models)
        changed_flag = result.get("changed")
        focus = result.get("focusMessageId")
        job = {
            key: value
            for key, value in result.items()
            if key not in ("changed", "focusMessageId")
        }
        self.background_jobs["hallucinations"] = job
        if focus:
            self.focus_message_id = focus
        if changed_flag:
            self.touch()
            if similar_bug_limit_reached(chat):
                self.notice = SIMILAR_BUG_NOTICE
        return bool(changed_flag)


workspace = Workspace()
