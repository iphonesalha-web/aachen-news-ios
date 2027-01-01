#!/usr/bin/env python3
"""تنبيه عند نزول قطعة جديدة مطلوبة (مثلاً BMW X1 E84 Hinterachsträger) بسعر مناسب.
المصادر: Kleinanzeigen (قراءة مباشرة) + eBay (إن وُجدت مفاتيح eBay في الأسرار)."""
import os, re, json, html, time, base64, urllib.request, urllib.parse

TOKEN = os.environ.get("TG_BOT_TOKEN", "")
CHAT = os.environ.get("TG_CHAT_ID", "")
EBAY_ID = os.environ.get("EBAY_CLIENT_ID", "")
EBAY_SECRET = os.environ.get("EBAY_CLIENT_SECRET", "")
SERPER = os.environ.get("SERPER_KEY", "").strip()
FORCE_SHOP = os.environ.get("FORCE_SHOP", "") == "1"
STATE = "data/parts_state.json"
WATCHES_FILE = "data/parts_watches.json"
OFFSET_FILE = "data/parts_offset.json"
STATUS_FILE = "data/parts_status.json"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
      "Accept-Language": "de-DE,de;q=0.9"}

# ===== إعدادات القطع المراقَبة (عدّل هنا) =====
WATCHES = [
    {
        "name": "BMW X1 E84 — Hinterachsträger",
        "queries": ["bmw x1 e84 hinterachsträger", "bmw x1 e84 achsträger hinten", "bmw x1 e84 hilfsrahmen hinterachse"],
        "must": [r"e84", r"achsträger|achstraeger|achsträg|hilfsrahmen|achskörper|achsrahmen|achsbock|cradle|subframe"],
        "exclude": r"\\bsuche\\b|gesucht|vorderachs|vorne|\\bvorn\\b|front|e90|e46|e87|achsschenkel|zugstrebe|differen[zt]ial|getriebe|querlenker|längslenker|lenker|radträger|radlager|spurstange|traggelenk|federbein|stoßdämpfer|dämpfer|schwingarm|halter|konsole|\\blager\\b|buchse|antriebswelle|sensor|feder\\b|federn|bremse|sturz|\\bsatz\\b.*schraub|schrauben",
        "min_price": 60,
        "max_price": 250,        # ننبّه فقط إن كان السعر أقل أو يساوي هذا (أو غير مذكور)
    },
]

def get(url, headers=None, data=None, tries=2):
    for i in range(tries):
        try:
            r = urllib.request.Request(url, headers=headers or UA, data=data)
            return urllib.request.urlopen(r, timeout=30).read().decode("utf8", "ignore")
        except Exception as e:
            err = e
            time.sleep(2 * (i + 1))
    print("fetch failed", url[:90], err)
    return ""

def to_price(txt):
    m = re.search(r"(\d{1,3}(?:\.\d{3})*|\d+)(?:,(\d{1,2}))?\s*€", txt or "")
    if not m:
        return None
    return float(m.group(1).replace(".", "") + ("." + m.group(2) if m.group(2) else ""))

def _berlin(ts=None):
    from zoneinfo import ZoneInfo
    import datetime as dt
    z = ZoneInfo("Europe/Berlin")
    return dt.datetime.fromtimestamp(ts, z) if ts else dt.datetime.now(z)

def ka_date(blk):
    """تاريخ الإعلان من نص البطاقة: «Heute, 14:20» / «Gestern, 09:05» / «05.12.2026»."""
    import datetime as dt
    txt = re.sub(r"<[^>]+>", " ", blk)
    m = re.search(r"(Heute|Gestern),?\s*(\d{1,2}:\d{2})", txt)
    if m:
        d = _berlin() - dt.timedelta(days=1 if m.group(1) == "Gestern" else 0)
        return d.strftime("%Y-%m-%d") + " " + m.group(2)
    m = re.search(r"\b(\d{2})\.(\d{2})\.(\d{4})\b", txt)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else ""

def kleinanzeigen(q):
    out = []
    url = "https://www.kleinanzeigen.de/s-" + urllib.parse.quote(q.replace(" ", "-")) + "/k0"
    page = get(url)
    for m in re.finditer(r'<article[^>]*data-adid="(\d+)"[^>]*data-href="([^"]+)"(.*?)</article>', page, re.S):
        adid, href, blk = m.group(1), m.group(2), m.group(3)
        t = re.search(r'"title":"(.*?)"', blk)
        title = html.unescape(json.loads('"' + t.group(1) + '"')) if t else ""
        if not title:
            t2 = re.search(r'<a[^>]*ellipsis[^>]*>(.*?)</a>', blk, re.S)
            title = html.unescape(re.sub(r"<[^>]+>", "", t2.group(1))).strip() if t2 else ""
        pm = re.search(r'"price"\s*:\s*"?([\d.,]+)', blk)
        price = float(pm.group(1).replace(",", ".")) if pm and re.fullmatch(r"\d+(\.\d+)?", pm.group(1).replace(",", ".")) else to_price(re.sub(r"<[^>]+>", " ", blk))
        out.append({"id": "ka" + adid, "title": title, "price": price,
                    "url": "https://www.kleinanzeigen.de" + href, "src": "Kleinanzeigen", "date": ka_date(blk)})
    return out

DEAL_FEEDS = [
    ("mydealz", "https://www.mydealz.de/rss/new"),
    ("mydealz", "https://www.mydealz.de/rss/hot"),
    ("DealDoktor", "https://www.dealdoktor.de/feed/"),
    ("mein-deal", "https://www.mein-deal.com/feed/"),
]
_deals_cache = []

def deal_items():
    if _deals_cache:
        return _deals_cache
    import xml.etree.ElementTree as ET, hashlib
    seen = set()
    for src, url in DEAL_FEEDS:
        txt = get(url)
        try:
            root = ET.fromstring(txt)
        except Exception:
            continue
        for it in root.iter("item"):
            title = html.unescape((it.findtext("title") or "").strip())
            link = (it.findtext("link") or "").strip()
            if not title or not link or link in seen:
                continue
            seen.add(link)
            pm = re.search(r"(\d{1,4}(?:[.,]\d{1,2})?)\s?(?:€|eur)", title, re.I)
            price = float(pm.group(1).replace(",", ".")) if pm else None
            try:
                from email.utils import parsedate_to_datetime
                dd = _berlin(parsedate_to_datetime(it.findtext("pubDate")).timestamp()).strftime("%Y-%m-%d %H:%M")
            except Exception:
                dd = ""
            _deals_cache.append({"id": "dl" + hashlib.md5(link.encode()).hexdigest()[:12], "title": title,
                                 "price": price, "url": link, "src": src, "date": dd})
    return _deals_cache

def _iso_local(iso):
    import datetime as dt
    try:
        d = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return _berlin(d.timestamp()).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return ""

def ebay_token():
    auth = base64.b64encode(f"{EBAY_ID}:{EBAY_SECRET}".encode()).decode()
    t = get("https://api.ebay.com/identity/v1/oauth2/token",
            {"Authorization": "Basic " + auth, "Content-Type": "application/x-www-form-urlencoded"},
            urllib.parse.urlencode({"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"}).encode())
    try:
        return json.loads(t)["access_token"]
    except Exception:
        return ""

def ebay(q, tok, maxp):
    if not tok:
        return []
    params = urllib.parse.urlencode({"q": q, "sort": "newlyListed", "limit": "50",
                                     "filter": f"price:[..{int(maxp)}],priceCurrency:EUR,conditions:{{USED}}"})
    t = get("https://api.ebay.com/buy/browse/v1/item_summary/search?" + params,
            {"Authorization": "Bearer " + tok, "X-EBAY-C-MARKETPLACE-ID": "EBAY_DE"})
    out = []
    try:
        for it in json.loads(t).get("itemSummaries", []):
            out.append({"id": "eb" + it["itemId"], "title": it.get("title", ""),
                        "price": float(it.get("price", {}).get("value", 0)) or None,
                        "url": it.get("itemWebUrl", ""), "src": "eBay",
                        "date": _iso_local(it.get("itemCreationDate", ""))})
    except Exception:
        pass
    return out

def shopping_due():
    """Google Shopping يعمل كل 6 ساعات فقط (لتوفير حصة المفتاح)، أو فوراً عند FORCE_SHOP=1."""
    return bool(SERPER) and (FORCE_SHOP or time.gmtime().tm_hour % 6 == 5)

def google_shopping(q):
    """قطع جديدة من المتاجر عبر Serper (أو SerpApi إن كان المفتاح 64 حرفاً)."""
    try:
        if len(SERPER) == 64:
            url = "https://serpapi.com/search.json?" + urllib.parse.urlencode(
                {"engine": "google_shopping", "q": q, "gl": "de", "hl": "de", "google_domain": "google.de", "api_key": SERPER})
            res = json.loads(urllib.request.urlopen(url, timeout=30).read())
            rows = res.get("shopping_results", [])
            link = lambda i: i.get("link") or i.get("product_link", "")
            seller = lambda i: i.get("source", "")
        else:
            req = urllib.request.Request("https://google.serper.dev/shopping",
                                         json.dumps({"q": q, "gl": "de", "hl": "de", "num": 40}).encode(),
                                         {"X-API-KEY": SERPER, "Content-Type": "application/json"})
            rows = json.loads(urllib.request.urlopen(req, timeout=30).read()).get("shopping", [])
            link = lambda i: i.get("link", "")
            seller = lambda i: i.get("source", "")
    except Exception as e:
        print("shopping failed", type(e).__name__)
        return []
    out = []
    for i in rows:
        title, price = i.get("title", ""), to_price(i.get("price") or "")
        if not title or not link(i):
            continue
        sid = base64.urlsafe_b64encode(f"{seller(i)}|{title}".encode()).decode()[:40]
        out.append({"id": "gs" + sid, "title": title, "price": price, "url": link(i),
                    "src": "Google Shopping · " + (seller(i) or "?"), "date": ""})
    return out

def ltr(s):
    return "⁦" + s + "⁩"

def tg(text):
    data = urllib.parse.urlencode({"chat_id": CHAT, "text": text}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage", data=data), timeout=25).read()
        return True
    except Exception as e:
        print("telegram error", e)
        return False

def load_json(path, default):
    try:
        return json.load(open(path))
    except Exception:
        return default

def save_json(path, obj):
    os.makedirs("data", exist_ok=True)
    json.dump(obj, open(path, "w"), ensure_ascii=False, indent=1)

def tg_api(method, **params):
    data = urllib.parse.urlencode(params).encode()
    try:
        r = urllib.request.urlopen(urllib.request.Request(
            f"https://api.telegram.org/bot{TOKEN}/{method}", data=data), timeout=30).read()
        return json.loads(r)
    except Exception as e:
        print("tg api error", method, e)
        return {}

def handle_commands(watches):
    """أوامر من تيليجرام: بحث <اسم> <سعر> | قائمة | حذف <رقم>"""
    off = load_json(OFFSET_FILE, {}).get("offset", 0)
    res = tg_api("getUpdates", offset=off, timeout=0, allowed_updates=json.dumps(["message"]))
    changed = False
    for u in res.get("result", []):
        off = max(off, u["update_id"] + 1)
        m = u.get("message") or {}
        if str((m.get("chat") or {}).get("id")) != str(CHAT):
            continue
        text = (m.get("text") or "").strip()
        parts = text.replace("/", "", 1).split(None, 1) if text.startswith("/") else text.split(None, 1)
        if not parts:
            continue
        cmd = parts[0].lower().lstrip("/")
        arg = parts[1].strip() if len(parts) > 1 else ""
        if cmd in ("بحث", "watch", "add", "اضافة", "أضف", "اضف", "عرض", "deal"):
            deals = cmd in ("عرض", "deal")
            mm = re.match(r"^(.*?)[\s]+(\d{1,5})\s*(?:€|eur|يورو)?$", arg, re.I)
            if not mm or not mm.group(1).strip():
                tg("اكتب هكذا: بحث اسم القطعة السعر\nمثال: بحث bmw x1 e84 hinterachsträger 250")
                continue
            q, price = mm.group(1).strip(), int(mm.group(2))
            words = [w for w in re.split(r"\s+", q) if len(w) >= 2]
            watches.append({"id": str(int(time.time())), "name": q, "queries": [q],
                            "must": [re.escape(w) for w in words],
                            "exclude": r"\bsuche\b|gesucht|kapsel|pads|gemahlen",
                            "max_price": price, "new": True, "deals_only": deals})
            changed = True
            tg(f"✅ أضفت للمراقبة ({'عروض المتاجر' if deals else 'إعلانات مستعملة'}):\n🔎 {q}\n💶 أقصى سعر: {ltr(str(price) + ' €')}\nسأخبرك عند ظهور إعلان جديد (الفحص كل ساعة).")
        elif cmd in ("قائمة", "list", "قائمه"):
            if not watches:
                tg("لا توجد قطع قيد المراقبة.")
            else:
                tg("📋 القطع قيد المراقبة:\n" + "\n".join(
                    f"{n}. {w['name']} — حتى {ltr(str(w['max_price']) + ' €')}" for n, w in enumerate(watches, 1)))
        elif cmd in ("حذف", "delete", "remove", "احذف"):
            try:
                n = int(arg)
                w = watches.pop(n - 1)
                changed = True
                tg(f"🗑️ حذفت: {w['name']}")
            except Exception:
                tg("اكتب: حذف رقم\nمثال: حذف 2 (الأرقام من أمر: قائمة)")
    save_json(OFFSET_FILE, {"offset": off})
    return changed

def process_issues(watches):
    """طلبات من التطبيق: تُنشأ كـ Issue بعنوان [watch] من صاحب المستودع فقط."""
    tok, repo = os.environ.get("GH_TOKEN", ""), os.environ.get("GH_REPO", "")
    if not tok or not repo:
        return False
    owner = repo.split("/")[0]
    hdr = {"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json", "User-Agent": "parts-bot"}
    t = get(f"https://api.github.com/repos/{repo}/issues?state=open&creator={owner}&per_page=30", hdr)
    try:
        issues = json.loads(t)
    except Exception:
        return False
    changed = False
    for it in issues:
        if "pull_request" in it or not (it.get("title") or "").startswith("[watch]"):
            continue
        try:
            req, _ = json.JSONDecoder().raw_decode((it.get("body") or "{}").strip())
        except Exception:
            req = {}
        if req.get("op") == "add" and str(req.get("name", "")).strip():
            q = re.sub(r"\s+", " ", str(req["name"]).strip())[:80]
            price = int(float(req.get("max", 0)) or 0)
            mode = str(req.get("mode") or ("deal" if req.get("deals") else "used"))
            deals = mode == "deal"
            both = mode == "both"
            ovoko = mode == "ovoko"
            words = [w.lstrip("+") for w in q.split(" ") if len(w) >= 2 and not w.startswith("-")]
            bad = [re.escape(w[1:]) for w in q.split(" ") if w.startswith("-") and len(w) > 2]
            base_q = " ".join(w.lstrip("+") for w in q.split(" ") if not w.startswith("-")) or q
            watches.append({"id": str(int(time.time() * 1000)), "name": q, "queries": [base_q],
                            "must": [re.escape(w) for w in words],
                            "exclude": "|".join([r"\bsuche\b|gesucht|kapsel|pads|gemahlen"] + bad),
                            "max_price": price, "new": True, "deals_only": deals, "deals_too": both, "ovoko": ovoko})
            changed = True
            tg(f"✅ أضفت من التطبيق ({'Ovoko + الإعلانات' if ovoko else 'الإعلانات + العروض' if both else 'عروض المتاجر' if deals else 'إعلانات مستعملة'}):\n🔎 {q}\n💶 أقصى سعر: {ltr(str(price) + ' €')}")
        elif req.get("op") == "del":
            before = len(watches)
            watches[:] = [w for w in watches if str(w.get("id")) != str(req.get("id"))]
            if len(watches) != before:
                changed = True
                tg("🗑️ حُذفت قطعة من المراقبة (من التطبيق).")
        # نغلق الطلب في كل الأحوال
        try:
            r = urllib.request.Request(f"https://api.github.com/repos/{repo}/issues/{it['number']}",
                                       data=json.dumps({"state": "closed"}).encode(), method="PATCH",
                                       headers=dict(hdr, **{"Content-Type": "application/json"}))
            urllib.request.urlopen(r, timeout=20).read()
        except Exception as e:
            print("close issue failed", it.get("number"), e)
    return changed

def main():
    state = load_json(STATE, {})
    watches = load_json(WATCHES_FILE, None)
    if watches is None:
        watches = [dict(w, id="0") for w in WATCHES]
        for w in watches:
            w["new"] = not bool(state)      # ملف الحالة موجود = القطعة الأصلية سبق تسجيل إعلاناتها
    handle_commands(watches)
    process_issues(watches)
    tok = ebay_token() if EBAY_ID and EBAY_SECRET else ""
    if EBAY_ID and not tok:
        print("ebay token failed")
    sent = 0
    status = {"updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "bot": "", "watches": []}
    me = tg_api("getMe").get("result", {})
    if me.get("username"):
        status["bot"] = me["username"]
    shop_run = shopping_due()
    print("google shopping:", "on" if shop_run else ("off (no key)" if not SERPER else "skipped (not due)"))
    for w in watches:
        found = {}
        if w.get("deals_only") or w.get("deals_too"):
            for it in deal_items():
                found.setdefault(it["id"], it)
        if not w.get("deals_only"):
            for q in w["queries"]:
                for it in kleinanzeigen(q) + ebay(q, tok, w["max_price"]):
                    found.setdefault(it["id"], it)
            if shop_run and w.get("shop", True) and w["queries"]:
                gs_key = "gsinit:" + w["id"]
                first_gs = gs_key not in state
                for it in google_shopping(w["queries"][0]):
                    it["base"] = first_gs          # أول مرة: نسجّل الموجود دون تنبيه
                    found.setdefault(it["id"], it)
                state[gs_key] = time.time()
        print(w["name"], "found", len(found), "baseline" if w.get("new") else "")
        matches = []
        for it in found.values():
            squeezed = re.sub(r"[\s.\-/]", "", it["title"])      # أرقام القطع تُكتب بمسافات/نقاط: 33 31 6 792 474
            ok = all(re.search(p, it["title"], re.I) or (re.fullmatch(r"[0-9A-Za-z\\]+", p) and re.search(p, squeezed, re.I)) for p in w["must"]) and not re.search(w["exclude"], it["title"], re.I)
            if ok and (it["price"] is None or it["price"] >= w.get("min_price", 0)):
                matches.append(it)
            key = w["id"] + ":" + it["id"]
            if key in state or (w["id"] == "0" and it["id"] in state):
                continue
            state[key] = time.time()           # نسجّله دائماً حتى لا يعاد فحصه
            if not ok or w.get("new") or it.get("base"):
                continue                        # أول فحص للقطعة: نسجّل الموجود فقط دون إغراق المحادثة
            if it["price"] is not None and (it["price"] > w["max_price"] or it["price"] < w.get("min_price", 0)):
                continue
            price = (ltr(f"{it['price']:.0f} €") if it["price"] is not None else "غير مذكور (VB)")
            msg = (f"🔧 قطعة جديدة: {w['name']}\n\n"
                   f"📝 {it['title']}\n💶 السعر: {price}\n🛒 {it['src']}" + (f"\n📅 {it['date']}" if it.get("date") else "") + f"\n\n🔗 {it['url']}")
            if tg(msg) and sent < 50:
                sent += 1
        w.pop("new", None)
        for m in matches:
            print("match", m["src"], m["price"], m["title"][:90])
        priced = sorted([m for m in matches if m["price"] is not None], key=lambda m: m["price"])
        status["watches"].append({
            "id": w["id"], "name": w["name"], "max_price": w["max_price"], "count": len(matches),
            "deals": bool(w.get("deals_only")),
            "both": bool(w.get("deals_too")),
            "ovoko": bool(w.get("ovoko")),
            "deal_count": len([m for m in matches if m["id"].startswith("dl")]),
            "cheapest": [{"title": m["title"], "price": m["price"], "url": m["url"], "src": m["src"], "date": m.get("date", "")} for m in (priced + [m for m in matches if m['price'] is None])[:30]],
        })
    now = time.time()
    state = {k: v for k, v in state.items() if now - v < 60 * 86400}
    save_json(STATE, state)
    save_json(WATCHES_FILE, watches)
    save_json(STATUS_FILE, status)
    print("sent", sent)

if __name__ == "__main__":
    main()
