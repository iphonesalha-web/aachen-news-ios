#!/bin/bash
# ينزّل آخر نسخة احتياطية لعروض eBay من GitHub Actions إلى الهارد. التوكن (قراءة فقط) يُحفظ على الـ Pi فقط.
set -e
[ "$(id -u)" = 0 ] || { echo "شغّله بـ sudo"; exit 1; }
REPO=iphonesalha-web/aachen-news-ios
TF=/etc/ebay-backup.token
DEST=/mnt/hdd/ebay-backup
if [ ! -s "$TF" ]; then
  read -rsp "الصق توكن GitHub (قراءة Actions فقط) ثم Enter: " T < /dev/tty; echo
  [ -n "$T" ] || { echo "لا يوجد توكن"; exit 1; }
  umask 077; printf '%s' "$T" > "$TF"; chmod 600 "$TF"
fi
TOK=$(cat "$TF")
mkdir -p "$DEST"
ID=$(curl -fsS -H "Authorization: Bearer $TOK" -H "Accept: application/vnd.github+json" \
  "https://api.github.com/repos/$REPO/actions/artifacts?per_page=50" | python3 -c '
import sys,json
a=[x for x in json.load(sys.stdin)["artifacts"] if x["name"].startswith("ebay-backup-bmw") and not x["expired"]]
a.sort(key=lambda x:x["created_at"],reverse=True)
print(a[0]["id"] if a else "")')
[ -n "$ID" ] || { echo "لا توجد نسخة احتياطية صالحة على GitHub"; exit 1; }
OUT="$DEST/bmw-$(date +%Y%m%d-%H%M).zip"
curl -fsSL -H "Authorization: Bearer $TOK" -H "Accept: application/vnd.github+json" \
  "https://api.github.com/repos/$REPO/actions/artifacts/$ID/zip" -o "$OUT"
python3 - "$OUT" <<'P'
import sys,zipfile,csv,io
z=zipfile.ZipFile(sys.argv[1]); assert z.testzip() is None
n=sum(1 for _ in csv.reader(io.TextIOWrapper(z.open("index.csv"),encoding="utf8")))-1
print("✅ نسخة سليمة:", sys.argv[1], "| عدد العروض:", n)
P
ls -1t "$DEST"/bmw-*.zip | tail -n +11 | xargs -r rm -f
echo "الحجم: $(du -h "$OUT" | cut -f1)"
