import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

URL = "https://karary.edu.sd/news/"
STATE_FILE = Path("seen_hashes.json")

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

RESULT_TERMS = (
    "نتيجه",
    "نتائج",
    "نتيجه الامتحانات",
    "نتائج الامتحانات",
    "كشوفات",
    "كشف",
    "درجات",
    "تقديرات",
    "ظهور النتيجه",
    "اعلان النتيجه",
    "اعلان النتائج",
)

LEVEL_TERMS = (
    "المستوي الثاني",
    "المستوى الثاني",
    "مستوي ثاني",
    "مستوى ثاني",
    "المستوي 2",
    "المستوى 2",
    "الفرقه الثانيه",
    "الفرقة الثانية",
    "السنه الثانيه",
    "السنة الثانية",
    "الثاني",
)


def normalize_ar(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[ًٌٍَُِّْـ]", "", text)
    text = re.sub(r"[أإآٱ]", "ا", text)
    text = text.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    return re.sub(r"\s+", " ", text).strip()


NORM_RESULT_TERMS = tuple(normalize_ar(t) for t in RESULT_TERMS)
NORM_LEVEL_TERMS = tuple(normalize_ar(t) for t in LEVEL_TERMS)


def load_state() -> tuple[bool, set[str]]:
    if not STATE_FILE.exists():
        return False, set()
    data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return bool(data.get("initialized", False)), set(data.get("hashes", []))


def save_state(initialized: bool, hashes: set[str]) -> None:
    payload = {"initialized": initialized, "hashes": sorted(hashes)}
    STATE_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def send_telegram(message: str) -> None:
    api_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    resp = requests.post(
        api_url,
        json={"chat_id": CHAT_ID, "text": message, "disable_web_page_preview": False},
        timeout=20,
    )
    resp.raise_for_status()


def fetch_matching_items() -> list[tuple[str, str]]:
    headers = {"User-Agent": "Mozilla/5.0"}
    resp = requests.get(URL, headers=headers, timeout=25)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    matches: list[tuple[str, str]] = []
    seen_in_page: set[tuple[str, str]] = set()

    for a in soup.select("a"):
        raw_text = re.sub(r"\s+", " ", a.get_text()).strip()
        href = urljoin(URL, a.get("href", "").strip())
        if not raw_text:
            continue

        norm = normalize_ar(raw_text)
        has_result = any(term in norm for term in NORM_RESULT_TERMS)
        has_level = any(term in norm for term in NORM_LEVEL_TERMS)

        if has_result and has_level:
            pair = (raw_text, href)
            if pair not in seen_in_page:
                seen_in_page.add(pair)
                matches.append(pair)

    return matches


def main() -> None:
    initialized, seen = load_state()
    matches = fetch_matching_items()

    new_count = 0
    for title, link in matches:
        digest = hashlib.sha256(f"{title}|{link}".encode("utf-8")).hexdigest()
        if digest not in seen:
            seen.add(digest)
            if initialized:
                send_telegram(f"إعلان جديد محتمل للنتائج (المستوى الثاني):\n{title}\n{link}")
                new_count += 1

    save_state(True, seen)
    print(f"Matched={len(matches)} | NewSent={new_count} | InitializedBefore={initialized}")


if __name__ == "__main__":
    main()
