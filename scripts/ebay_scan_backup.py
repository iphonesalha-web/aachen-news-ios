#!/usr/bin/env python3
"""فحص معمّق (قراءة فقط) للنسخة الاحتياطية بحثاً عن أي نص قد يعدّه eBay «تعاملاً خارج eBay»."""
import glob, gzip, re, html, csv, collections, os
CTX = r"(?:tel(?:efon)?|fax|mobil(?:e|funk)?|handy|whats\s*app|phone|rufnummer|anruf\w*|telefono|tel[eé]fono|t[eé]l[eé]phone|llam\w+|appel\w*|chiam\w*)"
RULES = {
 "PHONE_INTL":   re.compile(r"(?<![\w+])\+\s?\d{2}[\s/().-]*\d[\d\s/().-]{6,}\d"),
 "PHONE_CTX":    re.compile(CTX + r"\W{0,6}[+(]?\d[\d\s/().-]{5,}", re.I),
 "PHONE_0":      re.compile(r"(?<![\w.,])(?:0049|0\d{2,5})[\s/-]\d{3,}[\s\d/-]{2,}"),
 "EMAIL":        re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
 "URL":          re.compile(r"https?://\S+|www\.\S+", re.I),
 "DOMAIN":       re.compile(r"\b[\w-]{3,}\.(?:de|com|net|eu|fr|it|es|org|shop)\b(?!/)", re.I),
 "SOCIAL":       re.compile(r"whats\s*app|telegram|facebook|instagram|skype|\bsignal\b|\btiktok\b", re.I),
 "PAYMENT":      re.compile(r"\biban\b|\bDE\d{2}\s?\d{4}\s?\d{4}|paypal\.me|vorkasse|überweisung|barzahlung|bank\w*verbindung", re.I),
 "ADDRESS":      re.compile(r"\b\d{5}\s+[A-ZÄÖÜ][a-zäöüß]{3,}|\b[A-ZÄÖÜ][a-zäöüß]+(?:straße|str\.)\s*\d+", re.I),
 "OFF_EBAY":     re.compile(r"außerhalb von ebay|direkt(?:kauf| kaufen)|ohne ebay|privat\w* verkauf", re.I),
}
IGNORE = re.compile(r"ebay\.|ebayimg|ebaystatic|ebay-kleinanzeigen|\.jpg|\.png|\.gif|\.css|\.js\b|\.woff", re.I)
rows, n, cnt, ex, site_cnt = [], 0, collections.Counter(), collections.defaultdict(list), collections.Counter()
ids = collections.defaultdict(list); ids_de = collections.defaultdict(list)
for f in sorted(glob.glob("backup/page_*.xml.gz")):
    x = gzip.open(f, "rt", encoding="utf8").read()
    for it in re.findall(r"<Item>(.*?)</Item>", x, re.S):
        n += 1
        g = lambda t: (re.search(rf"<{t}>(.*?)</{t}>", it, re.S) or [0, ""])[1]
        d = html.unescape(g("Description"))
        d = re.sub(r"(?is)<(style|script).*?</\1>", " ", d)
        d = re.sub(r'(?is)<(?:a|img|link)\b[^>]*>', " ", d)           # لا نفحص خصائص الوسوم (روابط eBay الداخلية)
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", d))
        title = html.unescape(g("Title"))
        site = g("Site")
        found = {}
        for name, rx in RULES.items():
            for src, t in (("D", txt), ("T", title)):
                for m in rx.finditer(t):
                    s = m.group(0)
                    if name in ("URL", "DOMAIN") and IGNORE.search(s): continue
                    if name == "PHONE_0" and re.fullmatch(r"[\d\s/-]*", s) and len(re.sub(r"\D", "", s)) < 8: continue
                    found.setdefault(name + ":" + src, []).append((s[:50], t[max(0, m.start() - 40):m.end() + 40]))
        if found:
            iid = g("ItemID"); site_cnt[site] += 1
            for k, v in found.items():
                cnt[k] += 1; ids[k].append(iid)
                if site in ('Germany', 'Austria', 'Switzerland'): ids_de[k].append(iid)
                if len(ex[k]) < 6: ex[k].append((iid, site, v[0][0], v[0][1]))
            rows.append([iid, site, title[:70], ";".join(f"{k}={'|'.join(a for a, _ in v[:2])}" for k, v in found.items())])
print("SCANNED", n, "FLAGGED", len(rows), "BY_SITE", dict(site_cnt))
for k, c in cnt.most_common():
    print("CAT", k, c)
    for e in ex[k]: print("   EX", e[0], e[1], repr(e[2]), "<<", e[3])
os.makedirs("scan", exist_ok=True)
with open("scan/flagged.csv", "w", newline="", encoding="utf8") as c:
    w = csv.writer(c); w.writerow(["ItemID", "Site", "Title", "Hits"]); w.writerows(rows)
for k in ("PHONE_INTL:D", "PHONE_CTX:D", "PHONE_0:D", "EMAIL:D", "URL:D", "SOCIAL:D", "PAYMENT:D", "ADDRESS:D", "OFF_EBAY:D"):
    print("IDS", k, ",".join(ids[k][:400]))

print("IDSDE PAYMENT:D", ",".join(ids_de["PAYMENT:D"]))
print("COUNT_DE_PAYMENT", len(ids_de["PAYMENT:D"]))

# ---- إحصاء الشحن لعروض موقع ألمانيا ----
import json
stat, elig = collections.Counter(), []
for f in sorted(glob.glob("backup/page_*.xml.gz")):
    x = gzip.open(f, "rt", encoding="utf8").read()
    for it in re.findall(r"<Item>(.*?)</Item>", x, re.S):
        if "<Site>Germany</Site>" not in it: continue
        sd = (re.search(r"<ShippingDetails>(.*?)</ShippingDetails>", it, re.S) or [0, ""])[1]
        dom = re.findall(r"<ShippingServiceOptions>(.*?)</ShippingServiceOptions>", sd, re.S)
        intl = re.findall(r"<InternationalShippingServiceOption>(.*?)</InternationalShippingServiceOption>", sd, re.S)
        t = lambda b, k: (re.search(rf"<{k}[^>]*>(.*?)</{k}>", b, re.S) or [0, ""])[1]
        dk = tuple((t(b, "ShippingService"), t(b, "ShippingServiceCost")) for b in dom)
        ik = tuple((t(b, "ShippingService"), t(b, "ShippingServiceCost")) for b in intl)
        stat[(dk, ik)] += 1
        real = [(sv, c) for sv, c in dk if sv != "DE_Pickup"]
        ok = real and all(sv in ("DE_DHLPaket", "DHL_DE_PAKET_BIS_31_5", "DE_DHLPaket2", "DE_DHLPaketBis31_5") and float(c or 9999) <= 20 for sv, c in real) and all(sv in ("DE_DHLPaketInternational", "DE_HermesPaketInternational", "DE_DHLPackchenInternational") and float(c or 9999) <= 60 for sv, c in ik)
        if ok: elig.append(re.search(r"<ItemID>(\d+)</ItemID>", it).group(1))
print("DE_SITE_ITEMS", sum(stat.values()), "ELIGIBLE", len(elig))
for k, c in stat.most_common(12): print("SHIPSTAT", c, k)
os.makedirs("scan", exist_ok=True)
open("scan/ship_ids.txt", "w").write("\n".join(elig))

for i in range(0, len(elig), 400): print("SHIPIDS", ",".join(elig[i:i + 400]))
