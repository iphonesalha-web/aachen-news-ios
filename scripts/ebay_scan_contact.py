#!/usr/bin/env python3
"""قراءة فقط: عبارات «هاتف أو بريد» المترجمة في كل اللغات + كتالوج منتجات داخل الوصف."""
import glob, gzip, re, html, collections
PH = re.compile(r"(?:telefono|tel[eé]fono|t[eé]l[eé]phone|phone|telephone|telefon|tel\.?)\s*(?:,|/|o|ou|or|oder|y|e|and|und|&)\s*(?:e-?mail|correo\w*|courriel|mail|email|posta)", re.I)
CAT = re.compile(r"visualizza prodotto|voir le produit|ver producto|view product|produkt ansehen", re.I)
n = 0; cnt = collections.Counter(); site = collections.defaultdict(collections.Counter); ids = collections.defaultdict(list); ex = {}
for f in sorted(glob.glob("backup/page_*.xml.gz")):
    x = gzip.open(f, "rt", encoding="utf8").read()
    for it in re.findall(r"<Item>(.*?)</Item>", x, re.S):
        n += 1
        g = lambda t: (re.search(rf"<{t}>(.*?)</{t}>", it, re.S) or [0, ""])[1]
        d = html.unescape(g("Description")); d = re.sub(r"<[^>]+>", " ", d); d = re.sub(r"\s+", " ", d)
        for name, rx in (("PH", PH), ("CAT", CAT)):
            m = rx.search(d)
            if m:
                cnt[name] += 1; site[name][g("Site")] += 1; ids[name].append(g("ItemID"))
                ex.setdefault((name, g("Site")), d[max(0, m.start() - 50):m.end() + 40])
print("SCANNED", n, dict(cnt))
for k, v in site.items(): print("SITE", k, dict(v))
for k, v in ex.items(): print("EX", k, "<<", v)
for k in ids:
    for i in range(0, len(ids[k]), 400): print("CIDS", k, ",".join(ids[k][i:i + 400]))
