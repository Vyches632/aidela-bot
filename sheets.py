import json, os, re, urllib.parse, urllib.request

SHEET_ID = os.environ.get("SHEET_ID", "1F6zv02AAfpUQBF5FSeloY1iGRfGmDil54XuObbR0CVE")
SHEET_NAME = os.environ.get("SHEET_NAME", "Лист1")
SERVICE_ACCOUNT_JSON = os.environ.get("SERVICE_ACCOUNT_JSON", "")


def _service_account():
    if SERVICE_ACCOUNT_JSON.strip():
        return json.loads(SERVICE_ACCOUNT_JSON)
    raw = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "")
    if raw and os.path.exists(raw):
        with open(raw) as f:
            return json.load(f)
    return None


def get_access_token():
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account
    info = _service_account()
    if not info:
        raise RuntimeError("no service account")
    creds = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/spreadsheets"])
    creds.refresh(Request())
    return creds.token


def sheet_get(a1):
    url = ("https://sheets.googleapis.com/v4/spreadsheets/%s/values/%s"
           % (SHEET_ID, urllib.parse.quote(a1, safe="")))
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + get_access_token()})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode()).get("values", [])


def sheet_update(a1, values):
    url = ("https://sheets.googleapis.com/v4/spreadsheets/%s/values/%s?valueInputOption=USER_ENTERED"
           % (SHEET_ID, urllib.parse.quote(a1, safe="")))
    body = json.dumps({"range": "%s!%s" % (SHEET_NAME, a1), "values": values}).encode()
    req = urllib.request.Request(url, data=body, method="PUT",
                                 headers={"Authorization": "Bearer " + get_access_token(),
                                          "Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())


def append_leads(leads):
    """Дописать новые заявки в воронку. Возвращает список добавленных ID."""
    rows = sheet_get("%s!A2:B400" % SHEET_NAME)
    known = {r[0] for r in rows if r}
    added = []
    for lead in leads:
        lid = lead.get("id")
        if not lid or lid in known:
            continue
        date = lead.get("date") or lead.get("stamp") or ""
        row = [lid, date, lead.get("fio", ""), lead.get("phone", ""),
               lead.get("region", ""), lead.get("biz", ""),
               lead.get("service", ""), lead.get("task", ""),
               lead.get("budget", ""), lead.get("about", ""), "Новая", ""]
        r = len(rows) + 2
        sheet_update("A%d:L%d" % (r, r), [row])
        rows.append(row)
        known.add(lid)
        added.append(lid)
    return added


if __name__ == "__main__":
    pend = json.load(open("pending_leads.json"))
    print("appended:", append_leads(pend))