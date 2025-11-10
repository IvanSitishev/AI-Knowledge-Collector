import re
from datetime import datetime
from typing import Any, Dict, List, Set


STOP_WORDS: Set[str] = {
    "и","в","на","с","по","из","за","для","это","как","что","не","да","нет","мы","вы","он",
    "она","они","бы","к","до","после","при","у","о","без","так","же","еще","ещё","ну","ли",
    "или","там","тут","тот","эта","эти","кто","где","когда","будет","есть","быть","можно",
    "нужно","надо",
    "the","and","or","for","to","in","of","on","at","is","are","was","were","be","been",
    "will","with","a","an","it","this","that","these","those","as","by","from","not","do",
    "does","did","done","can","could","should","would","may","might","must","we","you","he",
    "she","they","i","me","my","your"
}


def safe_text(s: Any) -> str:
    if s is None:
        return ""
    return str(s)


def parse_dt(ts: str):
    try:
        return datetime.fromisoformat(ts)
    except Exception:
        return None


def tokenize_words(text: str) -> List[str]:
    text = text.lower()
    toks = re.findall(r"[a-zA-Zа-яА-Я0-9\-]+", text)
    out = []
    for t in toks:
        if t.isdigit():
            continue
        if len(t) < 3:
            continue
        if t in STOP_WORDS:
            continue
        out.append(t)
    return out


def extract_entities(messages: List[Dict[str, Any]]) -> List[str]:
    ents = set()
    for m in messages:
        t = safe_text(m.get("text", ""))
        for token in t.split():
            if token.startswith("#") and len(token) > 1:
                ents.add(token[1:].strip(".,!?:;[]()"))
            if token.startswith("@") and len(token) > 1:
                ents.add(token[1:].strip(".,!?:;[]()"))
    return sorted(list(ents))[:20]