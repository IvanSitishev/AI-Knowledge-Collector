import os
from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.sessions import StringSession


def main():
    load_dotenv()
    api_id = int(os.environ["TELEGRAM_API_ID"])  # задайте в .env
    api_hash = os.environ["TELEGRAM_API_HASH"]   # задайте в .env

    print("Подготовка строковой сессии. Будет запрос кода из Telegram.")
    with TelegramClient(StringSession(), api_id, api_hash) as client:
        # интерактивная авторизация: ввод номера/кода в консоли
        client.start()
        session_string = client.session.save()
        print("\n=== TELEGRAM_SESSION_STRING ===")
        print(session_string)
        print("===============================\n")
        print("Скопируйте строку в .env: TELEGRAM_SESSION_STRING=<значение>")


if __name__ == "__main__":
    main()