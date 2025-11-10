import os
import re
import json
from typing import Any, Dict, List
from loguru import logger
from ..clustering.coarse import CATEGORY_TITLES


def get_llm_client() -> Any:
    """Инициализирует клиента Mistral SDK v1, если есть ключ. Возвращает None при ошибке/отсутствии ключа."""
    api_key = os.environ.get("MISTRAL_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        # Ленивый импорт нового клиента SDK v1
        from mistralai import Mistral
        client = Mistral(api_key=api_key)
        return client
    except Exception:
        return None


def _system_prompt_for_categories(categories: Dict[str, str]) -> str:
    desc = "\n".join([f"- {k}: {v}" for k, v in categories.items()])
    return (
        "Ты помощник по анализу чатов. \n"
        "Твоя задача: \n"
        "1) Классифицировать сообщения по одной из категорий. \n"
        "2) Суммировать тему коротко и по делу. \n"
        "Категории (ключ: название):\n" + desc + "\n"
        "Если не подходит ни одна — используй 'noise'. Отвечай на русском."
    )


def llm_classify_messages(client: Any, messages: List[Dict[str, Any]]) -> Dict[str, str]:
    if not client or not messages:
        return {}
    cats = CATEGORY_TITLES
    sys_prompt = _system_prompt_for_categories(cats)

    items = []
    for m in messages[:200]:
        mid = str(m.get("message_id", ""))
        ts = str(m.get("timestamp", ""))
        author = str(m.get("author", "unknown"))
        text = str(m.get("text", "")).replace("\n", " ")
        items.append({"id": mid, "t": ts, "a": author, "x": text[:800]})

    user_prompt = (
        "Определи категорию для каждого сообщения. Верни JSON с полем 'items', \n"
        "где каждый элемент имеет поля 'id' и 'category' (ключ категории из списка). \n"
        f"Примеры допустимых категорий: {', '.join(cats.keys())}. \n"
        "Сообщения:\n" + __import__('json').dumps(items, ensure_ascii=False)
    )

    try:
        # В SDK v1 используется интерфейс chat.complete и словари сообщений
        resp = client.chat.complete(
            model=os.environ.get("LLM_MODEL", "mistral-small-latest"),
            temperature=float(os.environ.get("LLM_TEMPERATURE", "0.2")),
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            stream=False,
        )
        text = (resp.choices[0].message.content if resp and getattr(resp, "choices", None) else "{}")
        parsed = _parse_json_safely(text)
        data: Dict[str, str] = {}
        if isinstance(parsed, dict):
            for it in parsed.get("items", []):
                mid = str(it.get("id", ""))
                cat = str(it.get("category", "noise")).lower()
                if mid:
                    data[mid] = cat if cat in cats else "noise"
        return data
    except Exception:
        return {}


def llm_summarize_cluster(client: Any, messages: List[Dict[str, Any]]) -> str:
    if not client or not messages:
        return ""
    sys_prompt = (
        "Ты создаёшь короткое итоговое саммари темы чата. \n"
        "Формат: 5–8 пунктов, тезисно, без воды. \n"
        "Укажи ответы на вопросы, советы, упоминания мест/сервисов. \n"
        "Пиши по-русски, без лишних метаданных."
    )
    items = []
    for m in messages[:300]:
        ts = str(m.get("timestamp", ""))
        author = str(m.get("author", "unknown"))
        text = str(m.get("text", "")).replace("\n", " ")
        # Ограничиваем длину текста для устойчивости запросов к LLM
        items.append(f"[{ts}] {author}: {text[:700]}")
    user_prompt = "Суммируй тему по следующим сообщениям:\n" + "\n".join(items)
    try:
        resp = client.chat.complete(
            model=os.environ.get("LLM_MODEL", "mistral-small-latest"),
            temperature=float(os.environ.get("LLM_TEMPERATURE", "0.2")),
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            stream=False,
        )
        text = (resp.choices[0].message.content if resp and getattr(resp, "choices", None) else "")
        if text and not text.strip().startswith("-"):
            lines = [l.strip() for l in text.splitlines() if l.strip()]
            text = "\n".join([("- " + l) for l in lines])
        return text.strip()
    except Exception as e:
        logger.warning(f"LLM summarization failed: {e}")
        return ""


def llm_label_messages_freeform(client: Any, messages: List[Dict[str, Any]]) -> Dict[str, str]:
    """
    Присвоить каждому сообщению свободный краткий лейбл (2–4 слова) без фиксированных категорий.
    Возвращает карту: message_id -> label.
    """
    if not client or not messages:
        return {}

    # Компактное представление для экономии токенов
    items: List[Dict[str, Any]] = []
    for m in messages[:250]:
        mid = str(m.get("message_id") or m.get("id") or "")
        if not mid:
            continue
        text = str(m.get("text") or m.get("content") or "").replace("\n", " ")
        if not text:
            continue
        items.append({"id": mid, "text": text[:700]})

    if not items:
        return {}

    sys_prompt = (
        "Ты аналитик. Определи небольшой набор общих тем по сообщениям. "
        "Затем присвой каждому сообщению один короткий лейбл (2–4 слова) из этого набора. "
        "Лейблы должны быть понятными и обобщёнными. Отвечай строго JSON."
    )

    user_prompt = (
        "Верни JSON вида:\n"
        "{\n  \"labels\": [\"Тема A\", \"Тема B\"],\n  \"items\": [{\"id\": \"...\", \"label\": \"Тема A\"}]\n}\n"
        "Сообщения:\n" + __import__('json').dumps(items, ensure_ascii=False)
    )

    try:
        resp = client.chat.complete(
            model=os.environ.get("LLM_MODEL", "mistral-small-latest"),
            temperature=float(os.environ.get("LLM_TEMPERATURE", "0.2")),
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            stream=False,
        )
        text = (resp.choices[0].message.content if resp and getattr(resp, "choices", None) else "{}")
        parsed = _parse_json_safely(text)
        mapping: Dict[str, str] = {}
        if isinstance(parsed, dict):
            for it in parsed.get("items", []):
                mid = str(it.get("id") or "")
                label = str(it.get("label") or "").strip()
                if not mid:
                    continue
                if not label:
                    label = "Прочее"
                if len(label) > 60:
                    label = label[:60]
                mapping[mid] = label
        return mapping
    except Exception:
        return {}

def _parse_json_safely(text: str):
    """Извлекает JSON-объект из ответа LLM, устойчиво к кодовым блокам и префиксам/суффиксам.
    Возвращает словарь или None."""
    if not text:
        return None
    s = text.strip()
    # 1) Попытка через кодовый блок ```json ... ```
    fence = re.search(r"```json\s*(\{[\s\S]*?\})\s*```", s, re.IGNORECASE)
    if fence:
        try:
            return json.loads(fence.group(1))
        except Exception:
            pass
    # 2) Любой кодовый блок с фигурными скобками
    fence_any = re.search(r"```[\s\S]*?(\{[\s\S]*?\})[\s\S]*?```", s)
    if fence_any:
        try:
            return json.loads(fence_any.group(1))
        except Exception:
            pass
    # 3) Поиск первого JSON-объекта по балансировке скобок
    start = s.find("{")
    if start != -1:
        depth = 0
        for i in range(start, len(s)):
            ch = s[i]
            if ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    candidate = s[start:i+1]
                    try:
                        return json.loads(candidate)
                    except Exception:
                        break
    # 4) Последняя попытка: чистый json.loads
    try:
        return json.loads(s)
    except Exception:
        return None