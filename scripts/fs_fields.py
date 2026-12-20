#!/usr/bin/env python3
"""Nur Feldnamen/Typen/Anzahl der Firestore-Dokumente (keine Werte) — zur Fehlersuche bei wechselnden Hashes."""
import os, json, collections
import firebase_admin
from firebase_admin import credentials, firestore
firebase_admin.initialize_app(credentials.Certificate(json.loads(os.environ["FIREBASE_SA"])))
db = firestore.client()
for col in ("rechnungen", "einkauf", "belege", "kasse"):
    docs = list(db.collection(col).stream())
    c = collections.Counter(); t = collections.defaultdict(set)
    for d in docs:
        for k, v in d.to_dict().items():
            c[k] += 1; t[k].add(type(v).__name__)
    print(f"== {col}: {len(docs)} Dokumente")
    for k, n in sorted(c.items(), key=lambda x: -x[1]):
        print(f"   {k}: {n}x {sorted(t[k])}")
