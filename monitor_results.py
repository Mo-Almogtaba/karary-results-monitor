import hashlib
import json
import os
import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

URL = "https://karary.edu.sd/news/"
STATE_FILE = "seen_hashes.json"

RESULT_KEYWORDS = [
    "نتيجه",
    "نتائج",
    "النتيجه",
    "النتائج",
    "نتيجتك",
    "نتايج",
    "النتايج",
]


def normalize_ar(text: str) -> str:
    text = re.sub(r"[\u064B-\u065F\u0670]", "", text)
    text = re.sub(r"[إأآا]", "ا", text)
    text = text.replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    text = text.replace("ة", "ه")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def has_result_keyword(text: str) -> bool:
    norm = normalize_ar(text)
    normalized_keywords = [normalize_ar(k) for k in RESULT_KEYWORDS]
    return any(k in norm for k in normalized_keywords)


def load_seen_hashes(path: str) -> set[str]:
    if not os.path.exists(path):
        return set()
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return set(data) if isinstance(data, list) else set()


def save_seen_hashes(path: str, hashes: set[str]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(sorted(hashes), f, ensure_ascii=False, indent=2)


def fetch_items(url: str) -> list[dict]:
    headers = {"User-Agent": "Mozilla/5.0"}
    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    items = []
    seen_links = set()

    for a in soup.find_all("a", href=True):
        title = re.sub(r"\s+", " ", a.get_text(" ", strip=True))
        href = urljoin(url, a["href"].strip())

        if not title or len(title) < 5:
            continue
        if href in seen_links:
            continue

        seen_links.add(href)
        raw_id = f"{title}|{href}"
        item_hash = hashlib.sha256(raw_id.encode("utf-8")).hexdigest()
        items.append({"hash": item_hash, "title": title, "url": href})

    return items


def send_telegram(token: str, chat_id: str, message: str) -> None:
    api_url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "disable_web_page_preview": False,
    }
    resp = requests.post(api_url, json=payload, timeout=20)
    resp.raise_for_status()


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID")

    items = fetch_items(URL)
    seen = load_seen_hashes(STATE_FILE)
    initial_run = len(seen) == 0

    matched = [item for item in items if has_result_keyword(item["title"])]
    new_matches = [item for item in matched if item["hash"] not in seen]

    for item in matched:
        seen.add(item["hash"])

    save_seen_hashes(STATE_FILE, seen)

    sent_count = 0
    if not initial_run:
        for item in new_matches:
            msg = (
                "🚨 إعلان نتائج جديد - جامعة كرري\n\n"
                f"📌 العنوان: {item['title']}\n"
                f"🔗 الرابط: {item['url']}"
            )
            send_telegram(token, chat_id, msg)
            sent_count += 1

    print(
        f"Matched={len(matched)} | NewMatches={len(new_matches)} | "
        f"Sent={sent_count} | InitialRun={initial_run}"
    )


if __name__ == "__main__":
    main()
