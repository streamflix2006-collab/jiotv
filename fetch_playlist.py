import re
import subprocess
from urllib.parse import urljoin

SOURCE_URL = "https://kliv.in/Jps4"
OUTPUT_FILE = "playlist.m3u"

BLOCKED_KEYWORDS = [
    "telegram", "t.me", "tg:", "join telegram", "join now", "join our",
    "join channel", "subscribe", "follow us", "whatsapp",
    "promo", "promotion", "advert", "advertisement", "sponsored", "sponsor",
    "banner", "playlivtv", "playliv", "playlivtvlinks", "provided by",
    "powered by", "credit", "owner", "contact us", "buy now",
    "maintenance", "maintainance", "under maintenance", "server down",
    "channel down", "expired", "offline", "unavailable", "no signal",
    "notice", "update app", "new link", "renew"
]

BLOCKED_NAME_REGEX = re.compile(
    r"(^|\s|\[|\(|\|)(ad|ads|promo|info|notice|tg)(\s|\]|\)|\||$)|@[a-z0-9_]{3,}",
    re.IGNORECASE
)
BLOCKED_FILE_EXT_REGEX = re.compile(
    r"\.(mp4|mkv|mov|webm|avi|flv|wmv|m4v|gif|jpg|jpeg|png)(\?|$)",
    re.IGNORECASE
)
MAX_DUPLICATE_URL_COUNT = 3


def fetch_raw_playlist(url):
    cmd = [
        "curl", "-s", "-L", "--max-time", "20",
        "-A", "OTT Navigator/1.6.7.4",
        url
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    text = (result.stdout or "").strip()

    if not text or re.match(r"^<!doctype html|^<html", text, re.IGNORECASE):
        print("ERROR: Upstream returned HTML block page or empty body.")
        print("Snippet:", text[:150])
        return None

    if "#EXTINF" not in text and "http" not in text:
        print("ERROR: Response is not a valid M3U playlist.")
        return None

    return text


def get_channel_name(meta_lines):
    for line in meta_lines:
        if line.upper().startswith("#EXTINF"):
            idx = line.rfind(",")
            return line[idx + 1:].strip() if idx != -1 else ""
    return ""


def get_group_title(meta_lines):
    for line in meta_lines:
        if line.upper().startswith("#EXTINF"):
            m = re.search(r'group-title="([^"]*)"', line, re.IGNORECASE)
            return m.group(1).strip() if m else ""
    return ""


def filter_entries(entries, check_url_keywords=True):
    url_counts = {}
    for entry in entries:
        key = entry["url"].lower()
        url_counts[key] = url_counts.get(key, 0) + 1

    cleaned = []
    kept = 0

    for entry in entries:
        name = get_channel_name(entry["meta"])
        name_l = name.lower()
        group_l = get_group_title(entry["meta"]).lower()
        url_l = entry["url"].lower()
        clean_url = url_l.split("|")[0]

        blocked = any(
            kw in name_l or kw in group_l or (check_url_keywords and kw in clean_url)
            for kw in BLOCKED_KEYWORDS
        )
        if blocked:
            continue
        if BLOCKED_NAME_REGEX.search(name):
            continue
        if BLOCKED_FILE_EXT_REGEX.search(clean_url):
            continue
        if url_counts.get(url_l, 0) >= MAX_DUPLICATE_URL_COUNT:
            continue

        cleaned.extend(entry["meta"])
        cleaned.append(entry["url"])
        kept += 1

    return "\n".join(cleaned), kept


def clean_m3u(raw_text, base_url):
    lines = raw_text.lstrip("\ufeff").splitlines()
    entries = []
    current_meta = []

    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.upper().startswith("#EXTM3U"):
            continue
        if line.startswith("#"):
            current_meta.append(line)
        else:
            if not re.match(r"^(https?|rtmp|rtsp|udp|mms)://", line, re.IGNORECASE):
                line = urljoin(base_url, line)
            entries.append({"meta": current_meta, "url": line})
            current_meta = []

    text, kept = filter_entries(entries, check_url_keywords=True)
    if entries and kept == 0:
        text, kept = filter_entries(entries, check_url_keywords=False)

    return "#EXTM3U\n" + text + "\n", len(entries), kept


def main():
    raw = fetch_raw_playlist(SOURCE_URL)
    if not raw:
        raise SystemExit(1)

    cleaned, total, kept = clean_m3u(raw, SOURCE_URL)
    if kept == 0:
        print(f"ERROR: Found {total} entries but 0 kept after filtering.")
        raise SystemExit(1)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(cleaned)

    print(f"SUCCESS: Saved {kept} channels (out of {total}) to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()