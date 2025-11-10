from typing import Dict, List, Any, Set

from ..utils import safe_text, tokenize_words, parse_dt, extract_entities


CATEGORY_TITLES: Dict[str, str] = {
    "food": "Еда и места",
    "visa": "Виза и документы",
    "weather": "Погода",
    "housing": "Жильё и аренда",
    "transport": "Транспорт и маршруты",
    "finance": "Работа и финансы",
    "noise": "Шумы (прочее)"
}


CATEGORY_KEYWORDS: Dict[str, Set[str]] = {
    "food": {
        "еда","ресторан","кафе","меню","завтрак","обед","ужин","вкусно",
        "кухня","кофе","чай","бар","пицца","суши","бургер","суп","фо","бань","ми",
        "food","restaurant","cafe","menu","breakfast","lunch","dinner","coffee","tea","bar"
    },
    "visa": {
        "виза","визу","визе","визы","визовый","иммиграция","миграция","штамп","бордер","ран",
        "border","run","extension","продление","продлить","паспорт","департамент","иммиграционный"
    },
    "weather": {
        "погода","дождь","жара","влажность","температура","шторм","тайфун","ветер","солнечно","облачно",
        "weather","rain","hot","humid","storm","typhoon","wind","sunny","cloudy","forecast","прогноз"
    },
    "housing": {
        "жильё","жилье","аренда","снять","квартира","дом","комната","отель","хостел","риелтор","залог","договор",
        "rent","apartment","hotel","hostel","room","realtor","deposit","lease"
    },
    "transport": {
        "такси","автобус","grab","граб","машина","мото","байк","билет","поезд","самолёт","самолет","аэропорт",
        "маршрут","дорога","трафик","пробка","парковка","парковать",
        "taxi","bus","car","bike","ticket","train","plane","airport","route","traffic","parking"
    },
    "finance": {
        "работа","удалёнка","удаленка","удаленно","зарплата","банк","счёт","счет","карта","перевод","деньги",
        "налог","курс","обмен","компания","контракт","офис",
        "work","salary","bank","account","card","transfer","money","tax","rate","exchange","contract","office"
    }
}


def assign_category(text: str) -> str:
    txt = safe_text(text).lower()
    tokens = set(tokenize_words(txt))
    for token in txt.split():
        if token.startswith("#") or token.startswith("@"):  # захватим простые хештеги/упоминания как слова
            clean = token.strip("#@").strip(".,!?:;[]()").lower()
            if clean:
                tokens.add(clean)
    best_cat = "noise"
    best_score = 0
    for cat, vocab in CATEGORY_KEYWORDS.items():
        score = sum(1 for t in tokens if t in vocab)
        if score > best_score:
            best_score = score
            best_cat = cat
    return best_cat if best_score >= 1 else "noise"


def cluster_messages_by_categories(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for m in messages:
        cat = assign_category(safe_text(m.get("text", "")))
        groups.setdefault(cat, []).append(m)

    clusters: List[Dict[str, Any]] = []
    for cat, msgs in groups.items():
        if not msgs:
            continue
        msgs.sort(key=lambda m: safe_text(m.get("timestamp", "")))
        root_mid = str(msgs[0].get("message_id", "cat"))
        clusters.append({
            "root": root_mid,
            "messages": msgs,
            "start": parse_dt(safe_text(msgs[0].get("timestamp", ""))),
            "end": parse_dt(safe_text(msgs[-1].get("timestamp", ""))),
            "entities": set(extract_entities(msgs)),
            "cat": cat,
        })
    return clusters


def cluster_messages_by_llm_map(messages: List[Dict[str, Any]], llm_map: Dict[str, str]) -> List[Dict[str, Any]]:
    """Кластеризация строго по меткам, возвращённым LLM (без фолбэков)."""
    if not llm_map:
        return []
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for m in messages:
        mid = str(m.get("message_id", ""))
        cat = llm_map.get(mid)
        if not cat:
            # Пропускаем сообщения без метки от LLM
            continue
        groups.setdefault(cat, []).append(m)

    clusters: List[Dict[str, Any]] = []
    for cat, msgs in groups.items():
        if not msgs:
            continue
        msgs.sort(key=lambda m: safe_text(m.get("timestamp", "")))
        root_mid = str(msgs[0].get("message_id", "cat"))
        clusters.append({
            "root": root_mid,
            "messages": msgs,
            "start": parse_dt(safe_text(msgs[0].get("timestamp", ""))),
            "end": parse_dt(safe_text(msgs[-1].get("timestamp", ""))),
            "entities": set(extract_entities(msgs)),
            "cat": cat,
        })
    return clusters