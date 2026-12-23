#!/usr/bin/env python3
"""Nur-Lese-Test: GetOrders (letzte 7 Tage). Gibt KEINE Kundendaten aus (öffentliches Repo) — nur Zähler und Feldnamen."""
import os, re, sys, collections, datetime as dt, urllib.request
TOK = os.environ.get("TOKEN_BMW", "")
if not TOK: raise SystemExit("ABORT: kein Token")
APP, CERT = os.environ["EBAY_CLIENT_ID"], os.environ["EBAY_CLIENT_SECRET"]
now = dt.datetime.utcnow(); f = lambda d: d.strftime("%Y-%m-%dT%H:%M:%S.000Z")
body = (f"<DetailLevel>ReturnAll</DetailLevel><CreateTimeFrom>{f(now-dt.timedelta(days=7))}</CreateTimeFrom>"
        f"<CreateTimeTo>{f(now)}</CreateTimeTo><OrderRole>Seller</OrderRole><OrderStatus>All</OrderStatus>"
        "<Pagination><EntriesPerPage>100</EntriesPerPage><PageNumber>1</PageNumber></Pagination>")
xml = (f'<?xml version="1.0" encoding="utf-8"?><GetOrdersRequest xmlns="urn:ebay:apis:eBLBaseComponents">'
       f'<RequesterCredentials><eBayAuthToken>{TOK}</eBayAuthToken></RequesterCredentials>{body}</GetOrdersRequest>')
h = {"X-EBAY-API-COMPATIBILITY-LEVEL": "1193", "X-EBAY-API-CALL-NAME": "GetOrders", "X-EBAY-API-SITEID": "77",
     "X-EBAY-API-APP-NAME": APP, "X-EBAY-API-DEV-NAME": "dev", "X-EBAY-API-CERT-NAME": CERT, "Content-Type": "text/xml"}
x = urllib.request.urlopen(urllib.request.Request("https://api.ebay.com/ws/api.dll", data=xml.encode(), headers=h), timeout=120).read().decode("utf8", "ignore")
print("Ack:", (re.search(r"<Ack>(\w+)</Ack>", x) or [0, "?"])[1])
for m in re.findall(r"<(?:ShortMessage|Code)>(.*?)</(?:ShortMessage|Code)>", x)[:4]: print("msg:", m)
orders = re.findall(r"<Order>(.*?)</Order>", x, re.S)
print("Orders (7 Tage):", len(orders))
if orders:
    o = orders[0]
    print("Felder (Tag-Namen, erste Bestellung):", sorted(set(re.findall(r"<(\w+)[ >]", o)))[:120])
    print("Länder:", dict(collections.Counter(re.findall(r"<Country>(\w+)</Country>", "".join(re.findall(r"<ShippingAddress>(.*?)</ShippingAddress>", x, re.S))))))
    print("Währungen:", dict(collections.Counter(re.findall(r'<Total currencyID="(\w+)"', x))))
    print("Status:", dict(collections.Counter(re.findall(r"<OrderStatus>(\w+)</OrderStatus>", x))))
    print("Positionen/Bestellung:", dict(collections.Counter(len(re.findall(r"<Transaction>", o)) for o in orders)))

# آخر المبيعات: عنوان/سعر/تاريخ فقط، بلا أي بيانات مشترٍ
import html as _h
print("---- LASTSOLD ----")
body2 = (f"<DetailLevel>ReturnAll</DetailLevel><ModTimeFrom>{f(now-dt.timedelta(days=30))}</ModTimeFrom>"
         f"<ModTimeTo>{f(now)}</ModTimeTo><OrderRole>Seller</OrderRole><OrderStatus>All</OrderStatus>"
         "<Pagination><EntriesPerPage>100</EntriesPerPage><PageNumber>1</PageNumber></Pagination>")
xml2 = xml.replace(body, body2)
x2 = urllib.request.urlopen(urllib.request.Request("https://api.ebay.com/ws/api.dll", data=xml2.encode(), headers=h), timeout=120).read().decode("utf8", "ignore")
rows = []
for o in re.findall(r"<Order>(.*?)</Order>", x2, re.S):
    paid = (re.search(r"<PaidTime>(.*?)</PaidTime>", o) or [0, ""])[1]
    created = (re.search(r"<CreatedTime>(.*?)</CreatedTime>", o) or [0, ""])[1]
    total = (re.search(r"<Total currencyID=\"\w+\">(.*?)</Total>", o) or [0, ""])[1]
    shipped = "ShippedTime" in o
    status = (re.search(r"<OrderStatus>(\w+)</OrderStatus>", o) or [0, ""])[1]
    for t in re.findall(r"<Transaction>(.*?)</Transaction>", o, re.S):
        title = _h.unescape((re.search(r"<Title>(.*?)</Title>", t, re.S) or [0, ""])[1])
        iid = (re.search(r"<ItemID>(\d+)</ItemID>", t) or [0, ""])[1]
        rows.append((paid or created, created, title[:80], iid, total, status, shipped))
rows.sort(reverse=True)
print("ORDERS30", len(rows))
for r in rows[:8]: print("LS", *r)
