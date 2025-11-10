import os
import json
import re
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any, Set
from processor.io import load_messages_for_date, write_markdown_file, write_chat_index
from processor.render.markdown import render_markdown
from processor.graph import compute_edges, build_related_links_map
from processor.notes import (
    slugify_note,
    parent_slug_from_title,
    ensure_note_exists,
    append_update_section,
    ensure_parent_reference,
    ensure_child_link,
    write_note_index,
)

from processor.utils import safe_text, extract_entities
from processor.clustering.coarse import CATEGORY_TITLES, cluster_messages_by_categories, cluster_messages_by_llm_map
from processor.clustering.semantics import cluster_messages_by_semantics
from processor.llm.mistral import (
    get_llm_client,
    llm_classify_messages,
    llm_summarize_cluster,
    llm_label_messages_freeform,
)

from dotenv import load_dotenv
from loguru import logger


# load_messages_for_date вынесен в scripts/processor/io.py


def root_id_for_message(mid_to_reply: Dict[str, str], msg_id: str) -> str:
    seen = set()
    current = msg_id
    while True:
        if current in seen:
            return msg_id
        seen.add(current)
        parent = mid_to_reply.get(current)
        if not parent:
            return current
        current = parent


def build_threads(messages: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    id_to_msg: Dict[str, Dict[str, Any]] = {}
    id_to_reply: Dict[str, str] = {}
    for m in messages:
        mid = str(m.get("message_id", ""))
        id_to_msg[mid] = m
        rt = m.get("reply_to", "")
        id_to_reply[mid] = str(rt) if rt else ""

    threads: Dict[str, List[Dict[str, Any]]] = {}
    for mid, msg in id_to_msg.items():
        rid = root_id_for_message(id_to_reply, mid)
        threads.setdefault(rid, []).append(msg)

    for rid in threads:
        threads[rid].sort(key=lambda x: x.get("timestamp", ""))
    return threads




def extract_tasks(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    tasks = []
    keywords = ("нужно", "сделать", "задача", "todo", "task", "fix")
    for m in messages:
        txt = safe_text(m.get("text", "")).lower()
        if any(k in txt for k in keywords):
            tasks.append({
                "author": safe_text(m.get("author", "unknown")),
                "assignee": "",
                "text": safe_text(m.get("text", "")),
                "deadline": ""
            })
    return tasks[:50]


def make_title_from_first(messages: List[Dict[str, Any]]) -> str:
    for m in messages:
        t = safe_text(m.get("text", "")).strip()
        if t:
            t1 = t.split("\n")[0]
            return (t1[:80] + "…") if len(t1) > 80 else t1
    return "Тема обсуждения"


def make_summary_basic(messages: List[Dict[str, Any]]) -> str:
    authors = {safe_text(m.get("author", "unknown")) for m in messages if m.get("author")}
    return f"Сообщений: {len(messages)}. Участники: {', '.join(sorted(authors))}."


"""
render_markdown вынесен в scripts/processor/render/markdown.py
"""


"""
write_chat_index вынесен в scripts/processor/io.py
"""






def main():
    load_dotenv()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    date_prefix = os.environ.get("PROCESS_DATE", today)

    all_by_chat = load_messages_for_date(date_prefix)
    if not all_by_chat:
        logger.warning("No raw messages found for date: " + date_prefix)
        return

    out_base = Path("docs/topics")
    out_base.mkdir(parents=True, exist_ok=True)

    # Кластеризация сообщений по чатам: только через LLM, плюс LLM саммари
    topics: List[Dict[str, Any]] = []
    use_llm = True
    client = get_llm_client()
    for chat_id, messages in all_by_chat.items():
        project = f"Chat_{chat_id}"
        if not client:
            logger.error("LLM client not available; cannot cluster messages. Set API key and enable LLM.")
            clusters = []
        else:
            # Сначала свободная разметка от LLM, если пусто — LLM-классификация по фикс. категориям
            llm_map = llm_label_messages_freeform(client, messages)
            clusters = cluster_messages_by_llm_map(messages, llm_map)
            if not clusters:
                llm_map2 = llm_classify_messages(client, messages)
                clusters = cluster_messages_by_llm_map(messages, llm_map2)

        for cl in clusters:
            msgs = cl["messages"]
            if not msgs:
                continue
            root_mid = cl["root"]
            topic_id = f"{chat_id}-t{root_mid}"
            if cl.get("cat"):
                title = cl["cat"]
            else:
                title = make_title_from_first(msgs)
            summary = ""  # Не используем базовое краткое
            summary_llm = llm_summarize_cluster(client, msgs) if client else ""
            tasks = extract_tasks(msgs)
            entities = sorted(list(cl["entities"]))
            topics.append({
                "topic_id": topic_id,
                "project": project,
                "chat_id": chat_id,
                "chat_label": chat_id,
                "messages": msgs,
                "title": title,
                "summary": summary,
                "summary_llm": summary_llm,
                "tasks": tasks,
                "entities": entities,
            })

    if not topics:
        logger.warning("No topics computed from raw messages.")

    # Граф связей тем и связанные ссылки
    edges: Dict[str, List[str]] = compute_edges(topics)
    related_links_map: Dict[str, List[str]] = build_related_links_map(topics, edges)

    # Write markdown files and per-project indexes
    by_project: Dict[str, List[Dict[str, Any]]] = {}
    for t in topics:
        project = t["project"]
        chat_dir = out_base / project
        chat_dir.mkdir(parents=True, exist_ok=True)

        tid = t["topic_id"]
        rl = related_links_map.get(tid, [])
        md = render_markdown(
            topic_id=tid,
            date_str=date_prefix,
            project=project,
            chat_label=t["chat_label"],
            title=t["title"],
            summary=t["summary"],
            messages=t["messages"],
            tasks=t["tasks"],
            related_links=rl,
            entities=t["entities"],
            summary_llm=t.get("summary_llm", ""),
            use_llm_agent=use_llm,
        )
        out_path = chat_dir / f"{tid}.md"
        try:
            write_markdown_file(out_path, md)
        except Exception as e:
            logger.error(f"Failed to write topic {out_path}: {e}")

        by_project.setdefault(project, []).append({
            "topic_id": tid,
            "title": t["title"],
            "summary": t["summary"],
            "summary_llm": t.get("summary_llm", ""),
        })

    # Write per-project README indexes
    for project, items in by_project.items():
        chat_dir = out_base / project
        # sort by topic_id numeric tail descending for recency (best-effort)
        try:
            items.sort(key=lambda x: int(x["topic_id"].split("-t")[-1]), reverse=True)
        except Exception:
            pass
        write_chat_index(chat_dir, project, date_prefix, items)

    # Глобальный индекс тем для wiki-ссылок: topic_id -> project
    try:
        topic_index_path = Path("docs/topics/topic_index.json")
        topic_index_path.parent.mkdir(parents=True, exist_ok=True)
        idx = {t["topic_id"]: t["project"] for t in topics}
        with topic_index_path.open("w", encoding="utf-8") as f:
            json.dump(idx, f, ensure_ascii=False, indent=2)
        logger.info(f"Wrote topic index: {topic_index_path}")
    except Exception as e:
        logger.error(f"Failed to write topic index: {e}")

    # Атомарные заметки (Zettelkasten): создаём/обновляем notes по заголовкам
    notes_dir = Path("docs/notes")
    notes_dir.mkdir(parents=True, exist_ok=True)
    parent_to_children: Dict[str, List[str]] = {}

    for t in topics:
        title = t["title"]
        slug = slugify_note(title)
        child_note_path = ensure_note_exists(notes_dir, slug, title)
        parent_slug = parent_slug_from_title(slug)

        # Структурированное дополнение за дату
        append_update_section(
            child_note_path,
            date_prefix,
            [{
                "project": t["project"],
                "topic_id": t["topic_id"],
                "summary": t["summary"],
                "summary_llm": t.get("summary_llm", ""),
            }],
        )

        # Связь с родителем
        if parent_slug and parent_slug != slug:
            parent_path = ensure_note_exists(notes_dir, parent_slug, parent_slug)
            ensure_child_link(parent_path, slug)
            ensure_parent_reference(child_note_path, parent_slug)
            parent_to_children.setdefault(parent_slug, []).append(slug)

    # Индекс заметок для Docsify
    note_index_path = Path("docs/notes/note_index.json")
    try:
        write_note_index(notes_dir, note_index_path)
        logger.info(f"Wrote note index: {note_index_path}")
    except Exception as e:
        logger.error(f"Failed to write note index: {e}")

    # Persist graph
    graph_path = Path("data/topics/graph.json")
    graph_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with graph_path.open("w", encoding="utf-8") as f:
            json.dump(edges, f, ensure_ascii=False, indent=2)
        logger.info(f"Wrote graph: {graph_path}")
    except Exception as e:
        logger.error(f"Failed to write graph: {e}")

    # Persist aggregated tasks
    all_tasks = []
    for t in topics:
        tid = t["topic_id"]
        project = t["project"]
        for tk in t["tasks"]:
            all_tasks.append({
                "topic_id": tid,
                "project": project,
                "author": tk.get("author", ""),
                "assignee": tk.get("assignee", ""),
                "text": tk.get("text", ""),
                "deadline": tk.get("deadline", ""),
            })
    tasks_path = Path("data/tasks") / f"{date_prefix}.json"
    tasks_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tasks_path.open("w", encoding="utf-8") as f:
            json.dump(all_tasks, f, ensure_ascii=False, indent=2)
        logger.info(f"Wrote tasks: {tasks_path}")
    except Exception as e:
        logger.error(f"Failed to write tasks: {e}")

    # Периодическая агрегация заметок и сводка периода
    try:
        agg_notes = os.environ.get("AGGREGATE_NOTES", "0") in ("1", "true", "True")
        period_start = os.environ.get("PERIOD_START", date_prefix)
        period_end = os.environ.get("PERIOD_END", date_prefix)
        if agg_notes:
            def _parse_date(s: str):
                try:
                    return datetime.strptime(s, "%Y-%m-%d").date()
                except Exception:
                    return datetime.strptime(date_prefix, "%Y-%m-%d").date()

            ds = _parse_date(period_start)
            de = _parse_date(period_end)
            if ds > de:
                ds, de = de, ds

            cur = ds
            aggregated_counts: Dict[str, int] = {}
            slug_to_title: Dict[str, str] = {}
            unique_chats: Set[str] = set()

            while cur <= de:
                cur_str = cur.strftime("%Y-%m-%d")
                # Пропустим текущий день, он уже обработан выше (идемпотентность всё равно спасёт)
                # Загружаем сообщения и строим кластера как обычно
                day_by_chat = load_messages_for_date(cur_str)
                if not day_by_chat:
                    cur = cur + timedelta(days=1)
                    continue

                day_topics: List[Dict[str, Any]] = []
                client = get_llm_client()

                for chat_id, messages in day_by_chat.items():
                    project = f"Chat_{chat_id}"
                    unique_chats.add(chat_id)
                    if not client:
                        clusters = []
                    else:
                        llm_map = llm_label_messages_freeform(client, messages)
                        clusters = cluster_messages_by_llm_map(messages, llm_map)
                        if not clusters:
                            llm_map2 = llm_classify_messages(client, messages)
                            clusters = cluster_messages_by_llm_map(messages, llm_map2)

                    for cl in clusters:
                        msgs = cl["messages"]
                        if not msgs:
                            continue
                        root_mid = cl["root"]
                        topic_id = f"{chat_id}-t{root_mid}"
                        title = cl.get("cat") or make_title_from_first(msgs)
                        summary = ""
                        summary_llm = llm_summarize_cluster(client, msgs) if client else ""
                        entities = sorted(list(cl.get("entities", set())))
                        day_topics.append({
                            "topic_id": topic_id,
                            "project": project,
                            "chat_id": chat_id,
                            "title": title,
                            "summary": summary,
                            "summary_llm": summary_llm,
                            "entities": entities,
                        })

                # Обновляем заметки за конкретный день
                for dt in day_topics:
                    slug = slugify_note(dt["title"])
                    slug_to_title[slug] = dt["title"]
                    note_path = ensure_note_exists(Path("docs/notes"), slug, dt["title"])
                    append_update_section(
                        note_path,
                        cur_str,
                        [{
                            "project": dt["project"],
                            "topic_id": dt["topic_id"],
                            "summary": dt["summary"],
                            "summary_llm": dt.get("summary_llm", ""),
                        }],
                    )
                    aggregated_counts[slug] = aggregated_counts.get(slug, 0) + 1

                cur = cur + timedelta(days=1)

            # Пишем сводку периода
            periods_dir = Path("docs/periods")
            periods_dir.mkdir(parents=True, exist_ok=True)
            period_name = f"{ds.strftime('%Y-%m-%d')}_{de.strftime('%Y-%m-%d')}"
            out_path = periods_dir / f"{period_name}.md"
            lines: List[str] = []
            lines.append(f"# Сводка периода {ds.strftime('%Y-%m-%d')} — {de.strftime('%Y-%m-%d')}")
            lines.append("")
            lines.append("## Темы")
            if aggregated_counts:
                for slug, cnt in sorted(aggregated_counts.items(), key=lambda x: x[1], reverse=True):
                    title = slug_to_title.get(slug, slug)
                    lines.append(f"- [{title}](/notes/{slug}.md) — {cnt} обновлений")
            else:
                lines.append("Нет обновлений за период")
            lines.append("")
            lines.append("## Статистика")
            total_days = (de - ds).days + 1
            lines.append(f"- Дней: {total_days}")
            lines.append(f"- Чатов: {len(unique_chats)}")
            lines.append(f"- Тем: {len(aggregated_counts)}")
            lines.append("")

            periods_dir.mkdir(parents=True, exist_ok=True)
            with out_path.open("w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            logger.info(f"Wrote period summary: {out_path}")
    except Exception as e:
        logger.error(f"Failed to aggregate period notes: {e}")



if __name__ == "__main__":
    main()