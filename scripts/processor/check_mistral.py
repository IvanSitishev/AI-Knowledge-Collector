import os
import time

from dotenv import load_dotenv


def main():
    load_dotenv()

    try:
        from mistralai import Mistral
    except Exception as e:
        print(f"status=import_error; error={e}")
        return

    api_key = os.environ.get("MISTRAL_API_KEY", "").strip()
    model = os.environ.get("LLM_MODEL", "mistral-small-latest")
    temperature = float(os.environ.get("LLM_TEMPERATURE", "0.2"))

    if not api_key:
        print("status=missing_api_key; hint=Set MISTRAL_API_KEY in .env or environment")
        return

    try:
        client = Mistral(api_key=api_key)
    except Exception as e:
        print(f"status=client_init_error; error={e}")
        return

    try:
        t0 = time.time()
        resp = client.chat.complete(
            model=model,
            temperature=temperature,
            messages=[
                {"role": "system", "content": "Ты ассистент."},
                {"role": "user", "content": "Ответь ровно словом: ok"},
            ],
            stream=False,
        )
        dt = int((time.time() - t0) * 1000)
        text = (resp.choices[0].message.content if resp and getattr(resp, "choices", None) else "")
        matched = "ok" in (text or "").strip().lower()
        print(f"status=ok; model={model}; latency_ms={dt}; reply={text!r}; matched_ok={matched}")
    except Exception as e:
        print(f"status=chat_error; error={e}")


if __name__ == "__main__":
    main()