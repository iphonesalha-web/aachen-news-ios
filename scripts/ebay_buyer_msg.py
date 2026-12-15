#!/usr/bin/env python3
"""bmw-specialist: nach bezahlter Bestellung automatische eBay-Nachricht an den Käufer (VIN-Anfrage).
Nur Artikel, deren Titel eines der KEYWORDS enthält. Gesendete Bestellungen: Firestore config/ebayMsgSent (privat).
Öffentliches Repo: im Log erscheinen NUR Zähler, niemals Kundendaten. SEND=1 nötig, sonst Trockenlauf."""
import os, sys, re, json, datetime as dt, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
TOK = os.environ.get("TOKEN_BMW", "")
if not TOK: raise SystemExit("ABORT: kein eBay-Token")
APP, CERT = os.environ["EBAY_CLIENT_ID"], os.environ["EBAY_CLIENT_SECRET"]
SEND = os.environ.get("SEND", "") == "1"; DAYS = int(os.environ.get("DAYS", "4"))
KW = [k.strip().lower() for k in os.environ.get("KEYWORDS", "").split(",") if k.strip()]
if not KW: raise SystemExit("ABORT: keine KEYWORDS")
ONLY = os.environ.get("ONLY", "").strip(); MIN_PAID = os.environ.get("MIN_PAID", "2026-12-15T21:30:00Z")
SCHED = os.environ.get("EVENT", "") == "schedule"
NS = {"e": "urn:ebay:apis:eBLBaseComponents"}
SUBJECT = "Ihre Bestellung: Fahrgestellnummer (VIN) benötigt"
BODY = ("Guten Tag und vielen Dank für Ihren Kauf! Damit wir die Kompatibilität des Ersatzteils bestätigen können, "
        "senden Sie uns bitte die Fahrgestellnummer (VIN) Ihres Fahrzeugs per eBay-Nachricht. "
        "Teilen Sie uns bitte außerdem mit, ob Ihr Fahrzeug ein Automatik- oder ein Schaltgetriebe hat. "
        "Vielen Dank für Ihre Mithilfe! SALHA AUTOTEILE")

def call(name, body):
    xml = (f'<?xml version="1.0" encoding="utf-8"?><{name}Request xmlns="urn:ebay:apis:eBLBaseComponents">'
           f'<RequesterCredentials><eBayAuthToken>{TOK}</eBayAuthToken></RequesterCredentials>{body}</{name}Request>')
    h = {"X-EBAY-API-COMPATIBILITY-LEVEL": "1193", "X-EBAY-API-CALL-NAME": name, "X-EBAY-API-SITEID": "77",
         "X-EBAY-API-APP-NAME": APP, "X-EBAY-API-DEV-NAME": "dev", "X-EBAY-API-CERT-NAME": CERT, "Content-Type": "text/xml"}
    return ET.fromstring(urllib.request.urlopen(urllib.request.Request("https://api.ebay.com/ws/api.dll", data=xml.encode(), headers=h), timeout=120).read())

def t(el, path, default=""):
    x = el.find(path, NS)
    return (x.text or "").strip() if x is not None and x.text else default

def tg(msg):
    tok, chat = os.environ.get("TG_BOT_TOKEN", ""), os.environ.get("TG_CHAT_ID", "")
    if not tok or not chat: return
    try:
        urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage",
            data=urllib.parse.urlencode({"chat_id": chat, "text": msg}).encode()), timeout=30).read()
    except Exception: pass

now = dt.datetime.utcnow(); f = lambda d: d.strftime("%Y-%m-%dT%H:%M:%S.000Z")
orders, page, pages = [], 1, 1
while page <= pages:
    root = call("GetOrders", f"<DetailLevel>ReturnAll</DetailLevel><ModTimeFrom>{f(now - dt.timedelta(days=DAYS))}</ModTimeFrom>"
        f"<ModTimeTo>{f(now)}</ModTimeTo><OrderRole>Seller</OrderRole><OrderStatus>All</OrderStatus>"
        f"<Pagination><EntriesPerPage>100</EntriesPerPage><PageNumber>{page}</PageNumber></Pagination>")
    if t(root, "e:Ack") not in ("Success", "Warning"):
        raise SystemExit("ABORT: eBay " + t(root, "e:Ack") + " " + t(root, "e:Errors/e:ShortMessage"))
    pages = int(t(root, "e:PaginationResult/e:TotalNumberOfPages", "1") or 1)
    orders += root.findall("e:OrderArray/e:Order", NS); page += 1

cand = []
for o in orders:
    if not t(o, "e:PaidTime") or t(o, "e:OrderStatus") in ("Cancelled", "Inactive", "CancelPending"): continue
    if ONLY and t(o, "e:OrderID") != ONLY: continue
    if not ONLY and t(o, "e:PaidTime") < MIN_PAID.replace("Z", ".000Z"): continue
    if t(o, "e:ShippedTime"): continue
    for tr in o.findall("e:TransactionArray/e:Transaction", NS):
        title = t(tr, "e:Item/e:Title")
        if any(k in title.lower() for k in KW):
            cand.append({"oid": t(o, "e:OrderID"), "item": t(tr, "e:Item/e:ItemID"), "user": t(o, "e:BuyerUserID"), "title": title}); break

sent = {}; db = ref = None; fs = None
sa = os.environ.get("FIREBASE_SA", "")
if sa:
    try:
        import firebase_admin
        from firebase_admin import credentials, firestore as fs
        firebase_admin.initialize_app(credentials.Certificate(json.loads(sa)))
        db = fs.client(); ref = db.collection("config").document("ebayMsgSent")
        snap = ref.get(); sent = (snap.to_dict() or {}).get("sent", {}) if snap.exists else {}
    except Exception as e:
        print("WARN Firestore nicht verfügbar:", type(e).__name__, flush=True); ref = None
# zweite, unabhängige Absicherung: bereits gesendete eBay-Nachrichten (Ordner Gesendet) -> (Empfänger, Artikel)
done = set()
page = 1
while True:
    r = call("GetMyMessages", f"<FolderID>1</FolderID><StartTime>{f(now - dt.timedelta(days=DAYS + 2))}</StartTime><EndTime>{f(now + dt.timedelta(days=1))}</EndTime>"
             f"<DetailLevel>ReturnHeaders</DetailLevel><Pagination><EntriesPerPage>200</EntriesPerPage><PageNumber>{page}</PageNumber></Pagination>")
    if t(r, "e:Ack") not in ("Success", "Warning"):
        if SEND: raise SystemExit("ABORT: GetMyMessages " + t(r, "e:Errors/e:ShortMessage"))
        break
    for m in r.findall("e:Messages/e:Message", NS):
        if t(m, "e:Subject") == SUBJECT: done.add((t(m, "e:RecipientUserID").lower(), t(m, "e:ItemID")))
    if page >= int(t(r, "e:PaginationResult/e:TotalNumberOfPages", "1") or 1): break
    page += 1
if SEND and ref is None and SCHED:
    print("ABORT: Firestore nicht verfügbar, geplanter Lauf sendet nichts (Doppelsende-Schutz)", flush=True); SEND = False
todo = [c for c in cand if c["oid"].replace("-", "_") not in sent and (c["user"].lower(), c["item"]) not in done]
print(f"Bestellungen: {len(orders)} | bezahlt mit Stichwort: {len(cand)} | schon gesendet (eBay): {len(done)} | noch ohne Nachricht: {len(todo)} | SEND={int(SEND)}", flush=True)
ok = 0
for c in todo:
    if not SEND: continue
    r = call("AddMemberMessageAAQToPartner", f"<ItemID>{c['item']}</ItemID><MemberMessage><Subject>{escape(SUBJECT)}</Subject>"
             f"<Body>{escape(BODY)}</Body><QuestionType>General</QuestionType><RecipientID>{escape(c['user'])}</RecipientID></MemberMessage>")
    if t(r, "e:Ack") in ("Success", "Warning"):
        ok += 1
        try:
            if ref is not None: ref.set({"sent": {c["oid"].replace("-", "_"): fs.SERVER_TIMESTAMP}}, merge=True)
        except Exception: pass
        tg(f"✉️ رسالة VIN أُرسلت تلقائياً\nالمشتري: {c['user']}\nالقطعة: {c['title']}")
    else:
        print("FAIL", c["oid"][-4:], t(r, "e:Errors/e:ShortMessage"), flush=True)
print("Gesendet:", ok, flush=True)
