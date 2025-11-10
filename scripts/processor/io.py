import json
from pathlib import Path
from typing import Dict, List, Any
from loguru import logger


def load_messages_for_date(date_prefix: str) -> Dict[str, List[Dict[str, Any]]]:
    base = Path("data/raw_messages")
    files = sorted(base.glob(f"{date_prefix}_*.json"))
    result: Dict[str, List[Dict[str, Any]]] = {}
    for fp in files:
        try:
            with fp.open("r", encoding="utf-8") as f:
                messages = json.load(f)
            chat_id = fp.stem.split("_")[1]
            result[chat_id] = messages
        except Exception as e:
            logger.error(f"Failed to load {fp}: {e}")
    return result


def write_markdown_file(out_path: Path, content: str) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        f.write(content)
    logger.info(f"Wrote topic: {out_path}")


def write_chat_index(chat_dir: Path, project: str, date_str: str, items: List[Dict[str, Any]]):
    lines: List[str] = []
    lines.append(f"# Темы за {date_str}")
    lines.append("")
    for it in items:
        title = it["title"]
        topic_id = it["topic_id"]
        summary_llm = it.get("summary_llm", "")
        summary = summary_llm if summary_llm else it.get("summary", "")
        lines.append(f"- [{title}](/topics/{project}/{topic_id}.md) — {summary}")
    content = "\n".join(lines)
    out_path = chat_dir / "README.md"
    with out_path.open("w", encoding="utf-8") as f:
        f.write(content)
    logger.info(f"Wrote project index: {out_path}")