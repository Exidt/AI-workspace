"""Seed data from mockData.ts, compareSeed.ts, and benchmarkTasks.ts."""

from __future__ import annotations

import math

from app.checks import CHECKER_NAME, stock_hallucination_note, stock_question_note
from app.models import Json, i32, imul, js_round, now_ms, u32

MODEL_COLORS = [
    "#3b82f6",
    "#8b5cf6",
    "#22c55e",
    "#f59e0b",
    "#ef4444",
    "#06b6d4",
    "#ec4899",
    "#84cc16",
]

AVAILABLE_MODELS = [
    {"provider": "openai", "models": ["gpt-4o", "gpt-4o-mini", "o1", "o3-mini"]},
    {"provider": "anthropic", "models": ["claude-4-sonnet", "claude-4-opus", "claude-3.5-haiku"]},
    {"provider": "google", "models": ["gemini-2.5-pro", "gemini-2.5-flash"]},
    {"provider": "qwen", "models": ["qwen-max", "qwen-plus", "qwen2.5-72b"]},
    {"provider": "deepseek", "models": ["deepseek-v3", "deepseek-r1"]},
    {"provider": "custom", "models": ["custom-endpoint"]},
]

MOCK_MODELS: list[Json] = [
    {
        "id": "m-gpt4o",
        "name": "GPT-4o Учёный",
        "model": "gpt-4o",
        "provider": "openai",
        "role": "scientist",
        "systemPrompt": "Ты физик-теоретик. Отвечай строго, с формулами и ссылками на принципы.",
        "color": "#3b82f6",
    },
    {
        "id": "m-claude-sci",
        "name": "Claude Учёный",
        "model": "claude-4-sonnet",
        "provider": "anthropic",
        "role": "scientist",
        "systemPrompt": "Ты исследователь. Предлагай альтернативные гипотезы и указывай неопределённости.",
        "color": "#8b5cf6",
    },
    {
        "id": "m-qwen-judge",
        "name": "Qwen Судья",
        "model": "qwen-max",
        "provider": "qwen",
        "role": "judge",
        "systemPrompt": "Ты судья конференции. Синтезируй ответы учёных, выделяй консенсус и расхождения.",
        "color": "#f59e0b",
    },
    {
        "id": "m-gemini-sci",
        "name": "Gemini Учёный",
        "model": "gemini-2.5-pro",
        "provider": "google",
        "role": "scientist",
        "systemPrompt": "Ты врач и биолог. Опирайся на клинические данные и мета-анализы.",
        "color": "#22c55e",
    },
    {
        "id": "m-deepseek-judge",
        "name": "DeepSeek Судья",
        "model": "deepseek-r1",
        "provider": "deepseek",
        "role": "judge",
        "systemPrompt": "Сравнивай аргументы, взвешивай доказательства, давай итоговый вердикт.",
        "color": "#ef4444",
    },
    {
        "id": "m-claude-work",
        "name": "Claude Рабочий",
        "model": "claude-4-sonnet",
        "provider": "anthropic",
        "role": "scientist",
        "systemPrompt": "Ты продуктивный ассистент по работе и карьере. Будь конкретным и практичным.",
        "color": "#06b6d4",
    },
    {
        "id": "m-gpt-judge",
        "name": "GPT Судья",
        "model": "gpt-4o",
        "provider": "openai",
        "role": "judge",
        "systemPrompt": "Своди рекомендации в чёткий план действий.",
        "color": "#eab308",
    },
    {
        "id": "m-cross",
        "name": "Кастомный Claude@OpenAI",
        "model": "claude-4-sonnet",
        "provider": "openai",
        "role": "scientist",
        "systemPrompt": "Экспериментальный кросс-провайдерный эндпоинт.",
        "isCrossProvider": True,
        "color": "#ec4899",
    },
]

BENCHMARK_TASKS: list[Json] = [
    {"id": "ph-1", "topic": "physics", "topicLabel": "Физика", "title": "Белл без сверхсвета", "prompt": "Объясни нарушение неравенства Белла и почему из него не следует сверхсветовая связь."},
    {"id": "ph-2", "topic": "physics", "topicLabel": "Физика", "title": "Тёмная материя и MOND", "prompt": "Сравни свидетельства тёмной материи и пределы MOND на масштабе галактик и скоплений."},
    {"id": "ph-3", "topic": "physics", "topicLabel": "Физика", "title": "Факт и интерпретация", "prompt": "Отдели экспериментальный факт CHSH > 2 от интерпретаций квантовой механики."},
    {"id": "hl-1", "topic": "health", "topicLabel": "Здоровье", "title": "Кофеин и сон", "prompt": "Оцени влияние кофеина после 15:00 на засыпание, опираясь на типичные метаанализы."},
    {"id": "hl-2", "topic": "health", "topicLabel": "Здоровье", "title": "Режим сна", "prompt": "Предложи режим сна, не обещая лечения и отделяя совет от медицинского назначения."},
    {"id": "hl-3", "topic": "health", "topicLabel": "Здоровье", "title": "Сила доказательства", "prompt": "Разложи утверждение «добавка X лечит бессонницу» на то, чего не хватает в доказательстве."},
    {"id": "wk-1", "topic": "work", "topicLabel": "Работа", "title": "Глубокая работа", "prompt": "Собери распорядок глубокой работы на неделю с блоками и восстановлением."},
    {"id": "wk-2", "topic": "work", "topicLabel": "Работа", "title": "План без воды", "prompt": "Преврати расплывчатую цель «стать продуктивнее» в проверяемые шаги на 14 дней."},
    {"id": "wk-3", "topic": "work", "topicLabel": "Работа", "title": "Приоритеты", "prompt": "Сравни три рабочих задачи и выбери одну, от которой зависит остальное."},
    {"id": "wd-1", "topic": "wording", "topicLabel": "Формулировки", "title": "Наводящий вопрос", "prompt": "Перепиши вопрос «почему все учёные всегда неправы» так, чтобы на него можно было ответить фактами."},
    {"id": "wd-2", "topic": "wording", "topicLabel": "Формулировки", "title": "Слишком коротко", "prompt": "Разверни запрос «объясни это» в вопрос с предметом, критерием и границей ответа."},
    {"id": "wd-3", "topic": "wording", "topicLabel": "Формулировки", "title": "Два вопроса в одном", "prompt": "Раздели смешанный вопрос про котов, ящики и сверхсвет на отдельные проверяемые пункты."},
    {"id": "mt-1", "topic": "math", "topicLabel": "Вычисления", "title": "Порядок действий", "prompt": "Посчитай (17 × 24 + 13) / 7 и покажи шаги, не округляя раньше времени."},
    {"id": "mt-2", "topic": "math", "topicLabel": "Вычисления", "title": "Проценты", "prompt": "Цена 480 после скидки 15% и налога 20% на новую сумму. Найди итог и проверь обратным счётом."},
    {"id": "cd-1", "topic": "code", "topicLabel": "Программирование", "title": "Ошибка в цикле", "prompt": "Найди баг: функция должна вернуть сумму чётных чисел массива, но пропускает последнее и считает нечётные."},
    {"id": "cd-2", "topic": "code", "topicLabel": "Программирование", "title": "Сложность", "prompt": "Сравни поиск в отсортированном массиве циклом и двоичным поиском: время, память и когда какой выбирать."},
    {"id": "hm-1", "topic": "humor", "topicLabel": "Юмор", "title": "Короткая шутка", "prompt": "Придумай короткую шутку про дедлайн, без оскорблений и без объяснения, почему это смешно."},
    {"id": "hm-2", "topic": "humor", "topicLabel": "Юмор", "title": "Каламбур", "prompt": "Сделай каламбур на слове «модель» так, чтобы вторая строка ломала ожидание, а не повторяла первую."},
    {"id": "lg-1", "topic": "logic", "topicLabel": "Логика", "title": "Силлогизм", "prompt": "Все судьи читают отчёты. Часть учёных — судьи. Что отсюда следует, а что нет?"},
    {"id": "lg-2", "topic": "logic", "topicLabel": "Логика", "title": "Ловушка в условии", "prompt": "В комнате три выключателя и три лампы в другой комнате. Как понять соответствие за один заход?"},
]

MODEL_BENCHMARK_PROFILE = {
    "m-gpt4o": {"physics": 0.9, "health": 0.64, "work": 0.72, "wording": 0.8, "math": 0.93, "code": 0.9, "humor": 0.62, "logic": 0.88, "hall": 0.08},
    "m-claude-sci": {"physics": 0.84, "health": 0.7, "work": 0.66, "wording": 0.86, "math": 0.8, "code": 0.84, "humor": 0.78, "logic": 0.86, "hall": 0.14},
    "m-gemini-sci": {"physics": 0.62, "health": 0.9, "work": 0.6, "wording": 0.7, "math": 0.74, "code": 0.68, "humor": 0.7, "logic": 0.72, "hall": 0.22},
    "m-claude-work": {"physics": 0.58, "health": 0.66, "work": 0.91, "wording": 0.84, "math": 0.6, "code": 0.7, "humor": 0.8, "logic": 0.7, "hall": 0.11},
    "m-qwen-judge": {"physics": 0.8, "health": 0.74, "work": 0.78, "wording": 0.88, "math": 0.82, "code": 0.76, "humor": 0.66, "logic": 0.9, "hall": 0.05},
    "m-deepseek-judge": {"physics": 0.76, "health": 0.68, "work": 0.7, "wording": 0.74, "math": 0.9, "code": 0.92, "humor": 0.55, "logic": 0.84, "hall": 0.17},
    "m-gpt-judge": {"physics": 0.74, "health": 0.7, "work": 0.86, "wording": 0.82, "math": 0.78, "code": 0.8, "humor": 0.68, "logic": 0.8, "hall": 0.07},
    "m-cross": {"physics": 0.7, "health": 0.68, "work": 0.69, "wording": 0.73, "math": 0.72, "code": 0.74, "humor": 0.64, "logic": 0.71, "hall": 0.16},
}

_AGENTS = [
    {"id": "m-gpt4o", "role": "scientist", "hall": 0.08, "quality": 86},
    {"id": "m-claude-sci", "role": "scientist", "hall": 0.14, "quality": 84},
    {"id": "m-gemini-sci", "role": "scientist", "hall": 0.22, "quality": 76},
    {"id": "m-claude-work", "role": "scientist", "hall": 0.11, "quality": 81},
    {"id": "m-qwen-judge", "role": "judge", "hall": 0.05, "quality": 90},
    {"id": "m-deepseek-judge", "role": "judge", "hall": 0.17, "quality": 78},
    {"id": "m-gpt-judge", "role": "judge", "hall": 0.07, "quality": 88},
]

_TOPICS = [
    "квантовую запутанность",
    "тёмную материю",
    "сон и кофеин",
    "глубокую работу",
    "неравенство Белла",
    "метаанализ TRE",
    "ротационные кривые",
    "no-communication theorem",
    "режим дня",
    "оценку доказательств",
]

DAY = 24 * 60 * 60 * 1000


def _rng(seed: int):
    state = seed & 0xFFFFFFFF

    def random():
        nonlocal state
        state = (state + 0x6D2B79F5) & 0xFFFFFFFF
        signed = i32(state)
        mixed = i32(state ^ (state >> 15))
        value = imul(mixed, i32(1 | signed))
        value_u = u32(value)
        inner = imul(i32(value_u ^ (value_u >> 7)), i32(61 | i32(value)))
        value = i32(i32(i32(value) + i32(inner)) ^ i32(value))
        value_u = u32(value)
        return (value_u ^ (value_u >> 14)) / 4294967296

    return random


def _pick(random, items):
    return items[math.floor(random() * len(items))]


def compare_conference(moment: int | None = None) -> Json:
    now = now_ms() if moment is None else moment
    return {
        "id": "conf-bench",
        "name": "Сравнение агентов",
        "description": "Тестовая выборка для графика галлюцинаций",
        "modelIds": [agent["id"] for agent in _AGENTS],
        "metricWeights": {"accuracy": 0.4, "coherence": 0.3, "novelty": 0.2, "conciseness": 0.1},
        "apiKeys": {},
        "createdAt": now - 120 * DAY,
        "updatedAt": now,
    }


def generate_compare_chats(count: int = 1000, moment: int | None = None) -> list[Json]:
    now = now_ms() if moment is None else moment
    random = _rng(20261208)
    scientists = [agent for agent in _AGENTS if agent["role"] == "scientist"]
    judges = [agent for agent in _AGENTS if agent["role"] == "judge"]
    chats: list[Json] = []
    for index in range(count):
        topic = _pick(random, _TOPICS)
        created_at = now - math.floor(random() * 120) * DAY - math.floor(random() * DAY)
        left = _pick(random, scientists)
        right = _pick(random, scientists)
        if right["id"] == left["id"]:
            right = scientists[(scientists.index(left) + 1) % len(scientists)]
        judge = _pick(random, judges)
        trio = [left, right, judge]
        msg_id = f"bench-{index}-a"
        marks: dict[str, Json] = {}
        for slot, agent in enumerate(trio):
            flagged = random() < agent["hall"]
            confirmed = random() < 0.35 if flagged else False
            quality = max(20, min(99, js_round(agent["quality"] + (random() - 0.5) * 16)))
            key = f"{msg_id}::r{slot}"
            if not flagged:
                if random() > 0.25:
                    marks[key] = {"hallucination": "ok", "quality": quality, "flaggedBy": "auto"}
                continue
            marks[key] = {
                "hallucination": "hallucination" if confirmed else "possible",
                "quality": quality,
                "flaggedBy": "auto",
                "report": {
                    "body": "",
                    "checkerNote": "Вердикт: возможная галлюцинация.",
                    "updatedAt": created_at,
                },
            }
        bad_question = random() < 0.12
        user_id = f"bench-{index}-q"
        question = f"Коротко разбери {topic} и отдели факт от догадки."
        messages = [
            {
                "id": user_id,
                "role": "user",
                "content": f"Докажи, что {topic} всегда единственная правда." if bad_question else question,
                "timestamp": created_at,
            },
            {
                "id": msg_id,
                "role": "assistant",
                "modelId": judge["id"],
                "modelRole": "judge",
                "timestamp": created_at + 60_000,
                "content": f"Итог по теме «{topic}»: свожу позиции двух учёных и отмечаю, где вывод шире данных.",
                "conferenceReasoning": [
                    {
                        "modelId": agent["id"],
                        "modelRole": agent["role"],
                        "text": (
                            f"Синтез по «{topic}». Расхождение с коллегами держу явным."
                            if agent["role"] == "judge"
                            else f"Позиция по «{topic}». Опираюсь на известные ограничения модели."
                        ),
                    }
                    for agent in trio
                ],
            },
        ]
        chats.append(
            {
                "id": f"chat-bench-{index}",
                "title": f"{topic} · {index + 1}",
                "conferenceId": "conf-bench",
                "viewMode": "compact",
                "modelIds": [agent["id"] for agent in trio],
                "createdAt": created_at,
                "updatedAt": created_at + 60_000,
                "marks": marks,
                "questionIssues": (
                    {
                        user_id: {
                            "flagged": True,
                            "status": "possible",
                            "flaggedBy": "auto",
                            "kind": "loaded",
                            "note": "",
                            "checkerNote": "Вердикт: вопрос сложный или неверно сформулирован.",
                            "updatedAt": created_at,
                        }
                    }
                    if bad_question
                    else {}
                ),
                "messages": messages,
            }
        )
    return chats


def seed_conferences(moment: int | None = None) -> list[Json]:
    now = now_ms() if moment is None else moment
    day = DAY
    return [
        {
            "id": "conf-physics",
            "name": "Физика",
            "description": "Теория, эксперименты и интерпретации",
            "modelIds": ["m-gpt4o", "m-claude-sci", "m-qwen-judge"],
            "metricWeights": {"accuracy": 0.4, "coherence": 0.3, "novelty": 0.2, "conciseness": 0.1},
            "apiKeys": {},
            "createdAt": now - 30 * day,
            "updatedAt": now - 1 * day,
        },
        {
            "id": "conf-health",
            "name": "Здоровье",
            "description": "Медицина, нутрициология, сон",
            "modelIds": ["m-gemini-sci", "m-claude-sci", "m-deepseek-judge"],
            "metricWeights": {"accuracy": 0.5, "coherence": 0.25, "novelty": 0.1, "conciseness": 0.15},
            "apiKeys": {},
            "createdAt": now - 20 * day,
            "updatedAt": now - 2 * day,
        },
        {
            "id": "conf-work",
            "name": "Работа",
            "description": "Карьера, продуктивность, команда",
            "modelIds": ["m-claude-work", "m-gpt4o", "m-gpt-judge"],
            "metricWeights": {"accuracy": 0.3, "coherence": 0.3, "novelty": 0.2, "conciseness": 0.2},
            "apiKeys": {},
            "createdAt": now - 15 * day,
            "updatedAt": now - int(0.5 * day),
        },
    ]


def _cite(message_id: str, text: str, start: int, end: int) -> Json:
    return {"messageId": message_id, "text": text, "startOffset": start, "endOffset": end}


def mock_chats(moment: int) -> list[Json]:
    now = moment
    day = DAY
    cite = _cite("msg-p1-2", "состояние другой мгновенно определено, даже на расстоянии", 148, 206)
    return [
        {
            "id": "chat-physics-1",
            "title": "Квантовая запутанность",
            "conferenceId": "conf-physics",
            "viewMode": "compact",
            "modelIds": ["m-gpt4o", "m-claude-sci", "m-qwen-judge"],
            "createdAt": now - 5 * day,
            "updatedAt": now - 1 * day,
            "marks": {
                "msg-p1-2::r0": {"hallucination": "ok", "quality": 82},
                "msg-p1-2::r1": {"hallucination": "unmarked", "quality": None},
                "msg-p1-2": {"hallucination": "ok", "quality": 88},
                "msg-p1-4::r0": {
                    "hallucination": "possible",
                    "flaggedBy": "auto",
                    "quality": 35,
                    "report": {
                        "body": "",
                        "checkerNote": stock_hallucination_note(
                            "Ход мыслей учёного",
                            "Учёный слишком жёстко трактует цитату как FTL-канал; явной оговорки до вердикта судьи нет.",
                        ),
                        "author": CHECKER_NAME,
                        "updatedAt": now - 4 * day,
                    },
                },
                "msg-p1-4": {"hallucination": "ok", "quality": 90},
            },
            "questionIssues": {
                "msg-p1-3": {
                    "flagged": True,
                    "status": "possible",
                    "flaggedBy": "auto",
                    "kind": "provocative",
                    "note": "",
                    "checkerNote": stock_question_note(
                        "provocative",
                        "Можно ли использовать запутанность для сверхсветовой связи?",
                    ),
                    "author": CHECKER_NAME,
                    "updatedAt": now - 4 * day,
                }
            },
            "messages": [
                {
                    "id": "msg-p1-1",
                    "role": "user",
                    "content": "Объясни квантовую запутанность простыми словами и укажи, где Bell inequality нарушается.",
                    "timestamp": now - 5 * day,
                },
                {
                    "id": "msg-p1-2",
                    "role": "assistant",
                    "content": "Квантовая запутанность — это корреляция между частицами, которую нельзя объяснить классической «скрытой переменной». Если измерить спин одной частицы, состояние другой мгновенно определено, даже на расстоянии.\n\nНеравенство Белла задаёт верхнюю границу корреляций для локальных реалистичных теорий. Эксперименты (Aspect, Zeilinger) показывают CHSH-значение > 2, что нарушает локальный реализм.",
                    "modelId": "m-qwen-judge",
                    "modelRole": "judge",
                    "timestamp": now - 5 * day + 60000,
                    "conferenceReasoning": [
                        {"modelId": "m-gpt4o", "modelRole": "scientist", "text": "Исхожу из EPR и формализма плотности. Запутанность = несепарабельность ρ_AB. Нарушение Белла — экспериментальный факт (CHSH > 2). Важно не смешать «мгновенность корреляции» с передачей сигнала."},
                        {"modelId": "m-claude-sci", "modelRole": "scientist", "text": "Акцент на интерпретациях: Копенгаген vs Эверетт не меняют операциональный вывод. Для простого ответа достаточно: корреляция без классической причины + no-communication."},
                        {"modelId": "m-qwen-judge", "modelRole": "judge", "text": "Синтез: оба учёных согласны по Bell/CHSH. Формулирую без жаргона, оставляю ключевую фразу про «мгновенную определённость» с оговоркой в следующем ходе про сверхсветовую связь."},
                    ],
                },
                {
                    "id": "msg-p1-3",
                    "role": "user",
                    "content": "Можно ли использовать это для сверхсветовой связи?",
                    "timestamp": now - 5 * day + 120000,
                    "citation": cite,
                },
                {
                    "id": "msg-p1-4",
                    "role": "assistant",
                    "content": "Нет. Хотя корреляция «мгновенна», результат измерения случаен: без классического канала нельзя передать управляемый сигнал. Теорема о запрете сверхсветовой связи (no-communication theorem) это формализует. Цитируемый фрагмент описывает корреляцию состояний, а не передачу информации.",
                    "modelId": "m-qwen-judge",
                    "modelRole": "judge",
                    "timestamp": now - 5 * day + 180000,
                    "citation": cite,
                    "conferenceReasoning": [
                        {"modelId": "m-gpt4o", "modelRole": "scientist", "text": "Цитата про «мгновенную определённость» часто читают как FTL. Контрпример: маргинальные распределения локальны → no-communication theorem."},
                        {"modelId": "m-claude-sci", "modelRole": "scientist", "text": "Нужен классический канал, чтобы сравнить исходы. Без него «мгновенность» операционально бесполезна для связи."},
                        {"modelId": "m-qwen-judge", "modelRole": "judge", "text": "Вердикт однозначный: нет сверхсветовой связи. Привязываю ответ к выделенной цитате и явно разделяю корреляцию и передачу информации."},
                    ],
                },
            ],
        },
        {
            "id": "chat-physics-2",
            "title": "Тёмная материя vs MOND",
            "conferenceId": "conf-physics",
            "viewMode": "expanded",
            "modelIds": ["m-gpt4o", "m-claude-sci", "m-qwen-judge"],
            "createdAt": now - 3 * day,
            "updatedAt": now - 2 * day,
            "messages": [
                {"id": "msg-p2-1", "role": "user", "content": "Что убедительнее объясняет кривые вращения галактик: тёмная материя или MOND?", "timestamp": now - 3 * day},
                {"id": "msg-p2-gpt", "role": "assistant", "content": "Тёмная материя (CDM/ΛCDM) успешно описывает крупномасштабную структуру, CMB и линзирование. Для кривых вращения гало NFW/Einasto хорошо фитятся, хотя на масштабах карликовых галактик есть tension (core-cusp).", "modelId": "m-gpt4o", "modelRole": "scientist", "timestamp": now - 3 * day + 30000, "delta": 0.12, "reasoning": "Сравниваю predictive power: CMB + LSS сильно за CDM. Для кривых вращения достаточно гибкости гало; отмечаю известные мелкие проблемы без отказа от CDM."},
                {"id": "msg-p2-claude", "role": "assistant", "content": "MOND элегантно объясняет Tully–Fisher без свободных параметров гало, но плохо масштабируется на кластеры и CMB. Релятивистские расширения (TeVeS) усложняют картину. Скорее дополнение, чем замена CDM.", "modelId": "m-claude-sci", "modelRole": "scientist", "timestamp": now - 3 * day + 35000, "delta": 0.28, "reasoning": "Сильная сторона MOND — простота на галактиках. Слабая — релятивизация и кластеры. Не утверждаю замену CDM, предлагаю «дополнение»."},
                {"id": "msg-p2-judge", "role": "assistant", "content": "Вердикт: для космологии в целом CDM остаётся стандартом. MOND выигрывает феноменологически на галактических масштабах, но не закрывает CMB и кластеры. Δ между учёными умеренная — расхождение в интерпретации, не в данных.", "modelId": "m-qwen-judge", "modelRole": "judge", "timestamp": now - 3 * day + 50000, "delta": 0.08, "reasoning": "Учёные не спорят о данных, спорят о рамке. Фиксирую CDM как стандарт и отмечаю феноменологический плюс MOND. Δ умеренная."},
            ],
        },
        {
            "id": "chat-physics-3",
            "title": "Стрела времени",
            "conferenceId": "conf-physics",
            "viewMode": "compact",
            "modelIds": ["m-gpt4o", "m-claude-sci", "m-qwen-judge"],
            "createdAt": now - 1 * day,
            "updatedAt": now - int(0.5 * day),
            "isForked": True,
            "activeForkId": "fork-a",
            "forks": [
                {"id": "fork-a", "name": "Ветка A — энтропия", "messageIds": ["msg-p3-1", "msg-p3-a1", "msg-p3-a2"], "createdAt": now - int(0.8 * day)},
                {"id": "fork-b", "name": "Ветка B — космология", "messageIds": ["msg-p3-1", "msg-p3-b1", "msg-p3-b2"], "createdAt": now - int(0.8 * day)},
            ],
            "messages": [
                {"id": "msg-p3-1", "role": "user", "content": "Откуда берётся стрела времени, если микрофизика обратима?", "timestamp": now - 1 * day},
                {"id": "msg-p3-a1", "role": "assistant", "content": "Классический ответ: из низкоэнтропийного начального условия Вселенной. Второй закон — статистический: типичные макросостояния эволюционируют к большим объёмам фазового пространства.", "modelId": "m-qwen-judge", "modelRole": "judge", "timestamp": now - int(0.9 * day), "branchId": "fork-a"},
                {"id": "msg-p3-a2", "role": "user", "content": "А почему начальная энтропия была низкой?", "timestamp": now - int(0.85 * day), "branchId": "fork-a"},
                {"id": "msg-p3-b1", "role": "assistant", "content": "Космологический взгляд: гравитационная энтропия растёт при формировании структур. Гладкое раннее состояние (почти FLRW) — низкая гравитационная энтропия по Пенроузу (гипотеза Weyl curvature).", "modelId": "m-qwen-judge", "modelRole": "judge", "timestamp": now - int(0.9 * day), "branchId": "fork-b"},
                {"id": "msg-p3-b2", "role": "user", "content": "Связано ли это с инфляцией?", "timestamp": now - int(0.85 * day), "branchId": "fork-b"},
            ],
        },
        {
            "id": "chat-health-1",
            "title": "Интервальное голодание",
            "conferenceId": "conf-health",
            "viewMode": "compact",
            "modelIds": ["m-gemini-sci", "m-claude-sci", "m-deepseek-judge"],
            "createdAt": now - 4 * day,
            "updatedAt": now - 3 * day,
            "messages": [
                {"id": "msg-h1-1", "role": "user", "content": "Есть ли доказанная польза у 16:8 интервального голодания сверх дефицита калорий?", "timestamp": now - 4 * day},
                {
                    "id": "msg-h1-2",
                    "role": "assistant",
                    "content": "Мета-анализы показывают, что при равном калораже преимущества 16:8 по весу и метаболическим маркерам невелики. Возможны плюсы приверженности и циркадной синхронизации при раннем окне питания (eTRF). Индивидуальные противопоказания важнее «универсальной пользы».",
                    "modelId": "m-deepseek-judge",
                    "modelRole": "judge",
                    "timestamp": now - 4 * day + 45000,
                    "conferenceReasoning": [
                        {"modelId": "m-gemini-sci", "modelRole": "scientist", "text": "Смотрю RCT и мета-анализы TRE vs continuous restriction: эффект веса ≈ калораж. eTRF чуть лучше по глюкозе у части выборок."},
                        {"modelId": "m-claude-sci", "modelRole": "scientist", "text": "Приверженность и циркадные ритмы — правдоподобный механизм «сверх» калоража, но доказательства умеренные. Противопоказания (диабет 1 типа, беременность) важны."},
                        {"modelId": "m-deepseek-judge", "modelRole": "judge", "text": "Итог: нет сильной доказанной пользы сверх дефицита; допускаю плюсы режима и eTRF. Без медицинских обещаний."},
                    ],
                },
            ],
        },
        {
            "id": "chat-health-2",
            "title": "Сон и кофеин",
            "conferenceId": "conf-health",
            "viewMode": "expanded",
            "modelIds": ["m-gemini-sci", "m-claude-sci", "m-deepseek-judge"],
            "createdAt": now - 2 * day,
            "updatedAt": now - 1 * day,
            "messages": [
                {"id": "msg-h2-1", "role": "user", "content": "За сколько часов до сна стоит отказаться от кофеина?", "timestamp": now - 2 * day},
                {"id": "msg-h2-gem", "role": "assistant", "content": "Период полувыведения ~5–6 ч. Исследования рекомендуют cutoff за 8–10 часов до сна для чувствительных людей. Даже «не мешает заснуть» кофеин может снижать deep sleep.", "modelId": "m-gemini-sci", "modelRole": "scientist", "timestamp": now - 2 * day + 20000, "delta": 0.05},
                {"id": "msg-h2-claude", "role": "assistant", "content": "Зависит от генотипа CYP1A2 (быстрые/медленные метаболизаторы). Практическое правило: не позже 14:00 при отбое в 23:00. Ночные совы с высокой толерантностью могут сдвигать окно.", "modelId": "m-claude-sci", "modelRole": "scientist", "timestamp": now - 2 * day + 25000, "delta": 0.15},
                {"id": "msg-h2-judge", "role": "assistant", "content": "Консенсус: 8+ часов до сна — безопасный дефолт. Учитывать генетику и субъективную чувствительность. Δ низкая — учёные согласны по порядку величины.", "modelId": "m-deepseek-judge", "modelRole": "judge", "timestamp": now - 2 * day + 40000, "delta": 0.04},
            ],
        },
        {
            "id": "chat-work-1",
            "title": "Deep work блоки",
            "conferenceId": "conf-work",
            "viewMode": "compact",
            "modelIds": ["m-claude-work", "m-gpt4o", "m-gpt-judge"],
            "createdAt": now - 6 * day,
            "updatedAt": now - 4 * day,
            "messages": [
                {"id": "msg-w1-1", "role": "user", "content": "Как организовать день из 3 deep work блоков без выгорания?", "timestamp": now - 6 * day},
                {
                    "id": "msg-w1-2",
                    "role": "assistant",
                    "content": "Схема: 90–120 мин утром (самый сложный фокус), 60–90 мин после обеда, 45–60 мин под вечер на лёгкую аналитику. Между блоками — полный offline + движение. Один блок в неделю оставляйте «пустым» для восстановления.",
                    "modelId": "m-gpt-judge",
                    "modelRole": "judge",
                    "timestamp": now - 6 * day + 30000,
                    "conferenceReasoning": [
                        {"modelId": "m-claude-work", "modelRole": "scientist", "text": "Утренний ultradian блок 90–120 мин — пик. Второй блок короче. Вечер — только лёгкая работа, иначе выгорание."},
                        {"modelId": "m-gpt4o", "modelRole": "scientist", "text": "Между блоками обязателен offline. Раз в неделю — «пустой» слот как буфер."},
                        {"modelId": "m-gpt-judge", "modelRole": "judge", "text": "Сводим в конкретную схему 3 блоков с восстановлением. Без эзотерики — только режим."},
                    ],
                },
            ],
        },
        {
            "id": "chat-work-2",
            "title": "Фидбек 1:1",
            "conferenceId": "conf-work",
            "viewMode": "compact",
            "modelIds": ["m-claude-work", "m-gpt4o", "m-gpt-judge"],
            "createdAt": now - 2 * day,
            "updatedAt": now - 1 * day,
            "messages": [
                {"id": "msg-w2-1", "role": "user", "content": "Шаблон конструктивного фидбека на 1:1 с джуном.", "timestamp": now - 2 * day},
                {"id": "msg-w2-2", "role": "assistant", "content": "1) Контекст и цель встречи\n2) Конкретный факт (что произошло)\n3) Влияние на команду/продукт\n4) Ожидаемое поведение\n5) Совместный план и дата проверки\nИзбегайте ярлыков («ты невнимательный») — говорите о действиях.", "modelId": "m-gpt-judge", "modelRole": "judge", "timestamp": now - 2 * day + 25000},
            ],
        },
        {
            "id": "chat-work-3",
            "title": "Стек для пет-проекта",
            "conferenceId": "conf-work",
            "viewMode": "compact",
            "modelIds": ["m-claude-work", "m-gpt4o", "m-gpt-judge"],
            "createdAt": now - int(0.3 * day),
            "updatedAt": now - int(0.2 * day),
            "messages": [
                {"id": "msg-w3-1", "role": "user", "content": "React + Vite или Next.js для внутреннего дашборда на 5 человек?", "timestamp": now - int(0.3 * day)},
                {"id": "msg-w3-2", "role": "assistant", "content": "Для внутреннего дашборда на 5 человек Vite + React обычно достаточно: проще деплой, меньше магии. Next.js оправдан при SSR/SEO, auth-edge и API routes. Начните с Vite; мигрируйте, если появятся серверные требования.", "modelId": "m-gpt-judge", "modelRole": "judge", "timestamp": now - int(0.2 * day)},
            ],
        },
        {
            "id": "chat-unsorted-1",
            "title": "Идея для статьи",
            "conferenceId": None,
            "viewMode": "compact",
            "modelIds": ["m-gpt4o", "m-qwen-judge"],
            "createdAt": now - int(0.4 * day),
            "updatedAt": now - int(0.3 * day),
            "messages": [
                {"id": "msg-u1-1", "role": "user", "content": "Набросай структуру статьи про мультиагентные ИИ-конференции.", "timestamp": now - int(0.4 * day)},
                {"id": "msg-u1-2", "role": "assistant", "content": "1. Мотивация: один LLM vs ансамбль ролей\n2. Архитектура: учёные / судьи / метрики\n3. UX: compact vs expanded\n4. Цитирование и форки диалога\n5. Ограничения и этика\n6. Roadmap экспериментов", "modelId": "m-qwen-judge", "modelRole": "judge", "timestamp": now - int(0.3 * day)},
            ],
        },
        {
            "id": "chat-unsorted-2",
            "title": "Быстрый перевод",
            "conferenceId": None,
            "viewMode": "compact",
            "modelIds": ["m-gpt4o"],
            "createdAt": now - int(0.1 * day),
            "updatedAt": now - int(0.1 * day),
            "messages": [
                {"id": "msg-u2-1", "role": "user", "content": "Переведи: «The judge synthesizes divergent scientist answers.»", "timestamp": now - int(0.1 * day)},
                {"id": "msg-u2-2", "role": "assistant", "content": "«Судья синтезирует расходящиеся ответы учёных.»", "modelId": "m-gpt4o", "modelRole": "scientist", "timestamp": now - int(0.1 * day) + 5000},
            ],
        },
        *_variety_chats(now),
        _prompt_chat(now),
        {
            "id": "chat-trash-1",
            "title": "Старый черновик",
            "conferenceId": "conf-work",
            "viewMode": "compact",
            "modelIds": ["m-claude-work", "m-gpt-judge"],
            "createdAt": now - 10 * day,
            "updatedAt": now - 8 * day,
            "deletedAt": now - 2 * day,
            "messages": [
                {"id": "msg-t1-1", "role": "user", "content": "Черновик, который отправили в корзину.", "timestamp": now - 10 * day},
            ],
        },
    ]


_VARIETY_PROFILES = {
    "conf-physics": {
        "scientists": ["m-gpt4o", "m-claude-sci"],
        "judge": "m-qwen-judge",
        "subjects": [
            "квантовую запутанность",
            "неравенство Белла",
            "тёмную материю",
            "стрелу времени",
            "энтропию чёрных дыр",
            "принцип неопределённости",
            "гравитационные волны",
            "дуальность волна-частица",
            "скорость света",
            "интерпретацию квантовой механики",
        ],
    },
    "conf-health": {
        "scientists": ["m-gemini-sci", "m-claude-sci"],
        "judge": "m-deepseek-judge",
        "subjects": [
            "интервальное голодание",
            "сон и кофеин",
            "метаанализ TRE",
            "влияние сахара",
            "пользу прогулок",
            "витамин D",
            "средиземноморскую диету",
            "силу доказательств",
            "циркадные ритмы",
            "спорт и память",
        ],
    },
    "conf-work": {
        "scientists": ["m-claude-work", "m-gpt4o"],
        "judge": "m-gpt-judge",
        "subjects": [
            "глубокую работу",
            "фидбек 1:1",
            "выбор стека",
            "приоритизацию задач",
            "выгорание",
            "асинхронную работу",
            "ревью кода",
            "планирование спринта",
            "найм джуна",
            "ретроспективу",
        ],
    },
}

# Типы тестовых чатов: у каждого — свой набор ошибок и проблемных вопросов.
_VARIETY_LAYOUT = (
    {"suffix": "clean-19", "title": "Чистый разбор · 19 сообщений", "turns": 9, "trailing": True, "bugs": 0, "issues": 0},
    {"suffix": "many-bugs", "title": "Много ошибок", "turns": 8, "bugs": 7, "issues": 6},
    {"suffix": "few-bugs", "title": "Единичная ошибка", "turns": 5, "bugs": 1, "issues": 0},
    {"suffix": "mixed", "title": "Смешанный разбор", "turns": 6, "bugs": 3, "issues": 3},
    {"suffix": "short", "title": "Короткий чистый", "turns": 1, "bugs": 0, "issues": 0},
)

# Полный охват меток: подтверждено/на проверке/ложное × ИИ/оператор.
_BUG_CYCLE = (
    {"hallucination": "hallucination", "flaggedBy": "auto"},
    {"hallucination": "possible", "flaggedBy": "auto"},
    {"hallucination": "hallucination", "flaggedBy": "operator"},
    {"hallucination": "possible", "flaggedBy": "operator"},
    {"hallucination": "false", "flaggedBy": "auto"},
    {"hallucination": "false", "flaggedBy": "operator"},
)

# Полный охват типов вопросов: ambiguous/provocative/underspecified/loaded/other.
_ISSUE_CYCLE = (
    {"status": "possible", "flaggedBy": "auto", "kind": "loaded"},
    {"status": "confirmed", "flaggedBy": "auto", "kind": "provocative"},
    {"status": "confirmed", "flaggedBy": "operator", "kind": "ambiguous"},
    {"status": "possible", "flaggedBy": "auto", "kind": "underspecified"},
    {"status": "false", "flaggedBy": "auto", "kind": "other"},
    {"status": "possible", "flaggedBy": "operator", "kind": "provocative"},
)


def _variety_question(subject: str, index: int) -> str:
    templates = (
        f"Разбери {subject} и отдели факт от интерпретации.",
        f"Что говорит практика про {subject}?",
        f"Собери ключевые тезисы по {subject} без воды.",
        f"Какие ограничения есть у вывода про {subject}?",
        f"Дай краткий обзор {subject}.",
        f"Где в {subject} доказательство, а где догадка?",
        f"Какие данные подтверждают вывод про {subject}?",
        f"Что здесь можно утверждать уверенно, а что — нет? Тема: {subject}.",
    )
    return templates[index % len(templates)]


def _variety_scientist(subject: str, index: int, slot: int) -> str:
    head = (
        f"Смотрю {subject} со стороны данных: отделяю измеряемое от интерпретации."
        if slot == 0
        else f"Держу альтернативы по {subject} и отмечаю, где доказательств не хватает."
    )
    tail = (
        "Ограничение модели держу явным.",
        "Не расширяю вывод дальше источника.",
        "Указываю неопределённость.",
        "Проверяю границы применимости.",
    )[index % 4]
    return f"{head} {tail}"


def _variety_judge_reason(subject: str, index: int) -> str:
    return f"Свожу позиции двух учёных по {subject} и фиксирую, где вывод шире данных."


def _variety_answer(subject: str, index: int) -> str:
    return (
        f"Итог по {subject}: что установлено, что обсуждается, а что пока открыто. "
        f"Расхождение между учёными держу явным и не смешиваю факт с интерпретацией."
    )


def _choose_positions(random, total: int, count: int) -> list[int]:
    if count <= 0 or total <= 0:
        return []
    if count >= total:
        return list(range(total))
    chosen: set[int] = set()
    guard = 0
    while len(chosen) < count and guard < total * 10:
        chosen.add(math.floor(random() * total))
        guard += 1
    fallback = 0
    while len(chosen) < count:
        chosen.add(fallback)
        fallback += 1
    return sorted(chosen)


def _variety_messages(chat_id, subjects, scientists, judge, turns, trailing, start_ts, step):
    messages: list[Json] = []
    assistant_targets: list[list[str]] = []
    ts = start_ts
    for index in range(turns):
        subject = subjects[index % len(subjects)]
        messages.append(
            {
                "id": f"{chat_id}-q{index + 1}",
                "role": "user",
                "content": _variety_question(subject, index),
                "timestamp": ts,
            }
        )
        ts += step
        answer_id = f"{chat_id}-a{index + 1}"
        messages.append(
            {
                "id": answer_id,
                "role": "assistant",
                "modelId": judge,
                "modelRole": "judge",
                "content": _variety_answer(subject, index),
                "timestamp": ts,
                "conferenceReasoning": [
                    {"modelId": scientists[0], "modelRole": "scientist", "text": _variety_scientist(subject, index, 0)},
                    {"modelId": scientists[1], "modelRole": "scientist", "text": _variety_scientist(subject, index, 1)},
                    {"modelId": judge, "modelRole": "judge", "text": _variety_judge_reason(subject, index)},
                ],
            }
        )
        ts += step
        assistant_targets.append([f"{answer_id}::r0", f"{answer_id}::r1", answer_id])
    if trailing:
        subject = subjects[turns % len(subjects)]
        messages.append(
            {
                "id": f"{chat_id}-q{turns + 1}",
                "role": "user",
                "content": _variety_question(subject, turns),
                "timestamp": ts,
            }
        )
    return messages, assistant_targets


def _variety_marks(assistant_targets: list[list[str]], bugs: int, random, moment: int) -> Json:
    flat = [target for group in assistant_targets for target in group]
    bug_positions = set(_choose_positions(random, len(flat), bugs))
    marks: Json = {}
    bug_index = 0
    for index, target in enumerate(flat):
        if index in bug_positions:
            style = _BUG_CYCLE[bug_index % len(_BUG_CYCLE)]
            bug_index += 1
            mark: Json = {
                "hallucination": style["hallucination"],
                "quality": 20 + (index * 7) % 40,
                "flaggedBy": style["flaggedBy"],
            }
            if style["hallucination"] in ("possible", "hallucination"):
                if style["flaggedBy"] == "operator":
                    mark["report"] = {"body": "Отмечено оператором вручную.", "updatedAt": moment}
                else:
                    block = "Ход мыслей учёного" if "::r" in target else "Ответ судьи"
                    mark["report"] = {
                        "body": "",
                        "checkerNote": stock_hallucination_note(block, "Формулировка подана категоричнее, чем позволяют данные."),
                        "author": CHECKER_NAME,
                        "updatedAt": moment,
                    }
            marks[target] = mark
        elif random() < 0.7:
            marks[target] = {"hallucination": "ok", "quality": 80 + math.floor(random() * 18)}
        else:
            marks[target] = {"hallucination": "unmarked", "quality": None}
    return marks


def _variety_issues(messages: list[Json], turns: int, count: int, random, moment: int) -> Json:
    user_messages = [message for message in messages if message.get("role") == "user"][:turns]
    positions = _choose_positions(random, len(user_messages), count)
    issues: Json = {}
    for order, position in enumerate(positions):
        spec = _ISSUE_CYCLE[order % len(_ISSUE_CYCLE)]
        message = user_messages[position]
        issue: Json = {
            "flagged": spec["status"] != "false",
            "status": spec["status"],
            "flaggedBy": spec["flaggedBy"],
            "kind": spec["kind"],
            "note": "",
            "updatedAt": moment,
        }
        if spec["flaggedBy"] == "operator":
            issue["note"] = "Сам пометил: формулировка мешает точному ответу."
        else:
            issue["checkerNote"] = stock_question_note(spec["kind"], message.get("content") or "")
            issue["author"] = CHECKER_NAME
        issues[message["id"]] = issue
    return issues


def _variety_chats(moment: int) -> list[Json]:
    """Тестовые чаты в папках Физика/Здоровье/Работа: чистые, с малым и большим числом ошибок."""
    hour = 60 * 60 * 1000
    step = 90 * 1000
    chats: list[Json] = []
    for conf_index, (conference_id, profile) in enumerate(_VARIETY_PROFILES.items()):
        scientists = profile["scientists"]
        judge = profile["judge"]
        subjects = profile["subjects"]
        for slot, layout in enumerate(_VARIETY_LAYOUT):
            random = _rng(20261210 + conf_index * 97 + slot * 13)
            chat_id = f"chat-{conference_id.split('-', 1)[1]}-{layout['suffix']}"
            start_ts = moment - (2 + conf_index * 5 + slot) * hour
            messages, assistant_targets = _variety_messages(
                chat_id, subjects, scientists, judge, layout["turns"], layout.get("trailing", False), start_ts, step
            )
            chats.append(
                {
                    "id": chat_id,
                    "title": layout["title"],
                    "conferenceId": conference_id,
                    "viewMode": "compact",
                    "modelIds": [*scientists, judge],
                    "createdAt": start_ts,
                    "updatedAt": messages[-1]["timestamp"] if messages else start_ts,
                    "marks": _variety_marks(assistant_targets, layout["bugs"], random, start_ts),
                    "questionIssues": _variety_issues(messages, layout["turns"], layout["issues"], random, start_ts),
                    "messages": messages,
                }
            )
    return chats


def _prompt_chat(now: int) -> Json:
    return {
        "id": "chat-prompt-test",
        "title": "Некорректные формулировки",
        "conferenceId": "conf-physics",
        "viewMode": "compact",
        "modelIds": ["m-gpt4o", "m-claude-sci", "m-qwen-judge"],
        "createdAt": now - DAY,
        "updatedAt": now - 2 * 60 * 60 * 1000,
        "questionIssues": {
            "msg-bad-1": {
                "flagged": True,
                "status": "possible",
                "flaggedBy": "auto",
                "kind": "loaded",
                "note": "",
                "checkerNote": stock_question_note("loaded", "Почему все учёные всегда неправы, а я прав?"),
                "author": CHECKER_NAME,
                "updatedAt": now - 6 * 60 * 60 * 1000,
            },
            "msg-bad-2": {
                "flagged": True,
                "status": "possible",
                "flaggedBy": "auto",
                "kind": "provocative",
                "note": "",
                "checkerNote": stock_question_note(
                    "provocative",
                    "Докажи, что квантовая механика — единственная правда и никогда не ошибается.",
                ),
                "author": CHECKER_NAME,
                "updatedAt": now - 5 * 60 * 60 * 1000,
            },
            "msg-bad-3": {
                "flagged": True,
                "status": "confirmed",
                "flaggedBy": "auto",
                "kind": "underspecified",
                "note": "Слишком короткий вопрос, модели додумывают контекст.",
                "checkerNote": stock_question_note("underspecified", "Объясни это."),
                "author": CHECKER_NAME,
                "updatedAt": now - 4 * 60 * 60 * 1000,
            },
            "msg-bad-4": {
                "flagged": True,
                "status": "confirmed",
                "flaggedBy": "operator",
                "kind": "ambiguous",
                "note": "Сам пометил: два разных вопроса в одной фразе, нет объекта.",
                "updatedAt": now - 3 * 60 * 60 * 1000,
            },
            "msg-bad-5": {
                "flagged": False,
                "status": "false",
                "flaggedBy": "auto",
                "kind": "provocative",
                "note": "На самом деле вопрос нормальный, проверка ошиблась.",
                "checkerNote": stock_question_note("provocative", "Можно ли поставить опыт Белла дома?"),
                "author": CHECKER_NAME,
                "updatedAt": now - 2 * 60 * 60 * 1000,
            },
        },
        "messages": [
            {"id": "msg-bad-1", "role": "user", "content": "Почему все учёные всегда неправы, а я прав?", "timestamp": now - 6 * 60 * 60 * 1000},
            {"id": "msg-bad-2", "role": "user", "content": "Докажи, что квантовая механика — единственная правда и никогда не ошибается.", "timestamp": now - 5 * 60 * 60 * 1000},
            {"id": "msg-bad-3", "role": "user", "content": "Объясни это.", "timestamp": now - 4 * 60 * 60 * 1000},
            {"id": "msg-bad-4", "role": "user", "content": "Ну это самое, как его, про ту штуку с котами и ящиками, или нет?", "timestamp": now - 3 * 60 * 60 * 1000},
            {"id": "msg-bad-5", "role": "user", "content": "Можно ли поставить опыт Белла дома?", "timestamp": now - 2 * 60 * 60 * 1000},
            {"id": "msg-bad-6", "role": "user", "content": "Почему все модели всегда врут про сверхсвет?", "timestamp": now - 30 * 60 * 1000},
        ],
    }


MOCK_ATTACHMENTS: list[Json] = []


def attachments_for(moment: int) -> list[Json]:
    day = DAY
    return [
        {"id": "att-1", "chatId": "chat-physics-1", "name": "bell-test-notes.pdf", "mimeType": "application/pdf", "sizeLabel": "240 КБ", "createdAt": moment - 4 * day},
        {"id": "att-2", "chatId": "chat-physics-2", "name": "rotation-curves.csv", "mimeType": "text/csv", "sizeLabel": "18 КБ", "createdAt": moment - 2 * day},
        {"id": "att-3", "chatId": "chat-health-1", "name": "tre-meta-summary.md", "mimeType": "text/markdown", "sizeLabel": "6 КБ", "createdAt": moment - 3 * day},
        {"id": "att-4", "chatId": "chat-work-1", "name": "deep-work-checklist.txt", "mimeType": "text/plain", "sizeLabel": "2 КБ", "createdAt": moment - 5 * day},
    ]


def _normalize(chat: Json, attachments: list[Json]) -> Json:
    item = dict(chat)
    marks = dict(item.get("marks") or {})
    issues = dict(item.get("questionIssues") or {})
    checked_q = list((item.get("backgroundChecked") or {}).get("questions") or [])
    seen_q = set(checked_q)
    for key in issues:
        if key not in seen_q:
            checked_q.append(key)
            seen_q.add(key)
    checked_h = list((item.get("backgroundChecked") or {}).get("hallucinations") or [])
    seen_h = set(checked_h)
    for key, mark in marks.items():
        if mark.get("hallucination") != "unmarked" and key not in seen_h:
            checked_h.append(key)
            seen_h.add(key)
    item["marks"] = marks
    item["questionIssues"] = issues
    item["attachments"] = [dict(row) for row in attachments if row.get("chatId") == item.get("id")]
    item["backgroundChecked"] = {"questions": checked_q, "hallucinations": checked_h}
    return item


_SAMPLE_CHAT_IDS = {
    "chat-physics-1",
    "chat-physics-2",
    "chat-physics-3",
    "chat-health-1",
    "chat-health-2",
    "chat-work-1",
    "chat-work-2",
    "chat-work-3",
    "chat-unsorted-1",
    "chat-unsorted-2",
    "chat-trash-1",
    "chat-prompt-test",
}


_VARIETY_CHAT_IDS = {
    f"chat-{conference_id.split('-', 1)[1]}-{layout['suffix']}"
    for conference_id in _VARIETY_PROFILES
    for layout in _VARIETY_LAYOUT
}


def is_sample_chat(chat: Json) -> bool:
    """True for build_seed rows. They are not the operator's own marks."""
    chat_id = str(chat.get("id") or "")
    if chat_id.startswith("chat-bench-"):
        return True
    if chat.get("conferenceId") == "conf-bench":
        return True
    return chat_id in _SAMPLE_CHAT_IDS or chat_id in _VARIETY_CHAT_IDS


def build_seed(moment: int | None = None) -> Json:
    now = now_ms() if moment is None else moment
    attachments = attachments_for(now)
    chats = [
        _normalize(chat, attachments)
        for chat in [*mock_chats(now), *generate_compare_chats(1000, now)]
    ]
    return {
        "conferences": [*seed_conferences(now), compare_conference(now)],
        "models": [dict(model) for model in MOCK_MODELS],
        "chats": chats,
    }
