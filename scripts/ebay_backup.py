#!/usr/bin/env python3
"""نسخة احتياطية كاملة (قراءة فقط) لكل العروض النشطة في حساب eBay عبر GetSellerList."""
import os, re, sys, json, gzip, time, datetime as dt, urllib.request
ACC = os.environ.get("ACCOUNT", "own")
TOK = os.environ.get("TOKEN_BMW", "") if ACC == "bmw" else os.environ.get("TOKEN_OWN", "")
if not TOK:
    raise SystemExit("ABORT: kein Token für Konto " + ACC)
APP, CERT = os.environ["EBAY_CLIENT_ID"], os.environ["EBAY_CLIENT_SECRET"]
OUT = "backup"; os.makedirs(OUT, exist_ok=True)

def call(name, body, tries=4):
    xml = (f'<?xml version="1.0" encoding="utf-8"?><{name}Request xmlns="urn:ebay:apis:eBLBaseComponents">'
           f'<RequesterCredentials><eBayAuthToken>{TOK}</eBayAuthToken></RequesterCredentials>{body}</{name}Request>')
    h = {"X-EBAY-API-COMPATIBILITY-LEVEL": "1193", "X-EBAY-API-CALL-NAME": name, "X-EBAY-API-SITEID": "77",
         "X-EBAY-API-APP-NAME": APP, "X-EBAY-API-DEV-NAME": "dev", "X-EBAY-API-CERT-NAME": CERT, "Content-Type": "text/xml"}
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request("https://api.ebay.com/ws/api.dll", data=xml.encode(), headers=h), timeout=180).read().decode("utf8", "ignore")
        except Exception as e:
            print("retry", i, e, flush=True); time.sleep(5 * (i + 1))
    raise SystemExit("ABORT: API failed")

now = dt.datetime.utcnow()
f = lambda d: d.strftime("%Y-%m-%dT%H:%M:%S.000Z")
page, total_pages, rows = 1, 1, []
while page <= total_pages:
    body = (f"<DetailLevel>ReturnAll</DetailLevel><EndTimeFrom>{f(now)}</EndTimeFrom><EndTimeTo>{f(now + dt.timedelta(days=119))}</EndTimeTo>"
            f"<Pagination><EntriesPerPage>200</EntriesPerPage><PageNumber>{page}</PageNumber></Pagination>")
    x = call("GetSellerList", body)
    ack = re.search(r"<Ack>(\w+)</Ack>", x)
    if not ack or ack.group(1) not in ("Success", "Warning"):
        print(x[:1500]); raise SystemExit("ABORT: Ack " + (ack.group(1) if ack else "?"))
    m = re.search(r"<TotalNumberOfPages>(\d+)</TotalNumberOfPages>", x)
    total_pages = int(m.group(1)) if m else 1
    if page == 1:
        print("TOTAL", re.search(r"<TotalNumberOfEntries>(\d+)</TotalNumberOfEntries>", x).group(1), "pages", total_pages, flush=True)
    with gzip.open(f"{OUT}/page_{page:04d}.xml.gz", "wt", encoding="utf8") as g:
        g.write(x)
    for it in re.findall(r"<Item>(.*?)</Item>", x, re.S):
        g1 = lambda t: (re.search(rf"<{t}>(.*?)</{t}>", it, re.S) or [None, ""])[1]
        rows.append([g1("ItemID"), g1("Title"), g1("CurrentPrice"), g1("Quantity"), g1("Site"), g1("ListingType")])
    print("page", page, "/", total_pages, "items", len(rows), flush=True)
    page += 1
ids = [r[0] for r in rows]
json.dump({"account": ACC, "taken": f(now), "count": len(rows), "unique": len(set(ids))}, open(f"{OUT}/manifest.json", "w"))
import csv
with open(f"{OUT}/index.csv", "w", newline="", encoding="utf8") as c:
    w = csv.writer(c); w.writerow(["ItemID", "Title", "Price", "Qty", "Site", "Type"]); w.writerows(rows)
print("DONE", len(rows), "unique", len(set(ids)))
