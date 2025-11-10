import json
import sys
from pathlib import Path
from dotenv import load_dotenv

# Ensure project root is on sys.path
ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT))
from scripts.processor.llm.mistral import get_llm_client, llm_label_messages_freeform, llm_classify_messages


def main():
    load_dotenv()
    with open('data/raw_messages/2025-11-08_1911356861.json', 'r', encoding='utf-8') as f:
        msgs = json.load(f)
    subset = msgs[:40]
    client = get_llm_client()
    print('client_ready=', bool(client))
    if not client:
        return
    mapping = llm_label_messages_freeform(client, subset)
    print('freeform_size=', len(mapping))
    if not mapping:
        mapping2 = llm_classify_messages(client, subset)
        print('classify_size=', len(mapping2))


if __name__ == '__main__':
    main()