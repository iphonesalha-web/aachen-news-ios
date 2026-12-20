// Diagnose: berechnet EXP_HASH wie die Seite für zwei Rechnungen und vergleicht mit den bekannten Hashes (keine Kundendaten im Log).
import { initializeApp, cert } from "firebase-admin/app";
import { getFirestore } from "firebase-admin/firestore";
initializeApp({ credential: cert(JSON.parse(process.env.FIREBASE_SA)) });
const db = getFirestore();
const H = o => { const t = JSON.stringify(o); let h = 5381; for (let i = 0; i < t.length; i++) h = ((h << 5) + h + t.charCodeAt(i)) | 0; return String(h >>> 0); };
const sortDeep = v => Array.isArray(v) ? v.map(sortDeep) : (v && typeof v === "object") ? Object.fromEntries(Object.keys(v).sort().map(k => [k, sortDeep(v[k])])) : v;
const KNOWN = { 10328: ["129688919","1455865879","2161031959","1225821367","1320921495"],
                10327: ["3002011413","3433751125","18174549","2383740693","2243689461"] };
const snap = await db.collection("rechnungen").get();
for (const nr of [10328, 10327]) {
  const d = snap.docs.map(x => x.data()).find(x => x.nr === nr && !x.typ);
  if (!d) { console.log(nr, "nicht gefunden"); continue; }
  const a = H(d), b = H(sortDeep(d));
  console.log(nr, "raw:", a, KNOWN[nr].indexOf(a) >= 0 ? "(bekannt v" + (KNOWN[nr].indexOf(a) + 1) + ")" : "(unbekannt)",
              "| sortiert:", b, KNOWN[nr].indexOf(b) >= 0 ? "(bekannt v" + (KNOWN[nr].indexOf(b) + 1) + ")" : "(unbekannt)",
              "| Felder:", Object.keys(d).length, "| geaendert:", d.geaendert ? "ja" : "nein", "| verlauf:", (d.verlauf || []).length);
}
