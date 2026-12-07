#!/usr/bin/env python3
"""نشر/فحص إعلان eBay عبر Trading API (حساب akaarr). الوضع الافتراضي: verify فقط (لا ينشر)."""
import os, re, sys, json, glob, urllib.request, uuid
TOK, APP, CERT = os.environ["EBAY_USER_TOKEN"], os.environ["EBAY_CLIENT_ID"], os.environ["EBAY_CLIENT_SECRET"]
MODE = os.environ.get("MODE", "verify")
LISTING = json.load(open("data/ebay_listing.json", encoding="utf8"))

def hdr(call):
    return {"X-EBAY-API-COMPATIBILITY-LEVEL": "1193", "X-EBAY-API-CALL-NAME": call, "X-EBAY-API-SITEID": "77",
            "X-EBAY-API-APP-NAME": APP, "X-EBAY-API-DEV-NAME": "dev", "X-EBAY-API-CERT-NAME": CERT}

def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def call(name, body):
    xml = (f'<?xml version="1.0" encoding="utf-8"?><{name}Request xmlns="urn:ebay:apis:eBLBaseComponents">'
           f'<RequesterCredentials><eBayAuthToken>{TOK}</eBayAuthToken></RequesterCredentials>{body}</{name}Request>')
    h = hdr(name); h["Content-Type"] = "text/xml"
    return urllib.request.urlopen(urllib.request.Request("https://api.ebay.com/ws/api.dll", data=xml.encode(), headers=h), timeout=90).read().decode("utf8", "ignore")

def upload(path):
    b = uuid.uuid4().hex
    xml = (f'<?xml version="1.0" encoding="utf-8"?><UploadSiteHostedPicturesRequest xmlns="urn:ebay:apis:eBLBaseComponents">'
           f'<RequesterCredentials><eBayAuthToken>{TOK}</eBayAuthToken></RequesterCredentials><PictureSet>Supersize</PictureSet></UploadSiteHostedPicturesRequest>')
    data = (f"--{b}\r\nContent-Disposition: form-data; name=\"XML Payload\"\r\nContent-Type: text/xml;charset=utf-8\r\n\r\n{xml}\r\n"
            f"--{b}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"p.jpg\"\r\nContent-Type: application/octet-stream\r\n"
            f"Content-Transfer-Encoding: binary\r\n\r\n").encode() + open(path, "rb").read() + f"\r\n--{b}--\r\n".encode()
    h = hdr("UploadSiteHostedPictures"); h["Content-Type"] = "multipart/form-data; boundary=" + b
    r = urllib.request.urlopen(urllib.request.Request("https://api.ebay.com/ws/api.dll", data=data, headers=h), timeout=120).read().decode("utf8", "ignore")
    m = re.search(r"<FullURL>(.*?)</FullURL>", r)
    if not m:
        print("upload failed", re.findall(r"<(?:ShortMessage|LongMessage)>(.*?)<", r)[:3]); sys.exit(1)
    return m.group(1).replace("&amp;", "&")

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
            f"<ReturnPolicy><ReturnsAcceptedOption>ReturnsAccepted</ReturnsAcceptedOption><ReturnsWithinOption>{L['returns']}</ReturnsWithinOption>"
            f"<ShippingCostPaidByOption>Buyer</ShippingCostPaidByOption></ReturnPolicy></Item>")
    name = "AddFixedPriceItem" if MODE == "publish" else "VerifyAddFixedPriceItem"
    r = call(name, item)
    print("MODE", MODE, "Ack", re.findall(r"<Ack>(.*?)</Ack>", r))
    for m in re.finditer(r"<Errors>(.*?)</Errors>", r, re.S):
        b = m.group(1)
        print("ERR", re.findall(r"<SeverityCode>(.*?)<", b), re.findall(r"<LongMessage>(.*?)<", b))
    fees = re.findall(r"<Name>(.*?)</Name><Fee currencyID=\"EUR\">([\d.]+)</Fee>", r)
    print("FEES", [f for f in fees if float(f[1]) > 0])
    print("ITEMID", re.findall(r"<ItemID>(\d+)</ItemID>", r))

main()
