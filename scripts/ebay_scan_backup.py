#!/usr/bin/env python3
"""يفحص النسخة الاحتياطية (قراءة فقط) بحثاً عن نصوص قد يحجبها eBay كـ«معلومات اتصال»."""
import glob, gzip, re, html, csv, collections
PH = re.compile(r"\+\s?\d[\d ]{7,}\d")            # +33326770743
URL = re.compile(r"(https?://\S+|www\.\S+)", re.I)
MAIL = re.compile(r"\S+@\S+\.\S+")
WORDS = re.compile(r"whats\s*app|telegram|facebook|instagram|\bkontakt\w*|\btelefon\w*|\bhandy\b", re.I)
rows, n, cnt = [], 0, collections.Counter()
for f in sorted(glob.glob("backup/page_*.xml.gz")):
    x = gzip.open(f, "rt", encoding="utf8").read()
    for it in re.findall(r"<Item>(.*?)</Item>", x, re.S):
        n += 1
        g = lambda t: (re.search(rf"<{t}>(.*?)</{t}>", it, re.S) or [0, ""])[1]
        d = html.unescape(g("Description"))
        d = re.sub(r"(?is)<(style|script).*?</\1>", " ", d)
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", d))
        title = html.unescape(g("Title"))
        found = {}
        for name, rx in (("PLUS_NUM", PH), ("URL", URL), ("MAIL", MAIL), ("WORD", WORDS)):
            m = [mm.group(0)[:40] for mm in rx.finditer(txt + " " + title)]
            if name == "WORD":  # تجاهل عبارة الترجمة الآلية الخاصة بـ eBay
                m = [w for w in m if not re.search(r"contacto|contact", w, re.I)]
            if name == "PLUS_NUM":
                for w in m:
                    k = "PHONE_SPACED" if " " in w.strip() else "PLUS_PARTNO"
                    found.setdefault(k, []).append(w); 
                for k in list(found):
                    if k in ("PHONE_SPACED", "PLUS_PARTNO"): cnt[k] += 1
                continue
            if m:
                found[name] = m[:3]; cnt[name] += 1
        if found:
            rows.append([g("ItemID"), title[:70], ";".join(f"{k}={'|'.join(v)}" for k, v in found.items())])
pn = [r[0] for r in rows if "PLUS_PARTNO" in r[2] and "PHONE_SPACED" not in r[2]]
ph = [r[0] for r in rows if "PHONE_SPACED" in r[2]]
print("PN_IDS", ",".join(pn)); print("PH_IDS", ",".join(ph))
print("SCANNED", n, "FLAGGED", len(rows), dict(cnt))
for r in rows[:25]:
    print("FL", r[0], "|", r[1], "|", r[2])
import os; os.makedirs("scan", exist_ok=True)
with open("scan/flagged.csv", "w", newline="", encoding="utf8") as c:
    w = csv.writer(c); w.writerow(["ItemID", "Title", "Hits"]); w.writerows(rows)
