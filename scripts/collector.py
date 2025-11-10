import os
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv
from loguru import logger
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.tl import functions


def _split_chats(raw: str) -> List[str]:
    if not raw:
        return []
    parts = [p.strip() for p in raw.replace('\n', ',').split(',')]
    return [p for p in parts if p]


async def _ensure_entity_for_url(client: TelegramClient, url: str):
    # Handle join links (t.me/+abc... or t.me/joinchat/abc...)
    if "t.me/+" in url or "t.me/joinchat/" in url:
        invite = url.split('+')[-1] if "t.me/+" in url else url.rstrip('/').split('/')[-1]
        try:
            updates = await client(functions.messages.ImportChatInviteRequest(invite))
            if getattr(updates, "chats", None):
                return updates.chats[0]
        except Exception as e:
            logger.error(f"Failed to join via invite {url}: {e}")
            # try to resolve anyway (if already a member)
            try:
                return await client.get_entity(url)
            except Exception as e2:
                logger.error(f"Failed to resolve entity {url}: {e2}")
                return None
    # Public channels or usernames (e.g., https://t.me/Nyachang_Vietnam)
    try:
        return await client.get_entity(url)
    except Exception as e:
        logger.error(f"Failed to resolve entity {url}: {e}")
        return None


def _serialize_message(msg, chat_id: int):
    sender = getattr(msg, "sender", None)
    author = None
    if sender:
        author = getattr(sender, "username", None)
        if not author:
            first = getattr(sender, "first_name", "") or ""
            last = getattr(sender, "last_name", "") or ""
            full = (first + " " + last).strip()
            author = full or str(getattr(sender, "id", "unknown"))
    text = getattr(msg, "message", None)
    reply_to = getattr(msg, "reply_to_msg_id", None)
    ts = getattr(msg, "date", None)
    if ts and ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return {
        "chat_id": str(chat_id),
        "message_id": str(getattr(msg, "id", "")),
        "author": author or "unknown",
        "text": text or "",
        "timestamp": ts.isoformat() if ts else "",
        "reply_to": str(reply_to) if reply_to is not None else ""
    }


async def main():
    load_dotenv()

    api_id = int(os.environ["TELEGRAM_API_ID"])
    api_hash = os.environ["TELEGRAM_API_HASH"]
    session_name = os.environ.get("TELEGRAM_SESSION", "session")
    session_string = os.environ.get("TELEGRAM_SESSION_STRING")
    period_hours = int(os.environ.get("COLLECT_PERIOD_HOURS", "24"))
    chat_urls = _split_chats(os.environ.get("TELEGRAM_CHATS", ""))

    if not chat_urls:
        logger.error("TELEGRAM_CHATS is empty. Provide comma-separated chat links in .env.")
        return

    if session_string:
        client = TelegramClient(StringSession(session_string), api_id, api_hash)
    else:
        client = TelegramClient(session_name, api_id, api_hash)

    await client.connect()
    if not await client.is_user_authorized():
        phone = os.environ.get("TELEGRAM_PHONE")
        if phone:
            logger.info("Starting authorization with provided phone number...")
            await client.start(phone=phone)
        else:
            # Will prompt for interactive login (requires interactive run)
            logger.info("Starting interactive authorization...")
            await client.start()

    since = datetime.now(timezone.utc) - timedelta(hours=period_hours)
    out_dir = Path("data/raw_messages")
    out_dir.mkdir(parents=True, exist_ok=True)
    date_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    for url in chat_urls:
        logger.info(f"Processing chat: {url}")
        entity = await _ensure_entity_for_url(client, url)
        if not entity:
            logger.error(f"Skip: cannot resolve entity for {url}")
            continue

        chat_id = getattr(entity, "id", None)
        if chat_id is None:
            logger.error(f"Skip: entity has no id for {url}")
            continue

        collected = []
        async for msg in client.iter_messages(entity, limit=None):  # newest first
            msg_dt = getattr(msg, "date", None)
            if msg_dt is None:
                continue
            if msg_dt.tzinfo is None:
                msg_dt = msg_dt.replace(tzinfo=timezone.utc)
            if msg_dt < since:
                # reached older than the period → stop
                break
            # include only textual messages
            if not getattr(msg, "message", None):
                continue
            collected.append(_serialize_message(msg, chat_id))

        out_file = out_dir / f"{date_prefix}_{chat_id}.json"
        with out_file.open("w", encoding="utf-8") as f:
            json.dump(collected, f, ensure_ascii=False, indent=2)
        logger.info(f"Saved {len(collected)} messages -> {out_file}")

    await client.disconnect()


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())