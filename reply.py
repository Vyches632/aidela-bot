import json, os, re, time, urllib.parse, urllib.request

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
MANAGER_CHAT = os.environ.get("MANAGER_CHAT", "")
OWNER_CHATS = {x.strip() for x in os.environ.get("OWNER_CHATS", "318406017").split(",") if x.strip()}
if MANAGER_CHAT:
    OWNER_CHATS.add(str(MANAGER_CHAT))
STATE = "bot_state.json"
PENDING = "pending_leads.json"

TAGS = [("\U0001F464", "fio"), ("\U0001F4DE", "phone"), ("\U0001F4CD", "region"), ("\U0001F3E2", "biz"), ("\U0001F6E0", "service"), ("\U0001F3AF", "task"), ("\U0001F4B0", "budget"), ("\U0001F4DD", "about"), ("\U0001F550", "stamp")]


def api(method, payload=None):
    url = "https://api.telegram.org/bot%s/%s" % (BOT_TOKEN, method)
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET",
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=40).read().decode())


def parse_start(text):
    if not text or not text.startswith("/start"):
        return None
    parts = text.split()
    if len(parts) < 2:
        return None
    lead = {}
    for chunk in parts[1:]:
        if "=" not in chunk:
            continue
        k, v = chunk.split("=", 1)
        lead[k] = v.replace("_", " ").strip()
    if not lead:
        return None
    lead["phone"] = re.sub(r"\D", "", lead.get("phone", ""))
    if not lead.get("id"):
        lead["id"] = "L" + str(int(time.time() * 1000)).upper()
    return lead


def load_pending():
    try:
        return json.load(open(PENDING))
    except Exception:
        return []


def fetch_channel_leads():
    """Собрать заявки прямо из канала (резервный путь, если poll.py ещё не отработал)."""
    import html
    UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
    path = "/s/aidela_ru"
    out = []
    for _ in range(4):
        try:
            req = urllib.request.Request("https://t.me" + path, headers=UA)
            raw = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
        except Exception as e:
            print("channel fetch failed:", e)
            break
        blocks = re.findall(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', raw, re.S)
        for b in blocks:
            text = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", b))).strip()
            if "ID заявки" in text:
                out.append(parse_lead(text))
        nxt = re.findall(r'href="(/s/aidela_ru\?before=\d+)"', raw)
        if not nxt or nxt[0] == path:
            break
        path = nxt[0]
    return out


def wait_for_lead(lead_id, seconds=90):
    """Дождаться, пока заявка появится в очереди (poll.py ходит раз в 5 минут)."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        for x in load_pending():
            if x.get("id") == lead_id:
                return x
        for x in fetch_channel_leads():
            if x.get("id") == lead_id:
                return x
        time.sleep(15)
    return None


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


PRICE_TEXT = ("\U0001F4B0 Стоимость: лицензия бота под ваш канал и сценарий — 1 700–4 500 \u20bd разово. "
              "В эту сумму входит: настройка сценария и подключение к вашим каналам, тест на реальных заявках. "
              "Ежемесячной платы за сам бот нет — платите только за связь и рекламу, если ими пользуетесь. "
              "Позвоните или напишите — посчитаем под ваш объём заявок.")


def price_text(name):
    return ("\U0001F44B " + (name or "Клиент") + ", отвечаю по цене.\n" + PRICE_TEXT +
            "\nУточните, сколько заявок в месяц и из каких каналов идут — прикину точную стоимость.")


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
    known_leads = {}
    for x in pending:
        if x.get("id"):
            known_leads[x["id"]] = x

    upd = api("getUpdates", {"offset": state["offset"], "limit": 100, "timeout": 0,
                              "allowed_updates": ["message", "channel_post"]})
    print("pending loaded:", len(pending))
    updates = upd.get("result", [])
    print("updates:", len(updates))

    for u in updates:
        uid = u.get("update_id")
        state["offset"] = max(state.get("offset", -30), uid + 1)

        msg = u.get("message") or {}
        chat = msg.get("chat") or {}
        if chat.get("type") != "private":
            continue
        if str(chat.get("id")) in OWNER_CHATS:
            print("owner chat, skipped:", chat.get("id"))
            continue
        text = msg.get("text") or ""
        name = chat.get("first_name") or "Клиент"

        lead = parse_start(text)
        if lead is None:
            m0 = re.match(r"^/start\s+lead_(\S+)", text)
            if m0:
                cand = known_leads.get(m0.group(1))
                if cand:
                    lead = dict(cand)
                    lead["chat_id"] = str(chat.get("id"))
                    state["leads"][lead["id"]] = lead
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
            key = m.group(1) if m else None
            lead = state["leads"].get(key) if key else None
            if not lead and key:
                lead = known_leads.get(key)
            if not lead and key:
                print("waiting for lead in queue:", key)
                lead = wait_for_lead(key)
                if lead:
                    pending.append(lead)
                    have.add(lead["id"])
                    known_leads[lead["id"]] = lead
                    print("lead found in channel:", lead["id"])
            if not lead:
                lead = {"task": "", "service": "", "budget": ""}
            else:
                lead = dict(lead)
                lead["chat_id"] = str(chat.get("id"))
                state["leads"][lead["id"]] = lead

        body = reply_text(lead, name)
        if re.search(r"сколько стоит|стоимость|цена|почём|почем|прайс|сколько будет стоить", text.lower()):
            body = price_text(name)
        try:
            api("sendMessage", {"chat_id": chat.get("id"), "text": body,
                                 "disable_web_page_preview": True})
            print("replied to", chat.get("id"))
        except Exception as e:
            print("reply failed:", e)

    for k, v in known_leads.items():
        state["leads"].setdefault(k, v)
    json.dump(state, open(STATE, "w"), ensure_ascii=False, indent=1)