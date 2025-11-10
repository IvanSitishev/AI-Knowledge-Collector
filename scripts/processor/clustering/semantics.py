from typing import Dict, List, Any, Set
from datetime import timedelta

from ..utils import safe_text, tokenize_words, STOP_WORDS, parse_dt, extract_entities


def jaccard(a: Set[str], b: Set[str]) -> float:
    if not a and not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union > 0 else 0.0


def build_tfidf(messages: List[Dict[str, Any]]) -> Dict[str, Dict[str, float]]:
    """
    Строит TF-IDF вектора для каждого сообщения (dict: token -> weight).
    Включает слова + усиливает вес хештегов/упоминаний.
    """
    docs_tokens: Dict[str, List[str]] = {}
    df: Dict[str, int] = {}
    N = 0

    for m in messages:
        mid = str(m.get("message_id", ""))
        txt = safe_text(m.get("text", ""))
        tokens = tokenize_words(txt)

        for token in txt.split():  # Усиливаем сигналы хештегов/упоминаний
            if token.startswith("#") or token.startswith("@"):
                clean = token.strip("#@").strip(".,!?:;[]()").lower()
                if clean and len(clean) >= 2 and clean not in STOP_WORDS:
                    tokens.append(clean)
                    tokens.append(clean)

        uniq = set(tokens)  # Уникальные токены для DF
        for t in uniq:
            df[t] = df.get(t, 0) + 1

        docs_tokens[mid] = tokens
        N += 1

    vectors: Dict[str, Dict[str, float]] = {}
    import math
    for mid, tokens in docs_tokens.items():
        tf: Dict[str, float] = {}
        for t in tokens:
            tf[t] = tf.get(t, 0.0) + 1.0
        for t in tf:  # log-scaled TF (упрощенно)
            tf[t] = 1.0 + math.log(tf[t]) if tf[t] > 1.0 else 1.0

        vec: Dict[str, float] = {}
        for t, tfv in tf.items():
            idf = 0.0
            if df.get(t, 0) > 0:
                idf = max(0.0, (N / df[t]))
            idf = 0.0 if idf <= 0 else math.log(idf)
            weight = tfv * (idf or 0.0)
            if weight > 0:
                vec[t] = weight
        vectors[mid] = vec

    return vectors


def cosine_sim(a: Dict[str, float], b: Dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    import math
    dot = sum(wa * b.get(t, 0.0) for t, wa in a.items())
    na = math.sqrt(sum(wa * wa for wa in a.values()))
    nb = math.sqrt(sum(wb * wb for wb in b.values()))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def cluster_messages_by_semantics(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Кластеризует сообщения по смыслу и времени.
    Возвращает список кластеров: {root, messages, start, end, entities}
    """
    import os
    sim_thr = float(os.environ.get("SIM_EDGE_THRESHOLD", "0.5"))
    win_min = int(os.environ.get("SIM_TIME_WINDOW_MINUTES", "120"))
    min_entity_j = float(os.environ.get("MIN_ENTITY_JACCARD", "0.3"))
    drop_short_chars = int(os.environ.get("DROP_SHORT_TOPIC_CHARS", "25"))

    items = []  # Подготовим мета-информацию
    for m in messages:
        mid = str(m.get("message_id", ""))
        dt = parse_dt(safe_text(m.get("timestamp", "")))
        txt = safe_text(m.get("text", ""))
        ents = set(extract_entities([m]))
        items.append({"mid": mid, "msg": m, "dt": dt, "text": txt, "ents": ents})

    items = [it for it in items if it["dt"] is not None]  # Отфильтруем без времени
    items.sort(key=lambda it: it["dt"])  # Отсортируем по времени

    msg_list = [it["msg"] for it in items]
    vectors = build_tfidf(msg_list)
    mid_to_vec = {str(m.get("message_id", "")): vectors.get(str(m.get("message_id", "")), {}) for m in msg_list}

    neighbors: Dict[str, Set[str]] = {}
    time_delta = timedelta(minutes=win_min)

    for i in range(len(items)):
        a = items[i]
        a_mid = a["mid"]
        a_dt = a["dt"]
        a_vec = mid_to_vec.get(a_mid, {})
        for j in range(i + 1, len(items)):
            b = items[j]
            b_dt = b["dt"]
            if (b_dt - a_dt) > time_delta:
                break
            b_mid = b["mid"]
            b_vec = mid_to_vec.get(b_mid, {})
            sim = cosine_sim(a_vec, b_vec)
            ent_j = jaccard(a["ents"], b["ents"])
            if sim >= sim_thr or ent_j >= min_entity_j:
                neighbors.setdefault(a_mid, set()).add(b_mid)
                neighbors.setdefault(b_mid, set()).add(a_mid)

    seen: Set[str] = set()
    clusters: List[Dict[str, Any]] = []
    mid_to_msg = {it["mid"]: it["msg"] for it in items}
    mid_to_dt = {it["mid"]: it["dt"] for it in items}

    for it in items:
        start_mid = it["mid"]
        if start_mid in seen:
            continue
        queue = [start_mid]
        comp: List[str] = []
        seen.add(start_mid)
        while queue:
            cur = queue.pop(0)
            comp.append(cur)
            for nb in neighbors.get(cur, set()):
                if nb not in seen:
                    seen.add(nb)
                    queue.append(nb)

        if len(comp) == 1:  # Фильтр одиночек по длине текста
            txt = safe_text(mid_to_msg[comp[0]].get("text", ""))
            if len(txt.strip()) < drop_short_chars:
                continue

        comp_msgs = [mid_to_msg[mid] for mid in comp]
        comp_msgs.sort(key=lambda m: safe_text(m.get("timestamp", "")))
        dts = [mid_to_dt[mid] for mid in comp]
        start = min(dts) if dts else None
        end = max(dts) if dts else None

        root_mid = str(comp_msgs[0].get("message_id", comp[0]))
        clusters.append({
            "root": root_mid,
            "messages": comp_msgs,
            "start": start,
            "end": end,
            "entities": set(extract_entities(comp_msgs)),
        })

    return clusters