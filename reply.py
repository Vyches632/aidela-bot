import json, os, re, urllib.parse, urllib.request

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
MANAGER_CHAT = os.environ.get("MANAGER_CHAT", "")
STATE = "bot_state.json"
PENDING = "pending_leads.json"

TAGS = [("\U0001F464", "fio"), ("\U0001F4DE", "phone"), ("\U0001F4CD", "region"),
        ("\U0001F3E2", "biz"), ("\U0001F6E0", "service"), ("\U0001F3AF", "task"),
        ("\U0001F4B0", "budget"), ("\U0001F4DD", "about"), ("\U0001F550", "date")]
FIELDS = ["id", "fio", "phone", "region", "biz", "service", "task", "budget", "about", "stamp"]


def api(method, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request("https://api.telegram.org/bot%s/%s" % (BOT_TOKEN, method),
                                 data=data, headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())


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


def parse_start(text):
    """LEAD|id|fio|phone|region|biz|service|task|budget|about|stamp"""
    if not text.startswith("LEAD|"):
        return None
    parts = text.split("|")
    lead = {}
    for i, key in enumerate(FIELDS):
        if i < len(parts) and parts[i]:
            lead[key] = urllib.parse.unquote(parts[i])
    lead["phone"] = re.sub(r"\D", "", lead.get("phone", ""))
    if not lead.get("id"):
        lead["id"] = "L" + str(int(lead.get("stamp_ms") or 0)).upper()
    return lead


def lead_text(lead):
    return ("\U0001F514 Новая заявка с сайта\n\n"
            "\U0001F464 " + lead.get("fio", "") + "\n"
            "\U0001F4DE " + lead.get("phone", "") + "\n"
            + ("\U0001F4CD " + lead["region"] + "\n" if lead.get("region") else "")
            + ("\U0001F3E2 " + lead["biz"] + "\n" if lead.get("biz") else "")
            + "\U0001F6E0 " + lead.get("service", "Telegram-бот и автоответчик") + "\n"
            + "\U0001F3AF " + lead.get("task", "") + "\n"
            + "\U0001F4B0 " + lead.get("budget", "") + "\n"
            + ("\n\U0001F4DD " + lead["about"] + "\n" if lead.get("about") else "")
            + "\n\U0001F550 " + lead.get("stamp", "") + "\n"
            + "\nID заявки: " + lead.get("id", ""))


def reply_text(lead, name):
    task = lead.get("task") or "задача не указана"
    service = lead.get("service") or "Telegram-бот и автоответчик"
    budget = lead.get("budget") or "не указан"
    return ("\U0001F44B " + (name or "Клиент") + ", заявка принята — уже в работе.\n"
            "Что вы указали: " + task + ", " + service + ", бюджет " + budget + ".\n"
            "Что получите: бот отвечает клиенту сразу и круглосуточно; квалифицирует по объёму, бюджету и срокам; "
            "передаёт вам готовую карточку с контактами; ведёт счёт заявок.\n"
            "Обычно 3–5 дней: сценарий, подключение к каналам, тест на реальных заявках.\n"
            "Напишите, что для вас важнее: скорость ответа или чтобы бот сам отбирал лиды — подстрою.")


def load_pending():
    try:
        return json.load(open(PENDING))
    except Exception:
        return []


def find_lead(lead_id):
    for x in load_pending():
        if x.get("id") == lead_id:
            return x
    return None


def main():
    state = {"offset": -30, "leads": {}}
    try:
        state = json.load(open(STATE))
    except Exception:
        pass
    state.setdefault("offset", -30)
    state.setdefault("leads", {})

    pending = load_pending()
    have = {x.get("id") for x in pending}

    upd = api("getUpdates", {"offset": state["offset"], "limit": 100, "timeout": 0,
                              "allowed_updates": ["message", "channel_post"]})
    updates = upd.get("result", [])
    print("updates:", len(updates))

    for u in updates:
        uid = u.get("update_id")
        state["offset"] = max(state.get("offset", -30), uid + 1)

        msg = u.get("message") or u.get("channel_post") or {}
        chat = msg.get("chat") or {}
        text = msg.get("text") or ""
        name = chat.get("first_name") or "Клиент"

        if chat.get("type") == "channel":
            lead = parse_lead(text)
            if lead.get("id") and lead["id"] not in have:
                pending.append(lead)
                have.add(lead["id"])
                state["leads"][lead["id"]] = lead
                print("channel lead accepted:", lead["id"])
            continue

        if chat.get("type") != "private":
            continue

        lead = parse_start(text)
        if lead:
            lead["chat_id"] = str(chat.get("id"))
            state["leads"][lead["id"]] = lead
            if lead["id"] not in have:
                pending.append(lead)
                have.add(lead["id"])
                print("lead accepted:", lead["id"])
            if MANAGER_CHAT:
                try:
                    api("sendMessage", {"chat_id": MANAGER_CHAT, "text": lead_text(lead),
                                        "disable_web_page_preview": True})
                except Exception as e:
                    print("manager notify failed:", e)
        else:
            m = re.match(r"^/start\s+lead_(\S+)", text)
            lead = state["leads"].get(m.group(1)) if m else None
            if not lead and m:
                lead = find_lead(m.group(1))
            if lead:
                state["leads"][lead["id"]] = lead
                lead = dict(lead)
                lead["chat_id"] = str(chat.get("id"))
            else:
                lead = {"task": "", "service": "", "budget": ""}

        try:
            api("sendMessage", {"chat_id": chat.get("id"), "text": reply_text(lead, name),
                                 "disable_web_page_preview": True})
            print("replied to", chat.get("id"))
        except Exception as e:
            print("reply failed:", e)

    json.dump(state, open(STATE, "w"), ensure_ascii=False, indent=1)
    json.dump(pending, open(PENDING, "w"), ensure_ascii=False, indent=1)
    print("offset now:", state["offset"], "pending:", len(pending))


if __name__ == "__main__":
    main()