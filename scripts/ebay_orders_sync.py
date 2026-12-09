#!/usr/bin/env python3
"""bmw-specialist: bezahlte eBay-Bestellungen (GetOrders, nur lesen) → Entwürfe in Firestore config/ebayEntwuerfe.
Öffentliches Repo: im Log erscheinen NUR Zähler, niemals Kundendaten."""
import os, sys, json, datetime as dt, urllib.request, xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo
TOK = os.environ.get("TOKEN_BMW", "")
if not TOK: raise SystemExit("ABORT: kein eBay-Token")
APP, CERT = os.environ["EBAY_CLIENT_ID"], os.environ["EBAY_CLIENT_SECRET"]
DAYS = int(os.environ.get("DAYS", "14")); DRY = os.environ.get("DRY", "") == "1"
NS = {"e": "urn:ebay:apis:eBLBaseComponents"}

def call(page):
    now = dt.datetime.utcnow(); f = lambda d: d.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    body = (f"<DetailLevel>ReturnAll</DetailLevel><CreateTimeFrom>{f(now - dt.timedelta(days=DAYS))}</CreateTimeFrom>"
            f"<CreateTimeTo>{f(now)}</CreateTimeTo><OrderRole>Seller</OrderRole><OrderStatus>All</OrderStatus>"
            f"<Pagination><EntriesPerPage>100</EntriesPerPage><PageNumber>{page}</PageNumber></Pagination>")
    xml = ('<?xml version="1.0" encoding="utf-8"?><GetOrdersRequest xmlns="urn:ebay:apis:eBLBaseComponents">'
           f'<RequesterCredentials><eBayAuthToken>{TOK}</eBayAuthToken></RequesterCredentials>{body}</GetOrdersRequest>')
    h = {"X-EBAY-API-COMPATIBILITY-LEVEL": "1193", "X-EBAY-API-CALL-NAME": "GetOrders", "X-EBAY-API-SITEID": "77",
         "X-EBAY-API-APP-NAME": APP, "X-EBAY-API-DEV-NAME": "dev", "X-EBAY-API-CERT-NAME": CERT, "Content-Type": "text/xml"}
    return urllib.request.urlopen(urllib.request.Request("https://api.ebay.com/ws/api.dll", data=xml.encode(), headers=h), timeout=120).read()

def t(el, path, default=""):
    x = el.find(path, NS)
    return (x.text or "").strip() if x is not None and x.text else default

def money(el, path):
    x = el.find(path, NS)
    if x is None or not x.text: return 0.0, ""
    return float(x.text), x.get("currencyID", "")

orders, page, pages = [], 1, 1
while page <= pages:
    root = ET.fromstring(call(page))
    if t(root, "e:Ack") not in ("Success", "Warning"):
        raise SystemExit("ABORT: eBay Ack " + t(root, "e:Ack") + " " + t(root, "e:Errors/e:ShortMessage"))
    pages = int(t(root, "e:PaginationResult/e:TotalNumberOfPages", "1") or 1)
    orders += root.findall("e:OrderArray/e:Order", NS); page += 1

berlin = ZoneInfo("Europe/Berlin"); out = {}; skipped = 0
for o in orders:
    status = t(o, "e:OrderStatus"); paid = t(o, "e:PaidTime")
    if not paid or status in ("Cancelled", "Inactive", "CancelPending") or t(o, "e:CancelStatus") not in ("", "NotApplicable"):
        skipped += 1; continue
    oid = t(o, "e:OrderID")
    total, cur = money(o, "e:Total")
    pos = []
    for tr in o.findall("e:TransactionArray/e:Transaction", NS):
        qty = int(t(tr, "e:QuantityPurchased", "1") or 1)
        price, c2 = money(tr, "e:TransactionPrice"); cur = cur or c2
        pos.append({"qty": qty, "title": t(tr, "e:Item/e:Title"), "sku": t(tr, "e:Item/e:SKU") or t(tr, "e:Item/e:ItemID"),
                    "brutto": round(price * qty, 2)})
    if not pos: skipped += 1; continue
    items = round(sum(p["brutto"] for p in pos), 2)
    versand = round(max(0.0, total - items), 2)          # Versand = Gesamt − Artikel (berücksichtigt auch Rabatte)
    a = o.find("e:ShippingAddress", NS)
    ph = t(a, "e:Phone") if a is not None else ""
    d = dt.datetime.fromisoformat(paid.replace("Z", "+00:00")).astimezone(berlin).strftime("%Y-%m-%d")
    out[oid] = {"status": "neu", "datum": d, "user": t(o, "e:BuyerUserID"), "waehrung": cur or "EUR",
                "name": t(a, "e:Name") if a is not None else "",
                "str": ", ".join(x for x in [t(a, "e:Street1"), t(a, "e:Street2")] if x and x != "Invalid Request") if a is not None else "",
                "plz": t(a, "e:PostalCode") if a is not None else "", "ort": t(a, "e:CityName") if a is not None else "",
                "land": t(a, "e:Country") if a is not None else "DE",
                "tel": "" if ph.lower().startswith("invalid") else ph,
                "pos": pos, "versand": versand, "total": round(total, 2), "id": oid}

print("Bestellungen gesamt:", len(orders), "| bezahlt & gültig:", len(out), "| übersprungen:", skipped, flush=True)
if DRY: print("DRY: nichts geschrieben"); sys.exit(0)

import firebase_admin
from firebase_admin import credentials, firestore
sa = os.environ.get("FIREBASE_SA", "")
if not sa: raise SystemExit("ABORT: FIREBASE_SA fehlt")
firebase_admin.initialize_app(credentials.Certificate(json.loads(sa)))
ref = firestore.client().collection("config").document("ebayEntwuerfe")
snap = ref.get(); vorhanden = (snap.to_dict() or {}).get("orders", {}) if snap.exists else {}
neu = {k: v for k, v in out.items() if k not in vorhanden}
for v in neu.values(): v.pop("id", None)
if neu: ref.set({"orders": neu, "updated": firestore.SERVER_TIMESTAMP}, merge=True)
else: ref.set({"updated": firestore.SERVER_TIMESTAMP}, merge=True)
print("Neue Entwürfe geschrieben:", len(neu), "| schon bekannt:", len(out) - len(neu), flush=True)
