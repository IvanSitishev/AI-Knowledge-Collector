import json
import re
from pathlib import Path
from typing import Dict, List, Optional


def slugify_note(title: str) -> str:
    t = (title or "").strip()
    # Убираем лишние символы, оставляем буквы, цифры, пробелы и дефисы
    t = re.sub(r"[^a-zA-Zа-яА-Я0-9\-\s]", "", t)
    # Схлопываем пробелы
    t = re.sub(r"\s+", " ", t)
    # Обрезаем длину для имени файла
    t = t[:120].strip()
    return t if t else "note"


def parent_slug_from_title(slug: str) -> Optional[str]:
    # Эвристика: последний токен как родительская категория (например, "Vietnamese food" -> "food")
    parts = slug.split(" ")
    if len(parts) >= 2:
        last = parts[-1].strip()
        if 3 <= len(last) <= 50:
            return last
    return None


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        return ""


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def ensure_note_exists(notes_dir: Path, slug: str, title: str) -> Path:
    note_path = notes_dir / f"{slug}.md"
    if not note_path.exists():
        lines: List[str] = []
        lines.append("---")
        lines.append(f"note_slug: {slug}")
        lines.append("aliases: []")
        lines.append("related_notes: []")
        lines.append("sources: []")
        lines.append("---\n")
        lines.append(f"# {title}\n")
        lines.append("## Обзор\n")
        lines.append("## Дополнения\n")
        lines.append("## Связанные заметки\n")
        _write_text(note_path, "\n".join(lines))
    return note_path


def append_addition(note_path: Path, addition: str) -> None:
    content = _read_text(note_path)
    if "## Дополнения" not in content:
        content = content + "\n\n## Дополнения\n"
    content = content + ("\n" + addition.strip() + "\n")
    _write_text(note_path, content)


def append_update_section(note_path: Path, date_str: str, items: List[Dict[str, str]]) -> None:
    """
    Дописывает структурированный блок обновлений за дату.
    - Гарантирует наличие разделов "Обзор" и "Дополнения".
    - Создает подзаголовок уровня ### с датой, если его нет.
    - Добавляет пункты вида: "- [project] [[topic_id]] — summary" и, при наличии, "- LLM: ...".
    - Идempotентно: не дублирует уже существующие строки.
    """
    content = _read_text(note_path)
    # Разделы: добавляем только "Дополнения" ("Обзор" создается при инициализации новой заметки)
    if "## Дополнения" not in content:
        content = content + "\n\n## Дополнения\n"

    # Найдем позицию раздела "Дополнения" и убедимся, что существует заголовок даты
    date_header = f"### {date_str}"
    if date_header not in content:
        content = content + ("\n" + date_header + "\n")

    # Добавим пункты, избегая дублей
    for it in items:
        project = (it.get("project") or "").strip()
        topic_id = (it.get("topic_id") or "").strip()
        # Сводим summary к одной строке
        summary = (it.get("summary") or "").replace("\n", " ").strip()
        try:
            import re as _re
            summary = _re.sub(r"\s+", " ", summary)
        except Exception:
            pass
        llm = (it.get("summary_llm") or "").strip()
        base_line = f"- [{project}] [[{topic_id}]]" + (f" — {summary}" if summary else "")
        if base_line and base_line not in content:
            content = content + ("\n" + base_line)
        if llm:
            llm_line = f"- LLM: {llm[:500]}"
            if llm_line not in content:
                content = content + ("\n" + llm_line)
    content = content + "\n"
    _write_text(note_path, content)


def ensure_parent_reference(child_path: Path, parent_slug: str) -> None:
    content = _read_text(child_path)
    parent_section = "## Родитель"
    link_line = f"- [[{parent_slug}]]\n"
    if parent_section not in content:
        content = content + ("\n\n" + parent_section + "\n")
    if link_line not in content:
        content = content + link_line
    _write_text(child_path, content)


def ensure_child_link(parent_path: Path, child_slug: str) -> None:
    content = _read_text(parent_path)
    section = "## Связанные заметки"
    link_line = f"- [[{child_slug}]]\n"
    if section not in content:
        content = content + ("\n\n" + section + "\n")
    if link_line not in content:
        content = content + link_line
    _write_text(parent_path, content)


def write_note_index(notes_dir: Path, index_path: Path) -> None:
    notes = {}
    for p in notes_dir.glob("*.md"):
        slug = p.stem
        notes[slug] = f"notes/{p.name}"
    index_path.parent.mkdir(parents=True, exist_ok=True)
    with index_path.open("w", encoding="utf-8") as f:
        json.dump(notes, f, ensure_ascii=False, indent=2)