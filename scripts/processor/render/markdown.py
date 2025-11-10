from datetime import datetime
from typing import List, Dict, Any
import os
import re


def _safe_text(s: Any) -> str:
    if s is None:
        return ""
    return str(s)


def render_markdown(topic_id: str, date_str: str, project: str, chat_label: str,
                    title: str, summary: str, messages: List[Dict[str, Any]],
                    tasks: List[Dict[str, Any]], related_links: List[str], entities: List[str],
                    summary_llm: str = "", use_llm_agent: bool = True) -> str:
    lines = []
    lines.append("---")
    lines.append(f"topic_id: {topic_id}")
    lines.append(f"date: {date_str}")
    lines.append(f"project: {project}")
    if related_links:
        raw_ids = _extract_related_ids(related_links)
        lines.append(f"related_topics: [{', '.join(raw_ids)}]")
    else:
        lines.append("related_topics: []")
    lines.append(f"source_chats: [{chat_label}]")
    if entities:
        lines.append(f"entities: [{', '.join(entities)}]")
    else:
        lines.append("entities: []")
    lines.append("---\n")

    lines.append(f"# {title}")
    # Только итоговое саммари от LLM
    lines.append("## Итоговое саммари")
    if summary_llm and summary_llm.strip():
        lines.append(summary_llm.strip() + "\n")
    else:
        lines.append("Нет данных от LLM\n")

    return "\n".join(lines)
def _extract_related_ids(related_links: List[str]) -> List[str]:
    ids: List[str] = []
    for l in related_links:
        m = re.match(r"\[\[([^\]]+)\]\]", l)
        if m:
            ids.append(m.group(1))
            continue
        try:
            ids.append(l.split('](')[0].strip('['))
        except Exception:
            pass
    return ids