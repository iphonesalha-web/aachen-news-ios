#!/usr/bin/env python3
"""تنبيه تطبيقات iPhone التي أصبحت مجانية لفترة محدودة (تطبيقات فقط، بدون ألعاب)."""
import os, re, json, html, time, urllib.request, urllib.parse
import xml.etree.ElementTree as ET

TOKEN = os.environ.get("TG_BOT_TOKEN", "")
CHAT = os.environ.get("TG_CHAT_ID", "")
STATE = "data/freeapps_state.json"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
FEEDS = [
    "https://www.mydealz.de/rss/gruppe/apps",
    "https://www.iphone-ticker.de/feed/",
]
# مصادر موثوقة: (اسم، رابط، نوع) — نتحقق من وجود كلمة free قرب رابط التطبيق ثم من السعر الحقيقي
EXTRA = [
    ("iGeeksBlog", "https://www.igeeksblog.com/ios-apps-price-drop/", "page"),
    ("MacStories Deals", "https://www.macstories.net/tag/macstoriesdeals/feed/", "feed"),
    ("Dealabs", "https://www.dealabs.com/rss/groupe/applications", "feed"),
    ("Pepper.pl", "https://www.pepper.pl/rss/grupa/aplikacje", "feed"),
]
FREE_RE = re.compile(r"(kostenlos|gratis|free|0\s?(€|eur)|0,00|statt|zeitweise)", re.I)
IOS_RE = re.compile(r"(ios|iphone|ipad|app store|apple)", re.I)
ANDROID_RE = re.compile(r"(google play|playstore|android only|wearos|watchface)", re.I)
APP_RE = re.compile(r"apps\.apple\.com/[^\s\"'<>]*?/id(\d{6,})")

def get(url, tries=3):
    for i in range(tries):
        try:
            r = urllib.request.Request(url, headers={"User-Agent": UA})
            return urllib.request.urlopen(r, timeout=25).read().decode("utf8", "ignore")
        except Exception:
            time.sleep(2 * (i + 1))
    return ""

def lookup(aid):
    for cc in ("de", "us"):
        t = get(f"https://itunes.apple.com/lookup?id={aid}&country={cc}", 2)
        try:
            res = json.loads(t).get("results", [])
        except Exception:
            res = []
        if res:
            return res[0], cc
    return None, None

def ltr(s):
    return "⁦" + s + "⁩"

def tg(text):
    data = urllib.parse.urlencode({"chat_id": CHAT, "text": text, "disable_web_page_preview": "false"}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage", data=data), timeout=25).read()
        return True
    except Exception as e:
        print("telegram error", e)
        return False

def candidates():
    out = {}
    for f in FEEDS:
        txt = get(f)
        if not txt:
            print("feed failed", f); continue
        try:
            items = ET.fromstring(txt).iter("item")
        except Exception:
            print("parse failed", f); continue
        for it in items:
            title = html.unescape(it.findtext("title") or "")
            blob = html.unescape(ET.tostring(it, encoding="unicode"))
            if ANDROID_RE.search(title) and not re.search(r"ios|iphone", title, re.I):
                continue
            if not (FREE_RE.search(title) and IOS_RE.search(title + blob)):
                continue
            m = APP_RE.search(blob)
            if m:
                out.setdefault(m.group(1), title)
    return out

def near_free(blob, m):
    w = blob[max(0, m.start() - 300): m.end() + 300]
    return re.search(r"(free|gratis|kostenlos|gratuit|za darmo|\$0|0\s?€)", w, re.I) is not None

def extra_candidates():
    out = {}
    for name, url, kind in EXTRA:
        txt = get(url)
        if not txt:
            print("extra failed", url); continue
        if kind == "page":
            blobs = [html.unescape(txt)]
        else:
            try:
                root = ET.fromstring(txt)
            except Exception:
                print("parse failed", url); continue
            blobs = []
            for it in root.iter("item"):
                pd = it.findtext("pubDate") or ""
                try:
                    import email.utils
                    ts = email.utils.parsedate_to_datetime(pd).timestamp()
                    if time.time() - ts > 36 * 3600:
                        continue
                except Exception:
                    pass
                blobs.append(html.unescape(ET.tostring(it, encoding="unicode")))
        for b in blobs:
            for m in APP_RE.finditer(b):
                if near_free(b, m):
                    out.setdefault(m.group(1), name)
    return out

WATCH = "data/freeapps_watch.json"
TOP_URLS = [
    "https://itunes.apple.com/de/rss/toppaidapplications/limit=200/json",
    "https://itunes.apple.com/us/rss/toppaidapplications/limit=200/json",
    "https://itunes.apple.com/gb/rss/toppaidapplications/limit=200/json",
    "https://rss.applemarketingtools.com/api/v2/de/apps/top-paid/100/apps.json",
]
WATCH_MAX = 3000
GENRES = [6000, 6002, 6003, 6004, 6005, 6006, 6007, 6008, 6009, 6010, 6011, 6012, 6013, 6015, 6016, 6017, 6018, 6020, 6023, 6024]
for _cc in ("de", "us"):
    for _g in GENRES:
        TOP_URLS.append(f"https://itunes.apple.com/{_cc}/rss/toppaidapplications/genre={_g}/limit=100/json")

def top_paid_ids():
    ids = []
    for u in TOP_URLS:
        t = get(u, 2)
        try:
            j = json.loads(t)
        except Exception:
            print("top list failed", u); continue
        if "feed" in j and "entry" in j["feed"]:
            for e in j["feed"]["entry"]:
                try:
                    ids.append(str(e["id"]["attributes"]["im:id"]))
                except Exception:
                    pass
        elif "feed" in j and "results" in j["feed"]:
            ids += [str(r["id"]) for r in j["feed"]["results"]]
    return ids

def watch_candidates():
    """نراقب سعر أشهر التطبيقات المدفوعة كل ساعة: من >0 إلى 0 = أصبح مجاناً الآن (أسرع من أي موقع أخبار)."""
    try:
        w = json.load(open(WATCH))
    except Exception:
        w = {}
    for i in top_paid_ids():
        w.setdefault(i, None)
    ids = list(w.keys())
    if len(ids) > WATCH_MAX:  # نحذف الأقدم (الأولى إدراجاً)
        for i in ids[: len(ids) - WATCH_MAX]:
            w.pop(i, None)
        ids = list(w.keys())
    out = {}
    for k in range(0, len(ids), 150):
        batch = ids[k:k + 150]
        t = get("https://itunes.apple.com/lookup?country=de&id=" + ",".join(batch), 2)
        try:
            res = json.loads(t).get("results", [])
        except Exception:
            continue
        for a in res:
            i = str(a.get("trackId"))
            price = a.get("price")
            if price is None:
                continue
            prev = w.get(i)
            if prev is not None and prev > 0 and price == 0:
                out[i] = "Apple App Store (انخفاض سعر من " + str(prev) + "€)"
            w[i] = price
    os.makedirs("data", exist_ok=True)
    json.dump(w, open(WATCH, "w"))
    print("watching", len(w), "apps; price-drops to free:", len(out))
    return out

def main():
    try:
        state = json.load(open(STATE))
    except Exception:
        state = {}
    sent = 0
    cands = {k: (v, False) for k, v in candidates().items()}
    for k, v in watch_candidates().items():
        cands[k] = (v, True)
    for k, v in extra_candidates().items():
        cands.setdefault(k, (v, True))
    print("candidates:", len(cands))
    for aid, (title, trusted) in cands.items():
        if aid in state and time.time() - state[aid] < 14 * 86400:
            print("skip", aid, "if aid in state and time.time() - state[aid] < 14 * 86400:")
            continue
        a, cc = lookup(aid)
        if not a or a.get("price", 1) != 0:
            print("skip", aid, "if not a or a.get('price', 1) != 0:")
            continue
        devs = " ".join(a.get("supportedDevices", [])).lower()
        if a.get("supportedDevices") and "iphone" not in devs:
            print("skip", aid, "if a.get('supportedDevices') and 'iphone' not in devs:")
            continue
        genres = [g.lower() for g in a.get("genres", [])]
        gids = {str(x) for x in a.get("genreIds", [])} | {str(a.get("primaryGenreId", ""))}
        # الألعاب: المعرف 6014 وتصنيفاتها الفرعية 7001-7019 (الاسم يتغير حسب اللغة: Games/Spiele)
        if "6014" in gids or any(7001 <= int(g) <= 7019 for g in gids if g.isdigit()):
            print("skip", aid, "if '6014' in gids or any(7001 <= int(g) <= 7019 for g in gid")
            continue
        if any(g in ("games", "spiele") for g in genres):
            print("skip", aid, "if any(g in ('games', 'spiele') for g in genres):")
            continue
        if re.search(r"\b(spiel|game|games|rpg|puzzle|spiele)\b", title, re.I):
            print("skip", aid, "if re.search(r'\b(spiel|game|games|rpg|puzzle|spiele)\b', ti")
            continue
        if not a.get("trackName") or a.get("kind") != "software":
            print("skip", aid, "if not a.get('trackName') or a.get('kind') != 'software':")
            continue
        # تجاهل التطبيقات المجانية دائماً مع مشتريات داخلية: العنوان يجب أن يوحي بالعرض
        if not trusted and not re.search(r"(statt|kostenlos|gratis|free|zeitweise|0\s?€)", title, re.I):
            print("skip", aid, "if not trusted and not re.search(r'(statt|kostenlos|gratis|f")
            continue
        if a.get("isGameCenterEnabled"):
            print("skip", aid, "if a.get('isGameCenterEnabled'):")
            continue
        if re.search(r"\b(game|games|gameplay|multiplayer|spiel|spiele|levels?)\b", (a.get("description") or "")[:700], re.I):
            print("skip", aid, "if re.search(r'\b(game|games|gameplay|multiplayer|spiel|spie")
            continue
        # استبعاد التطبيقات التي فيها شراء داخلي/اشتراك: صفحة المتجر تعرض "Kostenlos · In-App-Käufe"
        page = get((a.get("trackViewUrl") or "").split("?")[0], 2)
        if not page:
            print("skip", aid, "page fetch failed")
            continue  # لا نرسل دون تحقق، نعيد المحاولة في الساعة القادمة
        if re.search(r"Kostenlos\s*·\s*In-App|Free\s*·\s*Offers In-App|In-App-Käufe</dt>|Offers In-App Purchases", page):
            print("skip", aid, "IAP", a.get("trackName"))
            state[aid] = time.time()  # لا نعيد فحصه
            continue
        name = a["trackName"]
        link = a.get("trackViewUrl", "").split("?")[0]
        msg = ("🆓 تطبيق آيفون أصبح مجانياً لفترة محدودة\n\n"
               f"📱 {name}\n"
               f"🏷️ السعر الآن: {ltr('0')}\n"
               f"🗂️ الفئة: {a.get('primaryGenreName','')}\n"
               f"📝 {'المصدر: ' + title if trusted else title}\n\n"
               f"🔗 {link}\n\n⚠️ تأكد من السعر في المتجر قبل التحميل، فالعرض قد ينتهي في أي لحظة.")
        if tg(msg):
            state[aid] = time.time(); sent += 1
        if sent >= 5:
            break
    os.makedirs("data", exist_ok=True)
    json.dump(state, open(STATE, "w"))
    print("sent", sent)

if __name__ == "__main__":
    main()
