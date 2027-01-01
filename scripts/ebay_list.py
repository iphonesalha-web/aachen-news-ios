#!/usr/bin/env python3
"""نشر/فحص إعلان eBay عبر Trading API (حساب akaarr). الوضع الافتراضي: verify فقط (لا ينشر)."""
import html, os, re, sys, json, glob, urllib.request, uuid
ACCOUNT = os.environ.get("ACCOUNT", "own")
TOK = os.environ.get("TOKEN_BMW", "") if ACCOUNT == "bmw" else os.environ.get("TOKEN_OWN", os.environ.get("EBAY_USER_TOKEN", ""))
if not TOK:
    raise SystemExit("ABORT: kein Token für Konto " + ACCOUNT + " (Secret fehlt oder leer)")
APP, CERT = os.environ["EBAY_CLIENT_ID"], os.environ["EBAY_CLIENT_SECRET"]
print("ACCOUNT", ACCOUNT)
MODE = os.environ.get("MODE", "verify")
LISTING = json.load(open("data/ebay_listing.json", encoding="utf8"))

SITE_OVR = ["77"]
def hdr(call):
    return {"X-EBAY-API-COMPATIBILITY-LEVEL": "1193", "X-EBAY-API-CALL-NAME": call, "X-EBAY-API-SITEID": SITE_OVR[0],
            "X-EBAY-API-APP-NAME": APP, "X-EBAY-API-DEV-NAME": "dev", "X-EBAY-API-CERT-NAME": CERT}

def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def call(name, body):
    xml = (f'<?xml version="1.0" encoding="utf-8"?><{name}Request xmlns="urn:ebay:apis:eBLBaseComponents">'
           f'<RequesterCredentials><eBayAuthToken>{TOK}</eBayAuthToken></RequesterCredentials>{body}</{name}Request>')
    h = hdr(name); h["Content-Type"] = "text/xml"
    return urllib.request.urlopen(urllib.request.Request("https://api.ebay.com/ws/api.dll", data=xml.encode(), headers=h), timeout=90).read().decode("utf8", "ignore")

def upload(path):
    """UploadSiteHostedPictures أُلغي (30.09.2026): نمرّر رابط الصورة العام مباشرة."""
    return "https://raw.githubusercontent.com/iphonesalha-web/aachen-news-ios/main/" + path

def joinnums(t):
    def f(m):
        g = m.group(0); parts = g.split(); d = "".join(parts)
        return d if len(parts) >= 2 and len(d) <= 11 and not all(len(x) >= 7 for x in parts) else g
    return re.sub(r"(?<![\w.,/-])\d{1,8}(?: \d{1,8}){1,4}(?![\w])", f, t)

def getitem(iid):
    for sid in ("77", "186", "101", "71", "3", "205", "23", "16", "193", "146"):
        SITE_OVR[0] = sid
        r = call("GetItem", f"<ItemID>{iid}</ItemID><DetailLevel>ReturnAll</DetailLevel>")
        if "exceeded usage limit" in r: print("LIMIT eBay API daily limit reached - stopping"); raise SystemExit(0)
        if "<Description>" in r: return r
    SITE_OVR[0] = "77"
    return r

def main():
    L = LISTING
    urls = L.get("pictures") or [upload(p) for p in sorted(glob.glob("tmp_photos/*.jpg"))]
    if not L.get("pictures"):
        L["pictures"] = urls
        json.dump(L, open("/tmp/pics.json", "w"))
    assert len(L["title"]) <= 80, len(L["title"])
    specs = "".join(f"<NameValueList><Name>{esc(k)}</Name><Value>{esc(v)}</Value></NameValueList>" for k, v in L["specifics"].items())
    item = (f"<Item><Title>{esc(L['title'])}</Title><Description><![CDATA[{L['description']}]]></Description>"
            f"<PrimaryCategory><CategoryID>{L['category']}</CategoryID></PrimaryCategory>"
            f"<StartPrice currencyID=\"EUR\">{L['price']}</StartPrice><ConditionID>3000</ConditionID>"
            f"<Country>DE</Country><Currency>EUR</Currency><Location>{esc(L['location'])}</Location><PostalCode>{L['postal']}</PostalCode>"
            f"<DispatchTimeMax>{L['dispatch_days']}</DispatchTimeMax><ListingDuration>GTC</ListingDuration><ListingType>FixedPriceItem</ListingType>"
            f"<Quantity>1</Quantity><ItemSpecifics>{specs}</ItemSpecifics>"
            f"<PictureDetails>{''.join('<PictureURL>'+esc(u)+'</PictureURL>' for u in urls)}</PictureDetails>"
            f"<ShippingDetails><ShippingType>Flat</ShippingType><ShippingServiceOptions><ShippingServicePriority>1</ShippingServicePriority>"
            f"<ShippingService>{L['shipping_service']}</ShippingService><ShippingServiceCost currencyID=\"EUR\">{L['shipping_cost']}</ShippingServiceCost></ShippingServiceOptions></ShippingDetails>"
            f"<SellerProfiles><SellerPaymentProfile><PaymentProfileID>{L['payment_profile']}</PaymentProfileID></SellerPaymentProfile>"
            f"<SellerReturnProfile><ReturnProfileID>{L['return_profile']}</ReturnProfileID></SellerReturnProfile></SellerProfiles></Item>")
    name = "AddFixedPriceItem" if MODE == "publish" else "VerifyAddFixedPriceItem"
    r = call(name, item)
    print("MODE", MODE, "Ack", re.findall(r"<Ack>(.*?)</Ack>", r))
    for m in re.finditer(r"<Errors>(.*?)</Errors>", r, re.S):
        b = m.group(1)
        print("ERR", re.findall(r"<SeverityCode>(.*?)<", b), re.findall(r"<LongMessage>(.*?)<", b))
    fees = re.findall(r"<Name>(.*?)</Name><Fee currencyID=\"EUR\">([\d.]+)</Fee>", r)
    print("FEES", [f for f in fees if float(f[1]) > 0])
    print("ITEMID", re.findall(r"<ItemID>(\d+)</ItemID>", r))

if MODE == "profiles":
    r = call("GetUserPreferences", "<ShowSellerProfilePreferences>true</ShowSellerProfilePreferences>")
    print("Ack", re.findall(r"<Ack>(.*?)</Ack>", r), re.findall(r"<LongMessage>(.*?)<", r)[:2])
    for m in re.finditer(r"<SupportedSellerProfile>(.*?)</SupportedSellerProfile>", r, re.S):
        b = m.group(1)
        print("PROFILE", re.findall(r"<ProfileType>(.*?)<", b), re.findall(r"<ProfileID>(.*?)<", b), re.findall(r"<ProfileName>(.*?)<", b), re.findall(r"<ShortSummary>(.*?)<", b)[:1])
elif MODE.startswith("suggest:"):
    r = call("GetSuggestedCategories", f"<Query>{esc(MODE[8:])}</Query>")
    for m in re.finditer(r"<SuggestedCategory>(.*?)</SuggestedCategory>", r, re.S):
        b = m.group(1)
        print("CAT", re.findall(r"<CategoryID>(.*?)<", b)[:1], re.findall(r"<CategoryName>(.*?)<", b), re.findall(r"<PercentItemFound>(.*?)<", b))
elif MODE.startswith("catspec:"):
    r = call("GetCategorySpecifics", f"<CategoryID>{MODE[8:]}</CategoryID>")
    for m in re.finditer(r"<NameRecommendation>(.*?)</NameRecommendation>", r, re.S):
        b = m.group(1)
        print("SPEC", re.findall(r"<Name>(.*?)</Name>", b)[:1], "REQ" if "Required" in b else "")
elif MODE.startswith("taxo:"):
    import base64, urllib.parse
    cred = base64.b64encode(f"{APP}:{CERT}".encode()).decode()
    rq = urllib.request.Request("https://api.ebay.com/identity/v1/oauth2/token", data=b"grant_type=client_credentials&scope=https%3A%2F%2Fapi.ebay.com%2Foauth%2Fapi_scope",
        headers={"Authorization": "Basic " + cred, "Content-Type": "application/x-www-form-urlencoded"})
    at = json.load(urllib.request.urlopen(rq, timeout=60))["access_token"]
    q = urllib.parse.quote(MODE[5:])
    d = json.load(urllib.request.urlopen(urllib.request.Request(f"https://api.ebay.com/commerce/taxonomy/v1/category_tree/77/get_category_suggestions?q={q}", headers={"Authorization": "Bearer " + at}), timeout=60))
    for x in d.get("categorySuggestions", [])[:6]:
        print("TAXO", x["category"]["categoryId"], x["category"]["categoryName"], "|", " > ".join(a["categoryName"] for a in x.get("categoryTreeNodeAncestors", [])))
elif MODE.startswith("newkl"):
    pubn = MODE.startswith("newkl!")
    pics = ["https://img.kleinanzeigen.de/api/v1/prod-ads/images/71/71b20d87-78fd-4577-a942-80ada6b92879?rule=$_59.AUTO",
            "https://img.kleinanzeigen.de/api/v1/prod-ads/images/61/613a6af7-7020-454f-868f-17dc34a864ba?rule=$_59.AUTO",
            "https://img.kleinanzeigen.de/api/v1/prod-ads/images/b6/b654b6bd-c236-4b16-9704-528565d0fd41?rule=$_59.AUTO",
            "https://img.kleinanzeigen.de/api/v1/prod-ads/images/7b/7bcdb813-dadc-4790-aa20-a3ff4f7fa8cf?rule=$_59.AUTO"]
    title = "BMW E60 E61 LCI M5 S85 Gelenkwelle Kardanwelle Schaltgetriebe 2282720"
    desc = ("<div style=\"font-family:Arial,sans-serif;font-size:15px;line-height:1.5\"><h2>BMW M5 E60 / E61 LCI (S85) – Gelenkwelle / Kardanwelle</h2>"
            "<h3>Beschreibung</h3><ul><li>Gelenkwelle (Kardanwelle) für BMW 5er E60 / E61 LCI M5 mit S85-Motor</li>"
            "<li>Für Fahrzeuge mit Schaltgetriebe (manuell)</li><li>Teilenummer: 2282720</li>"
            "<li>Gebrauchter Zustand, auf Funktion geprüft, Gebrauchsspuren vorhanden</li><li>Verkauf wie abgebildet</li></ul>"
            "<h3>Versand</h3><p>Innerhalb Deutschlands per GLS. Abholung nach Terminabsprache per eBay-Nachricht möglich.</p>"
            "<h3>Hinweis</h3><p>Bitte prüfen Sie vor dem Kauf anhand der Teilenummer, ob die Welle zu Ihrem Fahrzeug passt. Bei Fragen schreiben Sie uns gern über eBay.</p></div>")
    specs = {"Marke": "BMW", "Hersteller": "BMW", "Herstellernummer": "2282720"}
    sp = "".join(f"<NameValueList><Name>{esc(k)}</Name><Value>{esc(v)}</Value></NameValueList>" for k, v in specs.items())
    item = (f"<Item><Title>{esc(title)}</Title><Description><![CDATA[{desc}]]></Description>"
            "<PrimaryCategory><CategoryID>262251</CategoryID></PrimaryCategory><StartPrice currencyID=\"EUR\">899.00</StartPrice><ConditionID>3000</ConditionID>"
            "<Country>DE</Country><Currency>EUR</Currency><Location>Alsdorf</Location><PostalCode>52477</PostalCode><DispatchTimeMax>3</DispatchTimeMax>"
            "<ListingDuration>GTC</ListingDuration><ListingType>FixedPriceItem</ListingType><Quantity>1</Quantity>"
            f"<ItemSpecifics>{sp}</ItemSpecifics><PictureDetails>{''.join('<PictureURL>'+esc(u)+'</PictureURL>' for u in pics)}</PictureDetails>"
            "<SellerProfiles><SellerPaymentProfile><PaymentProfileID>185092124025</PaymentProfileID></SellerPaymentProfile>"
            "<SellerReturnProfile><ReturnProfileID>125263304025</ReturnProfileID></SellerReturnProfile>"
            "<SellerShippingProfile><ShippingProfileID>261762229025</ShippingProfileID></SellerShippingProfile></SellerProfiles></Item>")
    r = call("AddFixedPriceItem" if pubn else "VerifyAddFixedPriceItem", item)
    print("KL Ack", re.findall(r"<Ack>(.*?)</Ack>", r))
    for m in re.finditer(r"<Errors>(.*?)</Errors>", r, re.S):
        b = m.group(1)
        print("KL ERR", re.findall(r"<SeverityCode>(.*?)<", b), re.findall(r"<LongMessage>(.*?)<", b))
    print("KL FEES", [f for f in re.findall(r"<Name>(.*?)</Name><Fee currencyID=\"EUR\">([\d.]+)</Fee>", r) if float(f[1]) > 0])
    iid = re.findall(r"<ItemID>(\d+)</ItemID>", r)
    print("KL ITEMID", iid)
    if pubn and iid:
        body = (f"<Item><ItemID>{iid[0]}</ItemID><ShippingDetails><ShippingType>Flat</ShippingType><ShippingServiceOptions><ShippingServicePriority>1</ShippingServicePriority>"
                "<ShippingService>DE_GLSPaket</ShippingService><ShippingServiceCost currencyID=\"EUR\">25.00</ShippingServiceCost></ShippingServiceOptions></ShippingDetails></Item>")
        r2 = call("ReviseFixedPriceItem", body)
        print("KL REV", re.findall(r"<Ack>(.*?)</Ack>", r2), re.findall(r"<LongMessage>(.*?)<", r2)[:2])
elif MODE.startswith("retitle"):
    apply = MODE.startswith("retitle!:")
    ids_ = open("data/pyro_ids.txt").read().split()
    SAFE = re.compile(r"steuer|sensor|control unit|controlador|centralina|unità|unité|unidad|gateway|armaturenbrett|dashboard|cockpit|tableau|salpicadero|schleif|slip ring|wickel|coil spring|clock\s*spring|anillo|\bicm\b|abitacolo|habitacle|cabina", re.I)
    RISKY = re.compile(r"fahrer|beifahrer|lenkrad|knie|seiten|vorhang|kopf|gurt|tenditore|pretens|prétens|steering|driver|passenger|curtain|knee|gasgenerator|gas\s*generator", re.I)
    ok = skip = bad = 0
    for iid in ids_:
        r = call("GetItem", f"<ItemID>{iid}</ItemID><DetailLevel>ReturnAll</DetailLevel>")
        t = html.unescape(re.search(r"<Title>(.*?)</Title>", r, re.S).group(1))
        if not re.search(r"air\s*bag", t, re.I): print("RT", iid, "SKIP no-airbag-in-title"); skip += 1; continue
        if RISKY.search(t) or not SAFE.search(t): print("RT", iid, "REVIEW", t[:80]); bad += 1; continue
        n = re.sub(r"(?i)\s*\b(?:de|di|of|d')\s*air\s*bag\b", "", t)
        n = re.sub(r"(?i)air\s*bag(\w)", lambda m_: m_.group(1).upper(), n)
        n = re.sub(r"(?i)'?\bair\s*bag\b", "", n)
        n = re.sub(r"\s+", " ", n).strip()
        if n.lower() == t.lower() or len(n) < 15: print("RT", iid, "REVIEW2", t[:80]); bad += 1; continue
        print("RT", iid, "|", t[:80], "->", n[:80])
        if apply:
            r2 = call("ReviseFixedPriceItem", f"<Item><ItemID>{iid}</ItemID><Title>{esc(n[:80])}</Title></Item>")
            print("RTREV", iid, re.findall(r"<Ack>(.*?)</Ack>", r2), [m[:90] for m in re.findall(r"<LongMessage>(.*?)<", r2)[:1]])
        ok += 1
    print("RTSUM ok", ok, "review", bad, "skip", skip)
elif MODE.startswith("newdesc"):
    apply = MODE.startswith("newdesc!:")
    _a = MODE.split(":", 1)[1]
    if _a.startswith("file:"):
        _, fp, st, cn = _a.split(":"); ids_ = open(fp).read().split()[int(st):int(st) + int(cn)]
    else: ids_ = _a.split(",")
    ok = sk = 0
    for iid in ids_:
        r = call("GetItem", f"<ItemID>{iid}</ItemID><DetailLevel>ReturnAll</DetailLevel>")
        if "exceeded usage limit" in r: print("LIMIT eBay API daily limit reached at", iid); break
        site = (re.search(r"<Site>(.*?)</Site>", r) or [0, ""])[1]
        title = html.unescape(re.search(r"<Title>(.*?)</Title>", r, re.S).group(1)).strip()
        dm = re.search(r"<Description>(.*?)</Description>", r, re.S)
        d = html.unescape(dm.group(1)) if dm else ""
        if site != "Germany": print("ND", iid, "SKIP site", site); sk += 1; continue
        if "Hinweis zum Teil" in d and "Teilenummer:" in d and "GLS" in d: print("ND", iid, "SKIP already"); sk += 1; continue
        t = re.sub(r"(?is)<(style|script).*?</\\1>", " ", d); t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
        t = re.sub(r"<[^>]+>", " ", t); t = html.unescape(t).replace("\xa0", " "); t = re.sub(r"\s+", " ", t).strip()
        cut = re.search(r"Falls es Probleme|Normal \d+ \d+ false|MicrosoftInternetExplorer|Bitte pr[üu]fen Sie anhand", t)
        head = t[:cut.start()] if cut else t
        low = head
        for tok in sorted(set(re.findall(r"[\w\-/&.,()!+äöüÄÖÜß]+", title)), key=len, reverse=True): low = low.replace(tok, " ")
        low = re.sub(r"Original Ersatzteil|Allgemeiner Zustand\s*:|gebrauchter Zustand auf Funktion geprüft\.?|Gebrauchsspuren sind vorhanden!?|Lieferumfang\s*:|Geliefert wird wie abgebildet verkauft\s*\.?", " ", low)
        low = re.sub(r"(?i)\bTeile\s*Nr\.?|\bORIGINAL\b|\bAllgemein(?:er)?\s+Zustand\b|\bZustand\s+gebraucht\b|\bgebraucht\b|\bTN\b", " ", low)
        low = re.sub(r"[\s.,;:!&\-]+", " ", low).strip()
        if len(low) < 4: low = ""
        if len(low) > 150: print("ND", iid, "SKIP custom", len(low), low[:80]); sk += 1; continue
        parts = sorted(set(re.findall(r"\b\d{6,12}(?:-\d{1,3})?\b", title)), key=title.find)
        models = [m for m in dict.fromkeys(re.findall(r"\b(?:[EFGUI]\d{2}|X\d|Z\d|R\d{2}|MINI)\b", title))]
        zust = "gebraucht, auf Funktion geprüft, Gebrauchsspuren vorhanden" if "Funktion geprüft" in head else "gebraucht"
        li = [f"<li>Artikel: {esc(joinnums(title))}</li>"]
        if models: li.append(f"<li>Passend für: BMW {esc(' '.join(models))}</li>")
        if parts: li.append(f"<li>Teilenummer: {esc(', '.join(parts))}</li>")
        li.append(f"<li>Zustand: {zust}</li>")
        li.append("<li>Lieferumfang: wie abgebildet</li>")
        if low: li.append(f"<li>Weitere Angaben: {esc(joinnums(low))}</li>")
        new = ("<div style=\"font-family:Arial,sans-serif;font-size:15px;line-height:1.5\"><h2>" + esc(joinnums(title)) + "</h2><h3>Artikel</h3><ul>" + "".join(li) + "</ul>"
               "<h3>Versand</h3><p>Innerhalb Deutschlands per GLS, ins Ausland per UPS. Abholung nach Terminabsprache per eBay-Nachricht in 52477 Alsdorf möglich.</p>"
               "<h3>Hinweis zum Teil</h3><p>Bitte prüfen Sie anhand der Teilenummer, ob das Teil zu Ihrem Fahrzeug passt. Bei Fragen senden Sie uns die Fahrgestellnummer per eBay-Nachricht, wir prüfen das gern für Sie.</p></div>")
        print("ND", iid, "OK", title[:50], "| parts", parts, "| models", len(models), "| extra", low[:60])
        if apply:
            r2 = call("ReviseFixedPriceItem", f"<Item><ItemID>{iid}</ItemID><Description><![CDATA[{new}]]></Description></Item>")
            print("NDREV", iid, re.findall(r"<Ack>(.*?)</Ack>", r2), [m[:80] for m in re.findall(r"<LongMessage>(.*?)<", r2)[:1]])
        ok += 1
    print("NDSUM ok", ok, "skip", sk)
elif MODE.startswith("joinnum"):
    apply = MODE.startswith("joinnum!:")
    _a = MODE.split(":", 1)[1]
    if _a.startswith("file:"):
        _, fp, st, cn = _a.split(":"); ids_ = open(fp).read().split()[int(st):int(st) + int(cn)]
    else: ids_ = _a.split(",")
    ch = 0
    for iid in ids_:
        r = call("GetItem", f"<ItemID>{iid}</ItemID><DetailLevel>ReturnAll</DetailLevel>")
        dm = re.search(r"<Description>(.*?)</Description>", r, re.S)
        if not dm: continue
        d = html.unescape(dm.group(1))
        if "Hinweis zum Teil" not in d: continue
        parts_ = re.split(r"(<[^>]+>)", d)
        nd = "".join(x if x.startswith("<") else joinnums(x) for x in parts_)
        tt = html.unescape(re.search(r"<Title>(.*?)</Title>", r, re.S).group(1)); nt = joinnums(tt) if not _a.startswith("file:") else tt
        if nd == d and nt == tt: continue
        ch += 1; print("JN", iid, "changed", tt != nt)
        if apply:
            tx = f"<Title>{esc(nt)}</Title>" if nt != tt else ""
            r2 = call("ReviseFixedPriceItem", f"<Item><ItemID>{iid}</ItemID>{tx}<Description><![CDATA[{nd}]]></Description></Item>")
            print("JNREV", iid, re.findall(r"<Ack>(.*?)</Ack>", r2))
    print("JNSUM changed", ch)
elif MODE.startswith("num7"):
    apply = MODE.startswith("num7!:")
    _a = MODE.split(":", 1)[1]
    if _a.startswith("file:"):
        _, fp, st, cn = _a.split(":"); ids_ = open(fp).read().split()[int(st):int(st) + int(cn)]
    else: ids_ = _a.split(",")
    _long = re.compile(r"(?<![\w.,/-])\d{8,}(?![\w])")
    def cut(t): return re.sub(r"\s{2,}", " ", _long.sub("", t))
    ch = 0
    for iid in ids_:
        r = call("GetItem", f"<ItemID>{iid}</ItemID><DetailLevel>ReturnAll</DetailLevel>")
        dm = re.search(r"<Description>(.*?)</Description>", r, re.S)
        if not dm: print("N7 noDesc", iid); continue
        d = html.unescape(dm.group(1))
        parts_ = re.split(r"(<[^>]+>)", d)
        nd = "".join(x if x.startswith("<") else cut(x) for x in parts_)
        nd = re.sub(r"<li>\s*Weitere Angaben:\s*</li>", "", nd)
        tt = html.unescape(re.search(r"<Title>(.*?)</Title>", r, re.S).group(1)); nt = cut(tt).strip()
        if nd == d and nt == tt: print("N7 same", iid); continue
        removed = sorted(set(_long.findall(re.sub(r"<[^>]+>", " ", d)) + _long.findall(tt)))
        ch += 1; print("N7", iid, "removed", removed, "titleChanged", tt != nt)
        if apply:
            tx = f"<Title>{esc(nt)}</Title>" if nt != tt else ""
            r2 = call("ReviseFixedPriceItem", f"<Item><ItemID>{iid}</ItemID>{tx}<Description><![CDATA[{nd}]]></Description></Item>")
            print("N7REV", iid, re.findall(r"<Ack>(.*?)</Ack>", r2))
    print("N7SUM changed", ch)
elif MODE.startswith("num9"):
    apply = MODE.startswith("num9!:")
    _a = MODE.split(":", 1)[1]
    if _a.startswith("file:"):
        _, fp, st, cn = _a.split(":"); ids_ = open(fp).read().split()[int(st):int(st) + int(cn)]
    else: ids_ = _a.split(",")
    _run8 = re.compile(r"\d{8,}")
    _grp = re.compile(r"(?<![\w.,/-])\d+(?: \d+){1,5}(?![\w])")
    _pick9 = re.compile(r"[^.!?<>]*52477\s+Alsdorf[^.!?<>]*[.!?]?", re.I)
    def _g(m):
        toks = m.group(0).split()
        if len("".join(toks)) < 8: return m.group(0)
        keep = []
        for x in toks:
            if len(x) >= 5 and x not in keep: keep.append(x)
        return " ".join(keep)
    def cut9(t):
        t = _grp.sub(_g, t)
        t = _run8.sub("", t)
        t = _pick9.sub("", t)
        t = re.sub(r"\s+/\s*(?=\s|$)", " ", t)
        return re.sub(r"\s{2,}", " ", t)
    ch = 0
    for iid in ids_:
        r = getitem(iid)
        dm = re.search(r"<Description>(.*?)</Description>", r, re.S)
        if not dm: print("N9 noDesc", iid); continue
        d = html.unescape(dm.group(1))
        parts_ = re.split(r"(<[^>]+>)", d)
        nd = "".join(x if x.startswith("<") else cut9(x) for x in parts_)
        nd = re.sub(r"<li>\s*Weitere Angaben:\s*</li>", "", nd)
        tt = html.unescape(re.search(r"<Title>(.*?)</Title>", r, re.S).group(1)); nt = cut9(tt).strip()
        if nd == d and nt == tt: print("N9 same", iid); continue
        ch += 1; print("N9", iid, "descChanged", nd != d, "titleChanged", tt != nt, "len", len(d), "->", len(nd))
        if apply:
            tx = f"<Title>{esc(nt)}</Title>" if nt != tt else ""
            r2 = call("ReviseFixedPriceItem", f"<Item><ItemID>{iid}</ItemID>{tx}<Description><![CDATA[{nd}]]></Description></Item>")
            print("N9REV", iid, re.findall(r"<Ack>(.*?)</Ack>", r2))
    print("N9SUM changed", ch)
elif MODE.startswith("clean2"):
    apply = MODE.startswith("clean2!:")
    _a = MODE.split(":", 1)[1]
    if _a.startswith("file:"):
        _, fp, st, cn = _a.split(":"); ids_ = open(fp).read().split()[int(st):int(st) + int(cn)]
    else: ids_ = _a.split(",")
    _dup = re.compile(r"(?<![\w.,/-])(\d{5,})(?:\s+\1)+(?![\w])")
    _pick = re.compile(r"[^.<>]*52477\s*Alsdorf[^.<>]*\.?\s*")
    def cl(t): return _pick.sub("", _dup.sub(r"\1", t))
    ch = 0
    for iid in ids_:
        r = call("GetItem", f"<ItemID>{iid}</ItemID><DetailLevel>ReturnAll</DetailLevel>")
        dm = re.search(r"<Description>(.*?)</Description>", r, re.S)
        if not dm: print("C2 noDesc", iid); continue
        d = html.unescape(dm.group(1))
        nd = "".join(x if x.startswith("<") else cl(x) for x in re.split(r"(<[^>]+>)", d))
        if nd == d: print("C2 same", iid); continue
        nd_dup = len(_dup.findall(re.sub(r"<[^>]+>", " ", d))); had_pick = bool(re.search(r"52477\s*Alsdorf", d))
        ch += 1; print("C2", iid, "dups", nd_dup, "pickup", had_pick)
        if apply:
            r2 = call("ReviseFixedPriceItem", f"<Item><ItemID>{iid}</ItemID><Description><![CDATA[{nd}]]></Description></Item>")
            print("C2REV", iid, re.findall(r"<Ack>(.*?)</Ack>", r2))
    print("C2SUM changed", ch)
elif MODE.startswith("phone"):
    apply = MODE.startswith("phone!:")
    _a = MODE.split(":", 1)[1]
    if _a.startswith("file:"):
        _, fp, st, cn = _a.split(":"); ids_ = open(fp).read().split()[int(st):int(st) + int(cn)]
    else: ids_ = _a.split(",")
    _ph = re.compile(r"(?<![\w.,/-])(?:\+|00)\d{1,3}[\s./-]*(?:\(0\))?[\s./-]*\d{2,5}(?:[\s./-]\d{1,6}){1,4}(?![\w])")
    def clp(t): return re.sub(r"\s{2,}", " ", _ph.sub("", t))
    ch = 0
    for iid in ids_:
        r = call("GetItem", f"<ItemID>{iid}</ItemID><DetailLevel>ReturnAll</DetailLevel>")
        dm = re.search(r"<Description>(.*?)</Description>", r, re.S)
        if not dm: print("PH noDesc", iid); continue
        d = html.unescape(dm.group(1))
        nd = "".join(x if x.startswith("<") else clp(x) for x in re.split(r"(<[^>]+>)", d))
        tt = html.unescape(re.search(r"<Title>(.*?)</Title>", r, re.S).group(1))
        n = len(_ph.findall(re.sub(r"<[^>]+>", " ", d)))
        if nd == d: print("PH same", iid, "title", bool(_ph.search(tt))); continue
        ch += 1; print("PH", iid, "matches", n)
        if apply:
            r2 = call("ReviseFixedPriceItem", f"<Item><ItemID>{iid}</ItemID><Description><![CDATA[{nd}]]></Description></Item>")
            print("PHREV", iid, re.findall(r"<Ack>(.*?)</Ack>", r2), re.findall(r"<ShortMessage>(.*?)</ShortMessage>", r2)[:2])
    print("PHSUM changed", ch)
elif MODE.startswith("viol:"):
    for iid in MODE[5:].split(","):
        r = call("GetItem", f"<ItemID>{iid}</ItemID><DetailLevel>ReturnAll</DetailLevel>")
        pv = re.search(r"<ItemPolicyViolation>(.*?)</ItemPolicyViolation>", r, re.S)
        print("VI", iid, "status", re.findall(r"<ListingStatus>(.*?)<", r), "viol", (re.sub(r"<[^>]+>", " ", pv.group(1))[:200] if pv else None), "hidden-ish tags", re.findall(r"<(?:Hidden|HideFromSearch|ReasonHideFromSearch)[^>]*>(.*?)<", r))
elif MODE.startswith("fixphone"):
    apply = MODE.startswith("fixphone!:")
    _a = MODE.split(":", 1)[1]
    _, fp, st, cn = _a.split(":"); ids_ = open(fp).read().split()[int(st):int(st) + int(cn)]
    RULES = [(r"(?i)per\s+Telefon\s+oder\s+E-?Mail", "per eBay-Nachricht"), (r"(?i)Telefon\s+oder\s+E-?Mail", "eBay-Nachricht"),
             (r"(?i)por\s+tel[eé]fono\s+o\s+(?:por\s+)?correo(?:\s+electr[oó]nico)?", "por mensaje de eBay"), (r"(?i)tel[eé]fono\s+o\s+correo(?:\s+electr[oó]nico)?", "mensaje de eBay"),
             (r"(?i)by\s+(?:phone|telephone)\s+or\s+e-?mail", "via eBay message"), (r"(?i)(?:phone|telephone)\s+or\s+e-?mail", "eBay message"),
             (r"(?i)(?:A\s+PROPOSITO|A\s+PROP[OÓ]SITO|ÜBRIGENS|BY\s+THE\s+WAY|POR\s+CIERTO|AU\s+FAIT|D['’]AILLEURS|BTW)\s*:\s*[^!<]{0,200}?(?:BMW|Honda)[^!<]{0,120}!+", ""),
             (r"(?i)telefono\s+o\s+e-?mail", "messaggio eBay"), (r"(?i)t[eé]l[eé]phone\s+ou\s+(?:e-?mail|courriel)", "message eBay")]
    ch = 0
    for iid in ids_:
        r = getitem(iid)
        dm = re.search(r"<Description>(.*?)</Description>", r, re.S)
        if not dm: continue
        d = html.unescape(dm.group(1)); segs = re.split(r"(<[^>]+>)", d); out = []
        for x in segs:
            if not x.startswith("<"):
                for rx, rep in RULES: x = re.sub(rx, rep, x)
            out.append(x)
        nd = "".join(out)
        ADV = re.compile(r"(?is)(?:A\s+PROPOSITO|A\s+PROP[OÓ]SITO|ÜBRIGENS|BY\s+THE\s+WAY|POR\s+CIERTO|AU\s+FAIT|D['’]AILLEURS|BTW)\s*(?::|&nbsp;|\xa0|</?[a-z][^>]*>|\s)*?(?:[^!<]|<[^>]*>){0,300}?(?:BMW|Honda)(?:[^!<]|<[^>]*>){0,160}?!+")
        m_ = ADV.search(nd)
        if m_:
            tg = lambda z: len(re.findall(r"<[^>]+>", z))
            cand = ADV.sub("", nd, count=1)
            if tg(nd) - tg(cand) == tg(m_.group(0)): nd = cand
            else: print("FP", iid, "adv-tag-skip")
        if nd == d: continue
        ch += 1; print("FP", iid, "changed")
        if apply:
            r2 = call("ReviseFixedPriceItem", f"<Item><ItemID>{iid}</ItemID><Description><![CDATA[{nd}]]></Description></Item>")
            print("FPREV", iid, re.findall(r"<Ack>(.*?)</Ack>", r2), [m[:80] for m in re.findall(r"<LongMessage>(.*?)<", r2)[:1]])
    print("FPSUM changed", ch)
elif MODE.startswith("revnew"):
    # يعدّل عنوان ووصف ومواصفات إعلان منشور من data/newlist.json (لا يغيّر السعر ولا الصور)
    apply = MODE.startswith("revnew!:")
    N = json.load(open("data/newlist.json", encoding="utf8"))
    iid = MODE.split(":", 1)[1]
    assert len(N["title"]) <= 80, len(N["title"])
    sp = "".join(f"<NameValueList><Name>{esc(k)}</Name><Value>{esc(v)}</Value></NameValueList>" for k, v in N["specifics"].items())
    print("RV", iid, "|", N["title"], "| specs", list(N["specifics"].items()))
    if apply:
        r2 = call("ReviseFixedPriceItem", f"<Item><ItemID>{iid}</ItemID><Title>{esc(N['title'])}</Title><Description><![CDATA[{N['description']}]]></Description><ItemSpecifics>{sp}</ItemSpecifics></Item>")
        print("RVREV", iid, re.findall(r"<Ack>(.*?)</Ack>", r2), [m[:160] for m in re.findall(r"<LongMessage>(.*?)<", r2)[:3]])
elif MODE.startswith("newlist"):
    pubn = MODE.startswith("newlist!")
    N = json.load(open("data/newlist.json", encoding="utf8"))
    sp = "".join(f"<NameValueList><Name>{esc(k)}</Name><Value>{esc(v)}</Value></NameValueList>" for k, v in N["specifics"].items())
    item = (f"<Item><Title>{esc(N['title'])}</Title><Description><![CDATA[{N['description']}]]></Description>"
            f"<PrimaryCategory><CategoryID>{N['category']}</CategoryID></PrimaryCategory><StartPrice currencyID=\"EUR\">{N['price']}</StartPrice><ConditionID>3000</ConditionID>"
            "<Country>DE</Country><Currency>EUR</Currency><Location>Alsdorf</Location><PostalCode>52477</PostalCode><DispatchTimeMax>2</DispatchTimeMax>"
            "<ListingDuration>GTC</ListingDuration><ListingType>FixedPriceItem</ListingType><Quantity>1</Quantity>"
            f"<ItemSpecifics>{sp}</ItemSpecifics><PictureDetails>{''.join('<PictureURL>'+esc(u)+'</PictureURL>' for u in N['pics'])}</PictureDetails>"
            f"<SellerProfiles><SellerPaymentProfile><PaymentProfileID>{N['payment']}</PaymentProfileID></SellerPaymentProfile>"
            f"<SellerReturnProfile><ReturnProfileID>{N['ret']}</ReturnProfileID></SellerReturnProfile>"
            + (f"<SellerShippingProfile><ShippingProfileID>{N['ship']}</ShippingProfileID></SellerShippingProfile>" if N.get("ship") else "") + "</SellerProfiles>"
            + (f"<ShippingDetails><ShippingType>Flat</ShippingType><ShippingServiceOptions><ShippingServicePriority>1</ShippingServicePriority><ShippingService>{N['ship_service']}</ShippingService><ShippingServiceCost currencyID=\"EUR\">{N['ship_cost']}</ShippingServiceCost></ShippingServiceOptions></ShippingDetails>" if not N.get("ship") else "") + "</Item>")
    r = call("AddFixedPriceItem" if pubn else "VerifyAddFixedPriceItem", item)
    print("NL Ack", re.findall(r"<Ack>(.*?)</Ack>", r))
    for m in re.finditer(r"<Errors>(.*?)</Errors>", r, re.S):
        b = m.group(1)
        print("NL ERR", re.findall(r"<SeverityCode>(.*?)<", b), re.findall(r"<LongMessage>(.*?)<", b))
    print("NL FEES", [f for f in re.findall(r"<Name>(.*?)</Name><Fee currencyID=\"EUR\">([\d.]+)</Fee>", r) if float(f[1]) > 0])
    print("NL ITEMID", re.findall(r"<ItemID>(\d+)</ItemID>", r))
elif MODE.startswith("refpeek:"):
    r = getitem(MODE[8:])
    g_ = lambda t: (re.findall(rf"<{t}>(.*?)</{t}>", r, re.S) or [""])[0]
    print("RP cat", g_("CategoryID"), "|", g_("CategoryName"))
    print("RP cond", g_("ConditionID"), "disp", g_("DispatchTimeMax"), "loc", g_("Location"), g_("PostalCode"), "dur", g_("ListingDuration"))
    print("RP profiles", re.findall(r"<(?:PaymentProfileID|ReturnProfileID|ShippingProfileID)>(\d+)<", r))
    print("RP ship", re.findall(r"<ShippingService>(.*?)</ShippingService>", r)[:4], re.findall(r"<ShippingServiceCost[^>]*>(.*?)<", r)[:4], g_("ShipToLocations"))
    print("RP specifics", re.findall(r"<NameValueList><Name>(.*?)</Name>(?:<Source>.*?</Source>)?<Value>(.*?)</Value>", r)[:15])
    print("RP title", html.unescape(g_("Title")))
elif MODE.startswith("peek:"):
    for i_ in MODE[5:].split(","):
        r = getitem(i_)
        g_ = lambda t: (re.findall(rf"<{t}>(.*?)</{t}>", r, re.S) or [""])[0]
        print("PK", i_, "|", g_("Site"), "|", g_("ListingStatus"), "|", g_("StartTime"), "|", html.unescape(g_("Title"))[:90], "|", re.findall(r"<Ack>(.*?)<", r))
elif MODE.startswith("textpeek:"):
    r = getitem(MODE[9:])
    if "<Description>" not in r: print("TP ERR", re.findall(r"<Ack>(.*?)<", r), re.findall(r"<LongMessage>(.*?)<", r)[:2], len(r)); raise SystemExit
    d = html.unescape(re.search(r"<Description>(.*?)</Description>", r, re.S).group(1))
    d = re.sub(r"(?is)<(style|script|svg).*?</\\1>", " ", d)
    k = d.find("wi-recommendations-container"); pre = d[:k] if k > 0 else d
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", pre)).strip()
    print("TP len", len(t)); 
    for i in range(0, min(len(t), 6000), 700): print("TP", t[i:i+700])
elif MODE.startswith("catpeek:"):
    r = call("GetItem", f"<ItemID>{MODE[8:]}</ItemID><DetailLevel>ReturnAll</DetailLevel>")
    d = html.unescape(re.search(r"<Description>(.*?)</Description>", r, re.S).group(1))
    i = re.search(r"Visualizza prodotto|View product|Voir le produit|Ver producto", d)
    print("CP len", len(d), "firstcat at", i.start() if i else None)
    import collections as _c
    print("CP HOSTS", dict(_c.Counter(re.findall(r"href=\"https?://([^/\"]+)", d)).most_common(6)), "IMGHOSTS", dict(_c.Counter(re.findall(r"src=\"https?://([^/\"]+)", d)).most_common(4)))
    print("CP nrec", len(re.findall("wi-recommendation-link", d)), "container-start", (re.search("wi-recommendations-container", d) or [0]).start() if re.search("wi-recommendations-container", d) else None)
    if i:
        seg = d[max(0, i.start() - 1500):i.start() + 600]
        print("CP", re.sub(r"\s+", " ", re.sub(r"(href|src)=\"[^\"]*\"", r"\1=\"…\"", seg))[:2100])
elif MODE.startswith("joinall"):
    apply = MODE.startswith("joinall!:")
    _, fp, st, cn = MODE.split(":", 1)[1].split(":"); ids_ = open(fp).read().split()[int(st):int(st) + int(cn)]
    ch = 0
    for iid in ids_:
        r = getitem(iid)
        dm = re.search(r"<Description>(.*?)</Description>", r, re.S)
        if not dm: continue
        d = html.unescape(dm.group(1)); segs = re.split(r"(?is)(<style.*?</style>|<script.*?</script>|<[^>]+>)", d)
        out = []
        for x in segs:
            if x.startswith("<"): out.append(x); continue
            x = re.sub(r"\b((?:19|20)\d{2})\s+[-–]\s+((?:19|20)\d{2})\b", r"\1-\2", x)
            out.append(joinnums(x))
        nd = "".join(out)
        if nd == d: continue
        ch += 1; print("JA", iid, "changed")
        if apply:
            r2 = call("ReviseFixedPriceItem", f"<Item><ItemID>{iid}</ItemID><Description><![CDATA[{nd}]]></Description></Item>")
            print("JAREV", iid, re.findall(r"<Ack>(.*?)</Ack>", r2), [m[:90] for m in re.findall(r"<LongMessage>(.*?)<", r2)[:2]])
    print("JASUM changed", ch)
elif MODE.startswith("revise-intl:"):
    L = LISTING
    eu = ["EuropeanUnion"]   # eBay يقبل منطقة الاتحاد الأوروبي كاملة، لا رموز الدول الفردية
    def opt(prio, price, locs):
        return (f"<InternationalShippingServiceOption><ShippingService>DE_SonstigerVersandInternational</ShippingService>"
                f"<ShippingServiceCost currencyID=\"EUR\">{price}</ShippingServiceCost><ShippingServicePriority>{prio}</ShippingServicePriority>"
                + "".join(f"<ShipToLocation>{c}</ShipToLocation>" for c in locs) + "</InternationalShippingServiceOption>")
    def dhl_opt(prio, price, locs):
        return (f"<InternationalShippingServiceOption><ShippingService>DE_DHLPaketInternational</ShippingService>"
                f"<ShippingServiceCost currencyID=\"EUR\">{price}</ShippingServiceCost><ShippingServicePriority>{prio}</ShippingServicePriority>"
                + "".join(f"<ShipToLocation>{c}</ShipToLocation>" for c in locs) + "</InternationalShippingServiceOption>")
    dom2 = ("<ShippingServiceOptions><ShippingServicePriority>2</ShippingServicePriority><ShippingService>DHL_DE_PAKET_BIS_31_5</ShippingService>"
            "<ShippingServiceCost currencyID=\"EUR\">19.00</ShippingServiceCost></ShippingServiceOptions>") if os.environ.get("DHL") else ""
    body = (f"<Item><ItemID>{MODE.split(':')[1]}</ItemID><ShippingDetails><ShippingType>Flat</ShippingType>"
            f"<ShippingServiceOptions><ShippingServicePriority>1</ShippingServicePriority><ShippingService>{L['shipping_service']}</ShippingService>"
            f"<ShippingServiceCost currencyID=\"EUR\">{L['shipping_cost']}</ShippingServiceCost></ShippingServiceOptions>" + dom2
            + opt(1, "30.00", eu) + opt(2, "70.00", ["GB", "CH"]) + (dhl_opt(3, "35.00", eu + ["GB", "CH"]) if os.environ.get("DHL") else "") + "</ShippingDetails>"
            + "".join(f"<ShipToLocations>{c}</ShipToLocations>" for c in eu + ["GB", "CH"])
            + f"<SellerProfiles><SellerPaymentProfile><PaymentProfileID>{L['payment_profile']}</PaymentProfileID></SellerPaymentProfile>"
            f"<SellerReturnProfile><ReturnProfileID>181010173014</ReturnProfileID></SellerReturnProfile></SellerProfiles></Item>")
    r = call("ReviseFixedPriceItem", body)
    print("REV Ack", re.findall(r"<Ack>(.*?)</Ack>", r))
    for m in re.finditer(r"<Errors>(.*?)</Errors>", r, re.S):
        print("REVERR", re.findall(r"<SeverityCode>(.*?)<", m.group(1)), re.findall(r"<LongMessage>(.*?)<", m.group(1)))
elif MODE == "fix-all":
    # iid: (حقول تُحذف، حقول تُصحَّح، هل نطبّق الشحن الجديد)
    PLAN = {
        "198293427105": ({"Herstellergarantie"}, {"Produkttyp": "Hinterachsgetriebe"}, True),
        "198507066732": ({"OE/OEM Referenznummer(n)"}, {}, True),
        "198293434967": ({"OE/OEM Referenznummer(n)"}, {}, True),
        "198338153384": (set(), {}, True),
        "198617836367": ({"Produktart", "Gewicht"}, {}, False),
        "198100229023": ({"Herstellergarantie", "Anzahl der Einheiten"}, {}, False),
    }
    L = LISTING
    def opt(prio, svc, price, locs):
        return (f"<InternationalShippingServiceOption><ShippingService>{svc}</ShippingService>"
                f"<ShippingServiceCost currencyID=\"EUR\">{price}</ShippingServiceCost><ShippingServicePriority>{prio}</ShippingServicePriority>"
                + "".join(f"<ShipToLocation>{c}</ShipToLocation>" for c in locs) + "</InternationalShippingServiceOption>")
    for iid, (drop, fix, ship) in PLAN.items():
        r = call("GetItem", f"<ItemID>{iid}</ItemID><DetailLevel>ReturnAll</DetailLevel><IncludeItemSpecifics>true</IncludeItemSpecifics>")
        blk = re.search(r"<ItemSpecifics>(.*?)</ItemSpecifics>", r, re.S)
        nvs = []
        for m in re.finditer(r"<NameValueList>(.*?)</NameValueList>", blk.group(1) if blk else "", re.S):
            nm = re.search(r"<Name>(.*?)</Name>", m.group(1)).group(1)
            vals = re.findall(r"<Value>(.*?)</Value>", m.group(1))
            if nm in drop:
                continue
            if nm in fix:
                vals = [fix[nm]]
            nvs.append(f"<NameValueList><Name>{nm}</Name>" + "".join(f"<Value>{v}</Value>" for v in vals) + "</NameValueList>")
        pay = re.findall(r"<PaymentProfileID>(\d+)<", r)[:1]; ret = re.findall(r"<ReturnProfileID>(\d+)<", r)[:1]
        prof = ("<SellerProfiles>" + (f"<SellerPaymentProfile><PaymentProfileID>{pay[0]}</PaymentProfileID></SellerPaymentProfile>" if pay else "")
                + (f"<SellerReturnProfile><ReturnProfileID>{ret[0]}</ReturnProfileID></SellerReturnProfile>" if ret else "") + "</SellerProfiles>")
        body = f"<Item><ItemID>{iid}</ItemID><ItemSpecifics>{''.join(nvs)}</ItemSpecifics>"
        if ship:
            body += ("<ShippingDetails><ShippingType>Flat</ShippingType>"
                     "<ShippingServiceOptions><ShippingServicePriority>1</ShippingServicePriority><ShippingService>DE_GLSPaket</ShippingService><ShippingServiceCost currencyID=\"EUR\">10.00</ShippingServiceCost></ShippingServiceOptions>"
                     "<ShippingServiceOptions><ShippingServicePriority>2</ShippingServicePriority><ShippingService>DHL_DE_PAKET_BIS_31_5</ShippingService><ShippingServiceCost currencyID=\"EUR\">19.00</ShippingServiceCost></ShippingServiceOptions>"
                     + opt(1, "DE_SonstigerVersandInternational", "30.00", ["EuropeanUnion"]) + opt(2, "DE_SonstigerVersandInternational", "70.00", ["GB", "CH"])
                     + opt(3, "DE_DHLPaketInternational", "35.00", ["EuropeanUnion", "GB", "CH"]) + "</ShippingDetails>"
                     "<ShipToLocations>EuropeanUnion</ShipToLocations><ShipToLocations>GB</ShipToLocations><ShipToLocations>CH</ShipToLocations>")
        body += (prof if ship else "") + "</Item>"
        rr = call("ReviseFixedPriceItem", body)
        errs = [(m.group(1) and re.findall(r"<SeverityCode>(.*?)<", m.group(1)), re.findall(r"<LongMessage>(.*?)<", m.group(1))) for m in re.finditer(r"<Errors>(.*?)</Errors>", rr, re.S)]
        print("FX", iid, "Ack", re.findall(r"<Ack>(.*?)</Ack>", rr), "specs", len(nvs), "ship", ship)
        for sev, msg in errs:
            if sev and sev[0] == "Error":
                print("FXERR", iid, msg)
elif MODE == "audit":
    for iid in "198100229023 198507066732 198293427105 198293434967 198617836367 198338153384".split():
        r = call("GetItem", f"<ItemID>{iid}</ItemID><DetailLevel>ReturnAll</DetailLevel><IncludeItemSpecifics>true</IncludeItemSpecifics>")
        f = lambda t, n=3: re.findall(r"<%s[^>]*>([^<]*)<" % t, r)[:n]
        print("AU", iid, "Q", f("Quantity", 1), "COND", f("ConditionDisplayName", 1), "LOC", f("Location", 1), f("PostalCode", 1), "PIC", len(re.findall("<PictureURL>", r)))
        print("AU  SHIP", f("ShippingService", 6), f("ShippingServiceCost", 6), "TO", f("ShipToLocations", 12), "RET", f("ReturnsAcceptedOption", 1), f("InternationalReturnsAcceptedOption", 1), "DISP", f("DispatchTimeMax", 1))
        sp = re.findall(r"<Name>([^<]*)</Name><Value>([^<]*)</Value>", r)[:10]
        print("AU  SPEC", sp)
        print("AU  PROF", f("ShippingProfileName", 1), f("ReturnProfileName", 1), "WARN", [m[:90] for m in re.findall(r"<LongMessage>(.*?)<", r)[:2]])
elif MODE == "mylist":
    r = call("GetMyeBaySelling", "<ActiveList><Include>true</Include><Pagination><EntriesPerPage>200</EntriesPerPage><PageNumber>1</PageNumber></Pagination></ActiveList>")
    print("ML Ack", re.findall(r"<Ack>(.*?)</Ack>", r), "total", re.findall(r"<TotalNumberOfEntries>(\d+)<", r))
    for m in re.finditer(r"<Item>(.*?)</Item>", r, re.S):
        b = m.group(1)
        print("ML", re.findall(r"<ItemID>(\d+)<", b), re.findall(r"<Title>(.*?)</Title>", b)[:1], re.findall(r"<CurrentPrice[^>]*>(.*?)<", b)[:1])
elif MODE == "cbt":
    r = call("GetUserPreferences", "<ShowCrossBorderTradePreference>true</ShowCrossBorderTradePreference>")
    print("CBT", re.findall(r"<Ack>(.*?)</Ack>", r), re.findall(r"<CrossBorderTradePreference>(.*?)</CrossBorderTradePreference>", r, re.S), re.findall(r"<LongMessage>(.*?)<", r)[:2])
    print("CBT2", re.findall(r"<(CrossBorder\w*|Site\w*)>([^<]*)<", r)[:12])
    r2 = call("GetUser", "<DetailLevel>ReturnAll</DetailLevel>")
    print("SELLER", re.findall(r"<(RegistrationSite|SellerBusinessType|FeedbackScore|Site|PositiveFeedbackPercent|SellerPaymentMethod|eBayGoodStanding|UserSubscription|Status|StoreOwner|BusinessRole|SellerInfo)>([^<]*)<", r2)[:15])
elif MODE == "intl":
    r = call("GeteBayDetails", "<DetailName>ShippingServiceDetails</DetailName>")
    for m in re.finditer(r"<ShippingServiceDetails>(.*?)</ShippingServiceDetails>", r, re.S):
        b = m.group(1)
        if "<InternationalService>true" in b and re.search(r"GLS|Sonstig|Other|Express|Spedition", b):
            print("INTL", re.findall(r"<ShippingService>(.*?)<", b), re.findall(r"<ValidForSellingFlow>(.*?)<", b), re.findall(r"<Description>(.*?)<", b))
elif MODE.startswith("check:"):
    r = call("GetItem", f"<ItemID>{MODE[6:]}</ItemID><DetailLevel>ReturnAll</DetailLevel>")
    print("CK", re.findall(r"<Ack>(.*?)</Ack>", r), re.findall(r"<ListingStatus>(.*?)<", r), re.findall(r"<ViewItemURL>(.*?)<", r))
    print("CKSHIP", re.findall(r"<ShippingService>(.*?)<", r), re.findall(r"<ShippingServiceCost[^>]*>(.*?)<", r))
    print("CKTO", re.findall(r"<ShipToLocations>(.*?)<", r))
    print("CKRET", re.findall(r"<ReturnsAcceptedOption>(.*?)<", r), re.findall(r"<InternationalReturnsAcceptedOption>(.*?)<", r))
    print("CKPIC", [u[:70] for u in re.findall(r"<(?:eBayPictureURL|PictureURL|ExternalPictureURL)>(.*?)<", r)])
elif MODE.startswith("scan:"):
    import html as _h
    for iid in MODE[5:].split(","):
        r = call("GetItem", f"<ItemID>{iid}</ItemID><DetailLevel>ReturnAll</DetailLevel>")
        title = (re.search(r"<Title>(.*?)</Title>", r, re.S) or [0, ""])[1]
        d = (re.search(r"<Description>(.*?)</Description>", r, re.S) or [0, ""])[1]
        d = _h.unescape(d)
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", d))
        pat = r"(https?://\S+|www\.\S+|\S+@\S+\.\S+|\+?\d[\d /().-]{7,}\d|whats\s*app|telegram|facebook|instagram|\bkontakt\w*|\btel\b|\btelefon\w*|\bmobil\w*|\bhandy\b|\bemail\b|e-mail|\bcontact\w*|\bllam\w+|\bappel\w*)"
        hits = [(m.group(0), txt[max(0, m.start() - 50):m.end() + 50]) for m in re.finditer(pat, txt, re.I)]
        print("SC", iid, "|", title, "| desclen", len(d), "| hits", len(hits))
        for h, ctx in hits[:12]:
            print("   HIT", repr(h[:60]), "<<", ctx)
        print("   TXT", txt[:700])
        print("   SPEC", re.findall(r"<Name>(.*?)</Name><Value>(.*?)</Value>", r)[:20])
        print("   SKU", re.findall(r"<SKU>(.*?)<", r), "CUSTOMLABEL")
elif MODE.startswith("fixdesc"):
    import html as _h
    apply = MODE.startswith("fixdesc!:")
    def clean(d):
        d = re.sub(r"Bevor\s+Sie\s+[Kk]aufen\s+anrufen\s+unter(?:&nbsp;|\s)*", "", d)
        d = re.sub(r"\s*data-numbertocall=\"[^\"]*\"", "", d)
        d = re.sub(r"\+49[ \d\-]{8,}\d", "", d)
        d = re.sub(r"\bTel:(?:&nbsp;|\s)*(?=(?:<[^>]*>|\s|&nbsp;)*Falls)", "", d)
        d = re.sub(r"(?:\b(?:Tel|Telefon|Anrufen|anrufen|phone|chiama|llama|llame|appelez|Handy|Mobil)\.?\s*:?\s*)?0171[\s/.-]?27[\s.-]?11[\s.-]?696", "", d)
        d = re.sub(r"Terminabsprache per Telefon oder E-?[Mm]ail", "Terminabsprache per eBay-Nachricht", d)
        d = re.sub(r"Wir\s+akzeptieren\s+Überweisung,\s*PayPal\s+oder\s+Barzahlung\s+bei\s+Abholung", "Die Zahlung erfolgt über die eBay-Zahlungsabwicklung (bei Abholung auch Barzahlung)", d)
        d = re.sub(r"\+(?=\d{9,})", "", d)
        return d
    for iid in MODE.split(":", 1)[1].split(","):
        r = call("GetItem", f"<ItemID>{iid}</ItemID><DetailLevel>ReturnAll</DetailLevel>")
        m = re.search(r"<Description>(.*?)</Description>", r, re.S)
        if not m:
            print("FD", iid, "NO DESCRIPTION", re.findall(r"<ShortMessage>(.*?)<", r)); continue
        old = _h.unescape(m.group(1))
        if old.startswith("<![CDATA["):
            old = old[9:-3] if old.endswith("]]>") else old
        new = clean(old)
        diffs = [(a, b) for a, b in zip(re.split(r"(?<=[.!?>])\s", old), re.split(r"(?<=[.!?>])\s", new)) if a != b]
        print("FD", iid, "changed", old != new, "len", len(old), "->", len(new), "tags", len(re.findall(r"<", old)), "->", len(re.findall(r"<", new)), "phone_left", len(re.findall(r"\+49\d|\+49 ?\d", new)))
        for a, b in diffs[:4]:
            print("   -", re.sub(r"<[^>]+>", " ", a)[:180]); print("   +", re.sub(r"<[^>]+>", " ", b)[:180])
        if apply and old != new:
            assert "]]>" not in new
            rr = call("ReviseFixedPriceItem", f"<Item><ItemID>{iid}</ItemID><Description><![CDATA[{new}]]></Description></Item>")
            print("FDREV", iid, re.findall(r"<Ack>(.*?)</Ack>", rr), [x[:200] for x in re.findall(r"<LongMessage>(.*?)</LongMessage>", rr)][:3])
elif MODE.startswith("sample:"):
    import html as _h
    iid = MODE[7:]
    r = call("GetItem", f"<ItemID>{iid}</ItemID><DetailLevel>ReturnAll</DetailLevel><IncludeItemSpecifics>true</IncludeItemSpecifics>")
    g = lambda t: (re.search(rf"<{t}>(.*?)</{t}>", r, re.S) or [0, ""])[1]
    print("SM TITLE", _h.unescape(g("Title")))
    print("SM COND", g("ConditionDisplayName"), "| price", g("CurrentPrice"), "| qty", g("Quantity"), "| cat", g("CategoryName"))
    print("SM SPECS", [(_h.unescape(x), _h.unescape(y)) for x, y in re.findall(r"<NameValueList><Name>([^<]{1,60})</Name><Value>([^<]{1,80})</Value>", r)][:25])
    print("SM SHIP", re.findall(r"<ShippingService>(.*?)<", r), re.findall(r"<ShippingServiceCost[^>]*>(.*?)<", r))
    d = _h.unescape(g("Description"))
    d = re.sub(r"(?is)<(style|script).*?</\1>", " ", d)
    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", d))
    print("SM DESC", txt[:3500])
elif MODE == "shipsvc":
    r = call("GeteBayDetails", "<DetailName>ShippingServiceDetails</DetailName>")
    for blk in re.findall(r"<ShippingServiceDetails>(.*?)</ShippingServiceDetails>", r, re.S):
        g = lambda t: (re.search(rf"<{t}>(.*?)</{t}>", blk, re.S) or [0, ""])[1]
        if g("InternationalService") == "true" or re.search(r"GLS|UPS", g("ShippingService") + g("Description"), re.I):
            print("SV", g("ShippingService"), "|", g("Description"), "| intl", g("InternationalService"), "| valid", g("ValidForSellingFlow"), "| carrier", g("ShippingCarrier"), "| cat", g("ShippingCategory"))
elif MODE.startswith("shipswap"):
    apply = MODE.startswith("shipswap!:")
    DOM = {"DE_DHLPaket": "DE_GLSPaket", "DHL_DE_PAKET_BIS_31_5": "DE_GLSPaket", "DE_DHLPaket2": "DE_GLSPaket", "DE_DHLPaketBis31_5": "DE_GLSPaket"}
    INTL = {"DE_DHLPaketInternational": "DE_PaketInternational", "DE_HermesPaketInternational": "DE_PaketInternational", "DE_DHLPackchenInternational": "DE_PaketInternational"}
    def tag(b, t): 
        m_ = re.search(rf"<{t}[^>]*>(.*?)</{t}>", b, re.S); return m_.group(1) if m_ else ""
    _arg = MODE.split(":", 1)[1]
    if _arg.startswith("file:"):
        _, _path, _st, _cnt = _arg.split(":")
        _ids = [l.strip() for l in open(_path) if l.strip()][int(_st):int(_st) + int(_cnt)]
    else:
        _ids = _arg.split(",")
    for iid in _ids:
        r = call("GetItem", f"<ItemID>{iid}</ItemID><DetailLevel>ReturnAll</DetailLevel>")
        sd = (re.search(r"<ShippingDetails>(.*?)</ShippingDetails>", r, re.S) or [0, ""])[1]
        dom = re.findall(r"<ShippingServiceOptions>(.*?)</ShippingServiceOptions>", sd, re.S)
        intl = re.findall(r"<InternationalShippingServiceOption>(.*?)</InternationalShippingServiceOption>", sd, re.S)
        excl = re.findall(r"<ExcludeShipToLocation>(.*?)</ExcludeShipToLocation>", sd)
        def _f(x):
            try: return float(x)
            except Exception: return 9999.0
        real = [b for b in dom if tag(b, "ShippingService") != "DE_Pickup"]
        d_costs = [_f(tag(b, "ShippingServiceCost")) for b in real]
        i_costs = [_f(tag(b, "ShippingServiceCost")) for b in intl]
        d_svcs = [tag(b, "ShippingService") for b in real]
        i_svcs = [tag(b, "ShippingService") for b in intl]
        if (not real or any(sv not in DOM for sv in d_svcs) or max(d_costs) > 20 or any(sv not in INTL for sv in i_svcs)
                or (i_costs and max(i_costs) > 60) or "<Site>Germany</Site>" not in r):
            print("SW", iid, "SKIP (not standard shipping)", d_svcs, d_costs, i_svcs, i_costs); continue
        out, changed = "<ShippingType>Flat</ShippingType>", False
        for i, b in enumerate(dom, 1):
            svc = tag(b, "ShippingService"); new_svc = DOM.get(svc, svc); changed |= new_svc != svc
            out += f"<ShippingServiceOptions><ShippingServicePriority>{i}</ShippingServicePriority><ShippingService>{new_svc}</ShippingService>"
            if tag(b, "ShippingServiceCost"): out += f'<ShippingServiceCost currencyID="EUR">{tag(b, "ShippingServiceCost")}</ShippingServiceCost>'
            if tag(b, "ShippingServiceAdditionalCost"): out += f'<ShippingServiceAdditionalCost currencyID="EUR">{tag(b, "ShippingServiceAdditionalCost")}</ShippingServiceAdditionalCost>'
            if tag(b, "FreeShipping") == "true": out += "<FreeShipping>true</FreeShipping>"
            out += "</ShippingServiceOptions>"
        for i, b in enumerate(intl, 1):
            svc = tag(b, "ShippingService"); new_svc = INTL.get(svc, svc) or svc; changed |= new_svc != svc
            out += f"<InternationalShippingServiceOption><ShippingServicePriority>{i}</ShippingServicePriority><ShippingService>{new_svc}</ShippingService>"
            if tag(b, "ShippingServiceCost"): out += f'<ShippingServiceCost currencyID="EUR">{tag(b, "ShippingServiceCost")}</ShippingServiceCost>'
            if tag(b, "ShippingServiceAdditionalCost"): out += f'<ShippingServiceAdditionalCost currencyID="EUR">{tag(b, "ShippingServiceAdditionalCost")}</ShippingServiceAdditionalCost>'
            out += "".join(f"<ShipToLocation>{l}</ShipToLocation>" for l in re.findall(r"<ShipToLocation>(.*?)</ShipToLocation>", b)) + "</InternationalShippingServiceOption>"
        out += "".join(f"<ExcludeShipToLocation>{l}</ExcludeShipToLocation>" for l in excl)
        print("SW", iid, "changed", changed, "| old", re.findall(r"<ShippingService>(.*?)<", sd), re.findall(r"<ShippingServiceCost[^>]*>(.*?)<", sd), "| excl", len(excl))
        print("   NEW", out[:700])
        if apply and changed:
            rr = call("ReviseFixedPriceItem", f"<Item><ItemID>{iid}</ItemID><ShippingDetails>{out}</ShippingDetails></Item>")
            print("SWREV", iid, re.findall(r"<Ack>(.*?)</Ack>", rr), [x[:220] for x in re.findall(r"<LongMessage>(.*?)</LongMessage>", rr)][:3])
else:
    main()
