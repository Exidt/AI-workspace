"""Benchmark, ensemble curve, same-type rank, and hallucination shares."""

from __future__ import annotations

from app.models import Json, i32, imul, js_round, u32
from app.seed import BENCHMARK_TASKS, MODEL_BENCHMARK_PROFILE

SCIENTIST_TOKENS = 1800
JUDGE_TOKENS = 2400
FALLBACK = {
    "physics": 0.6,
    "health": 0.6,
    "work": 0.6,
    "wording": 0.6,
    "math": 0.6,
    "code": 0.6,
    "humor": 0.6,
    "logic": 0.6,
    "hall": 0.15,
}


def js_hash(text: str) -> float:
    value = 2166136261
    for char in text:
        value = i32(i32(value) ^ ord(char))
        value = imul(value, 16777619)
    return u32(value) / 4294967296


def clamp(number: float) -> int:
    return max(0, min(100, js_round(number)))


def _topic_strength(profile: Json, topic: str) -> float:
    if topic == "custom":
        return (profile["wording"] + profile["logic"] + profile["math"]) / 3
    return profile[topic]


def score_model(model: Json, task_list: list[Json] | None = None) -> Json:
    tasks_in = task_list if task_list is not None else BENCHMARK_TASKS
    profile = MODEL_BENCHMARK_PROFILE.get(model.get("id"), FALLBACK)
    tasks = []
    for task in tasks_in:
        wobble = (js_hash(f"{model.get('id')}:{task.get('id')}:{task.get('prompt')}") - 0.5) * 6
        score = clamp(_topic_strength(profile, task.get("topic")) * 100 - profile["hall"] * 22 + wobble)
        tasks.append({"task": task, "score": score, "hallRisk": js_round(profile["hall"] * 100)})
    keys: list[str] = []
    seen: set[str] = set()
    for task in tasks_in:
        key = f"custom:{task.get('topicLabel')}" if task.get("topic") == "custom" else task.get("topic")
        if key not in seen:
            seen.add(key)
            keys.append(key)
    by_topic = []
    for key in keys:
        subset = [
            item
            for item in tasks
            if (
                f"custom:{item['task'].get('topicLabel')}" == key
                if item["task"].get("topic") == "custom"
                else item["task"].get("topic") == key
            )
        ]
        label = subset[0]["task"].get("topicLabel") if subset else key
        topic = subset[0]["task"].get("topic") if subset else "custom"
        average = sum(item["score"] for item in subset) / len(subset) if subset else 0
        by_topic.append({"key": key, "topic": topic, "label": label, "score": clamp(average)})
    score = clamp(sum(item["score"] for item in tasks) / len(tasks)) if tasks else 0
    return {
        "model": model,
        "score": score,
        "hallRisk": js_round(profile["hall"] * 100),
        "byTopic": by_topic,
        "tasks": tasks,
    }


def rank_models(models: list[Json], task_list: list[Json] | None = None) -> list[Json]:
    rows = [score_model(model, task_list) for model in models]
    rows.sort(key=lambda row: (-row["score"], row["hallRisk"]))
    return rows


def hallucination_scores(chats: list[Json], models: list[Json]) -> list[Json]:
    stats: dict[str, Json] = {}
    for chat in chats:
        if chat.get("deletedAt"):
            continue
        marks = chat.get("marks") or {}
        for message in chat.get("messages") or []:
            if message.get("role") != "assistant":
                continue
            for slot in _slots(message, marks):
                if not slot["modelId"]:
                    continue
                kind = ((chat.get("marks") or {}).get(slot["markId"]) or {}).get("hallucination")
                row = stats.setdefault(
                    slot["modelId"],
                    {"answers": 0, "marked": 0, "confirmed": 0, "possible": 0, "falseMarks": 0, "ok": 0},
                )
                row["answers"] += 1
                if kind in ("hallucination", "possible", "false", "ok"):
                    row["marked"] += 1
                    if kind == "hallucination":
                        row["confirmed"] += 1
                    elif kind == "possible":
                        row["possible"] += 1
                    elif kind == "false":
                        row["falseMarks"] += 1
                    else:
                        row["ok"] += 1
    result = []
    for model in models:
        row = stats.get(model.get("id"))
        if not row or row["answers"] == 0:
            continue
        if row["marked"]:
            clean = js_round((1000 * (row["marked"] - row["confirmed"])) / row["marked"]) / 10
        else:
            clean = 100
        inverse = js_round((1000 * (row["answers"] - row["possible"] - row["confirmed"])) / row["answers"]) / 10
        result.append({"model": model, **row, "clean": clean, "inverse": inverse})
    return result


def ensemble_accuracy(scores: list[float]) -> float:
    if not scores:
        return 0
    if len(scores) == 1:
        return scores[0]
    accuracy = (scores[0] + scores[1]) / 2
    for index in range(2, len(scores)):
        member = scores[index]
        gap = max(0, 100 - accuracy)
        accuracy += gap * 0.22 * (member / 100)
    return js_round(accuracy * 10) / 10


def _scores_until(rows: list[Json], count: int) -> list[float]:
    ranked = sorted((row["score"] for row in rows), reverse=True)
    scores = list(ranked[:count])
    last = scores[-1] if scores else 70
    while len(scores) < count:
        last = max(45, last - 3)
        scores.append(last)
    return scores


def _names_until(rows: list[Json], count: int) -> list[str]:
    ranked = [row["model"].get("name") for row in sorted(rows, key=lambda item: -item["score"])]
    names = list(ranked[:count])
    while len(names) < count:
        names.append(f"ещё {len(names) + 1}")
    return names


def progression(rows: list[Json], tokens_each: int, until: int) -> list[Json]:
    limit = max(2, until)
    points: list[Json] = []
    for count in range(2, limit + 1):
        accuracy = ensemble_accuracy(_scores_until(rows, count))
        previous = points[-1] if points else None
        delta = js_round((accuracy - previous["accuracy"]) * 10) / 10 if previous else None
        points.append(
            {
                "count": count,
                "label": str(count),
                "names": _names_until(rows, count),
                "accuracy": accuracy,
                "tokens": count * tokens_each,
                "deltaAccuracy": delta,
                "tokensPerPoint": js_round(tokens_each / delta) if delta and delta > 0 else None,
            }
        )
    return points


def combined_progression(rows: list[Json], scientists: int, judges: int) -> list[Json]:
    sci_rows = [row for row in rows if row["model"].get("role") == "scientist"]
    judge_rows = [row for row in rows if row["model"].get("role") == "judge"]
    steps = []
    scientist_start = min(scientists, 2)
    judge_start = min(judges, 1)
    for count in range(scientist_start, scientists + 1):
        steps.append({"scientists": count, "judges": judge_start})
    for count in range(judge_start + 1, judges + 1):
        steps.append({"scientists": scientists, "judges": count})
    points: list[Json] = []
    for step in steps:
        scores = sorted(
            [
                *_scores_until(sci_rows, step["scientists"]),
                *_scores_until(judge_rows, step["judges"]),
            ],
            reverse=True,
        )
        accuracy = ensemble_accuracy(scores)
        previous = points[-1] if points else None
        delta = js_round((accuracy - previous["accuracy"]) * 10) / 10 if previous else None
        tokens = step["scientists"] * SCIENTIST_TOKENS + step["judges"] * JUDGE_TOKENS
        added = tokens - previous["tokens"] if previous else 0
        points.append(
            {
                "count": step["scientists"] + step["judges"],
                "label": f"{step['scientists']}+{step['judges']}",
                "names": [*_names_until(sci_rows, step["scientists"]), *_names_until(judge_rows, step["judges"])],
                "accuracy": accuracy,
                "tokens": tokens,
                "deltaAccuracy": delta,
                "tokensPerPoint": js_round(added / delta) if delta and delta > 0 else None,
            }
        )
    return points


def optimum_index(points: list[Json]) -> int:
    if len(points) <= 1:
        return 0
    first = points[0]
    best = 0
    best_return = 0
    for index in range(1, len(points)):
        point = points[index]
        extra = point["tokens"] - first["tokens"]
        if extra <= 0:
            continue
        gained = point["accuracy"] - first["accuracy"]
        ret = gained / extra
        if ret > best_return:
            best_return = ret
            best = index
    return best


_MARK_RANK = {"hallucination": 4, "possible": 3, "false": 2, "ok": 1}


def _slots(message: Json, marks: dict | None = None) -> list[Json]:
    """One answer per model on this message.

    Compact chats store the judge both as the message and again inside
    conferenceReasoning. Counting both made the inverse rate look cleaner
    than the marks. A mark on either id still counts for that model.
    """
    marks = marks or {}
    chosen: dict[str, Json] = {}
    order: list[str] = []

    def consider(model_id: str | None, mark_id: str | None) -> None:
        if not model_id:
            return
        kind = (marks.get(mark_id) or {}).get("hallucination")
        score = _MARK_RANK.get(kind, 0)
        current = chosen.get(model_id)
        if current is None:
            order.append(model_id)
            chosen[model_id] = {"modelId": model_id, "markId": mark_id, "kind": kind}
            return
        if score > _MARK_RANK.get(current.get("kind"), 0):
            chosen[model_id] = {"modelId": model_id, "markId": mark_id, "kind": kind}

    for index, entry in enumerate(message.get("conferenceReasoning") or []):
        consider(entry.get("modelId") or message.get("modelId"), f"{message.get('id')}::r{index}")
    consider(message.get("modelId"), message.get("id"))
    return [chosen[model_id] for model_id in order]


def _turns(chat: Json) -> list[Json]:
    turns = []
    current = None
    for message in chat.get("messages") or []:
        if message.get("role") == "user":
            if current:
                turns.append(current)
            current = {"user": message, "assistants": []}
        elif message.get("role") == "assistant" and current:
            current["assistants"].append(message)
    if current:
        turns.append(current)
    return turns


def collect_cases(chats: list[Json], kind: str) -> list[Json]:
    cases = []
    for chat in chats:
        if chat.get("deletedAt"):
            continue
        for turn in _turns(chat):
            issue = (chat.get("questionIssues") or {}).get(turn["user"].get("id")) or {}
            if kind == "question" and issue.get("status") == "false":
                continue
            by_model: dict[str, str] = {}
            for assistant in turn["assistants"]:
                for slot in _slots(assistant, chat.get("marks")):
                    if not slot["modelId"]:
                        continue
                    mark = slot.get("kind")
                    if mark is None:
                        mark = ((chat.get("marks") or {}).get(slot["markId"]) or {}).get("hallucination")
                    if mark not in ("ok", "false", "possible", "hallucination"):
                        continue
                    failed = mark in ("possible", "hallucination")
                    if failed:
                        by_model[slot["modelId"]] = "failed"
                    elif by_model.get(slot["modelId"]) != "failed":
                        by_model[slot["modelId"]] = "handled"
            if not by_model:
                continue
            if kind == "hallucination" and not any(verdict == "failed" for verdict in by_model.values()):
                continue
            cases.append(
                {
                    "id": f"{chat.get('id')}:{turn['user'].get('id')}",
                    "prompt": re_collapse(turn["user"].get("content") or ""),
                    "byModel": by_model,
                }
            )
    return cases


def re_collapse(text: str) -> str:
    return " ".join((text or "").split())


def rank_on_cases(models: list[Json], cases: list[Json]) -> list[Json]:
    wins: dict[str, int] = {}
    losses: dict[str, int] = {}
    for item in cases:
        handled = [model_id for model_id, verdict in item["byModel"].items() if verdict == "handled"]
        failed = [model_id for model_id, verdict in item["byModel"].items() if verdict == "failed"]
        if not handled or not failed:
            continue
        for model_id in handled:
            wins[model_id] = wins.get(model_id, 0) + 1
        for model_id in failed:
            losses[model_id] = losses.get(model_id, 0) + 1
    rows = []
    for model in models:
        handled = 0
        failed = 0
        for item in cases:
            verdict = item["byModel"].get(model.get("id"))
            if verdict == "handled":
                handled += 1
            elif verdict == "failed":
                failed += 1
        judged = handled + failed
        inverse = js_round((1000 * handled) / judged) / 10 if judged else 0
        rows.append(
            {
                "model": model,
                "judged": judged,
                "handled": handled,
                "failed": failed,
                "inverse": inverse,
                "sharedWins": wins.get(model.get("id"), 0),
                "sharedLosses": losses.get(model.get("id"), 0),
            }
        )
    rows.sort(key=lambda row: (-row["inverse"], -row["judged"], row["model"].get("name") or ""))
    return rows


def expand_rows(rows: list[Json], counts: dict[str, str]) -> list[Json]:
    expanded = []
    for row in rows:
        raw = str(counts.get(row["model"].get("id"), "1")).strip()
        if not raw.isdigit() or raw.startswith("0"):
            continue
        count = int(raw)
        if count < 1:
            continue
        expanded.extend([row] * count)
    return expanded
