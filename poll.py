import json, os, re, html, urllib.request, datetime

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
CHANNEL = os.environ.get("CHANNEL_URL", "https://t.me/s/aidela_ru")
TOKEN = os.environ.get("BOT_TOKEN", "")
STATE = "leads_seen.json"
PENDING = "pending_leads.json"

TAGS = [("\U0001F464", "fio"), ("\U0001F4DE", "phone"), ("\U0001F4CD", "region"),
        ("\U0001F3E2", "biz"), ("\U0001F6E0", "service"), ("\U0001F3AF", "task"),
        ("\U0001F4B0", "budget"), ("\U0001F4DD", "about"), ("\U0001F550", "date")]


def fetch_channel():
    path = "/s/aidela_ru"
    seen = {}
    for _ in range(15):
        req = urllib.request.Request("https://t.me" + path, headers=UA)
        html_raw = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
        blocks = re.findall(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', html_raw, re.S)
        for b in blocks:
            text = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", b))).strip()
            seen.setdefault(text[:80], text)
        nxt = re.findall(r'href="(/s/aidela_ru\?before=\d+)"', html_raw)
        if not nxt or nxt[0] == path:
            break
        path = nxt[0]
    return list(seen.values())


def parse_lead(text):
    lead = {}
    for line in text.split("\n"):
        line = line.strip()
        for tag, key in TAGS:
            if line.startswith(tag + " "):
                lead[key] = line[len(tag) + 1:].strip()
    m = re.search(r"ID [^:]*:\s*(\S+)", text)
    lead["id"] = m.group(1) if m else ""
    lead["phone"] = re.sub(r"\D", "", lead.get("phone", ""))
    return lead


def main():
    try:
        seen_state = json.load(open(STATE))
    except Exception:
        seen_state = {"ids": []}
    known = set(seen_state.get("ids", []))

    pending = []
    for text in fetch_channel():
        if "ID заявки" not in text:
            continue
        lead = parse_lead(text)
        if not lead.get("id") or lead["id"] in known:
            continue
        known.add(lead["id"])
        pending.append(lead)

    if pending:
        seen_state = {"ids": sorted(known)}
        json.dump(seen_state, open(STATE, "w"), ensure_ascii=False, indent=1)
        existing = []
        try:
            existing = json.load(open(PENDING))
        except Exception:
            existing = []
        have = {x.get("id") for x in existing}
        for lead in pending:
            if lead["id"] not in have:
                existing.append(lead)
        json.dump(existing, open(PENDING, "w"), ensure_ascii=False, indent=1)

    if pending and TOKEN:
        try:
            ids = ", ".join(p["id"] for p in pending)
            body = json.dumps({"chat_id": os.environ.get("MANAGER_CHAT", "-1005676631798"),
                               "text": "🚨 Новые заявки ждут в таблицу: " + ids}).encode()
            req = urllib.request.Request("https://api.telegram.org/bot" + TOKEN + "/sendMessage",
                                         data=body, headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=20).read()
        except Exception as e:
            print("notify failed:", e)

    print("new leads:", len(pending))


if __name__ == "__main__":
    main()