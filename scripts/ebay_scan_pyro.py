#!/usr/bin/env python3
"""قراءة فقط: عروض بها أجزاء بيروتقنية (Airbag/Gurtstraffer) حسب العنوان."""
import glob, gzip, re, html, collections
RX = re.compile(r"gurtstraff|gurtstram|gurtspann|airbag|air\s*bag|gasgenerator|gas\s*generator|tenditore|pretension|prétension|pretensor|tensor\s+de\s+cintur|tensor\s+cintur|cintura\s+\w*\s*tenditore|generatore|clock\s*spring|wickelfeder|schleifring", re.I)
n = 0; hits = []; bysite = collections.Counter(); kw = collections.Counter()
for f in sorted(glob.glob("backup/page_*.xml.gz")):
    x = gzip.open(f, "rt", encoding="utf8").read()
    for it in re.findall(r"<Item>(.*?)</Item>", x, re.S):
        n += 1
        g = lambda t: (re.search(rf"<{t}>(.*?)</{t}>", it, re.S) or [0, ""])[1]
        t = html.unescape(g("Title"))
        m = RX.search(t)
        if m:
            hits.append((g("ItemID"), g("Site"), t[:80])); bysite[g("Site")] += 1; kw[m.group(0).lower()] += 1
print("SCANNED", n, "HITS", len(hits), "BY_SITE", dict(bysite))
print("KW", dict(kw.most_common(20)))
for h in hits[:25]: print("EX", *h)
for i in range(0, len(hits), 400): print("PYROIDS", ",".join(h[0] for h in hits[i:i + 400]))
