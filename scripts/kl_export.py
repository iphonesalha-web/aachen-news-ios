#!/usr/bin/env python3
"""Kleinanzeigen-Export: Top-N teuerste Nicht-Differential-Angebote (DE) -> data/kl/<id>/{text.txt,1.jpg..}"""
import html, os, re, sys, json, urllib.request, pathlib
TOK = os.environ["TOKEN_BMW"]; APP = os.environ["EBAY_CLIENT_ID"]; CERT = os.environ["EBAY_CLIENT_SECRET"]
N = int(os.environ.get("N", "10"))
def call(name, body, site="77"):
    xml = (f'<?xml version="1.0" encoding="utf-8"?><{name}Request xmlns="urn:ebay:apis:eBLBaseComponents">'
           f'<RequesterCredentials><eBayAuthToken>{TOK}</eBayAuthToken></RequesterCredentials>{body}</{name}Request>')
    h = {"X-EBAY-API-COMPATIBILITY-LEVEL": "1193", "X-EBAY-API-CALL-NAME": name, "X-EBAY-API-SITEID": site,
         "X-EBAY-API-APP-NAME": APP, "X-EBAY-API-DEV-NAME": "dev", "X-EBAY-API-CERT-NAME": CERT, "Content-Type": "text/xml"}
    return urllib.request.urlopen(urllib.request.Request("https://api.ebay.com/ws/api.dll", data=xml.encode(), headers=h), timeout=90).read().decode("utf8", "ignore")
def rd(p):
    try: return set(open(p).read().split())
    except Exception: return set()
DE = rd("data/ship_ids.txt")
bad = rd("data/pyro_ids.txt") | rd("data/hidden_union.txt")
DIFF = re.compile(r"differenz|differential|hinterachsgetriebe|sperr|\bdiff\b|achsgetriebe|vorderachsgetriebe", re.I)
PYRO = re.compile(r"airbag|gurtstraff|pretension|gasgenerator|pyro", re.I)
cands = []
for pg in range(1, 126):
    r = call("GetMyeBaySelling", f"<ActiveList><Sort>CurrentPriceDescending</Sort><Pagination><EntriesPerPage>200</EntriesPerPage><PageNumber>{pg}</PageNumber></Pagination></ActiveList>")
    items = re.findall(r"<Item>(.*?)</Item>", r, re.S)
    if pg == 1: print("DBG", re.findall(r"<Ack>(.*?)</Ack>", r), re.findall(r"<ShortMessage>(.*?)</ShortMessage>", r), len(r), re.findall(r"<TotalNumberOfEntries>(\d+)", r))
    if not items: break
    for it in items:
        iid = re.search(r"<ItemID>(\d+)</ItemID>", it).group(1)
        t = html.unescape(re.search(r"<Title>(.*?)</Title>", it, re.S).group(1))
        pm = re.search(r"<CurrentPrice[^>]*>([\d.]+)</CurrentPrice>", it); pr = float(pm.group(1)) if pm else 0
        site = re.search(r"<Site>(.*?)</Site>", it)
        if site and site.group(1) != "Germany": continue
        if iid not in DE: continue
        if iid in bad or DIFF.search(t) or PYRO.search(t): continue
        if not re.search(r"[a-zäöü]{4}", t) or re.search(r"(Traduzione|Rapporto|Posteriore|Anteriore|Cambio )", t): continue  # translated copies
        cands.append((pr, iid, t))
    print("PAGE", pg, "cands", len(cands)); 
    if len(cands) >= N * 3 and pg >= 8: break
cands.sort(reverse=True)
out = pathlib.Path("data/kl"); out.mkdir(parents=True, exist_ok=True)
n = 0
for pr, iid, t in cands:
    if n >= N: break
    r = call("GetItem", f"<ItemID>{iid}</ItemID><DetailLevel>ReturnAll</DetailLevel>")
    dm = re.search(r"<Description>(.*?)</Description>", r, re.S)
    if not dm or "<Site>Germany</Site>" not in r: print("SKIP", iid); continue
    d = html.unescape(dm.group(1))
    d = re.sub(r"<(br|/p|/li|/h\d|/tr)[^>]*>", "\n", d, flags=re.I); d = re.sub(r"<li[^>]*>", "- ", d); d = re.sub(r"<[^>]+>", " ", d)
    d = html.unescape(d); d = re.sub(r"[ \t]+", " ", d); d = re.sub(r"\n\s*\n+", "\n", d).strip()
    d = re.sub(r"[^\n]*(52477|Alsdorf|eBay-Nachricht|Abholung)[^\n]*\n?", "", d, flags=re.I)
    pics = re.findall(r"<PictureURL>(.*?)</PictureURL>", r)[:12]
    cond = re.search(r"<ConditionDisplayName>(.*?)</ConditionDisplayName>", r)
    d_ = out / iid; d_.mkdir(exist_ok=True)
    ok = 0
    for i, u in enumerate(pics, 1):
        try:
            data = urllib.request.urlopen(urllib.request.Request(html.unescape(u), headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
            (d_ / f"{i}.jpg").write_bytes(data); ok += 1
        except Exception as e: print("PICERR", iid, i, e)
    (d_ / "text.txt").write_text(f"TITEL: {t[:60]}\nPREIS: {int(round(pr))} EUR (VB)\nZUSTAND: {cond.group(1) if cond else ''}\nKATEGORIE: (auf Kleinanzeigen: Auto & Teile > Autoteile)\n\nBESCHREIBUNG:\n{d[:3900]}\n", encoding="utf8")
    n += 1; print("KL", iid, f"{pr:.0f}", t[:70], "pics", ok)
print("KLSUM", n)
