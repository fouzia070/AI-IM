"""
fetch_quran.py  —  Run ONCE before ingest.py
Fetches Quran data from alquran.cloud and saves:
  data/quran.json     — Arabic text (Uthmani script)
  data/quran_en.json  — English translation (Sahih International)
  data/quran_ur.json  — Urdu translation (Maududi)

Output shape (matches ingest.py expectations):
[
  {
    "id": 1,
    "name": "الفاتحة",
    "transliteration": "Al-Fatiha",
    "englishName": "Al-Fatiha",
    "verses": [
      { "id": 1, "text": "...", "translation": "..." }
    ]
  },
  ...
]
"""

import json
import os
import time
import urllib.request

BASE = "https://api.alquran.cloud/v1"
os.makedirs("data", exist_ok=True)

EDITIONS = {
    "quran.json":    "quran-uthmani",
    "quran_en.json": "en.sahih",
    "quran_ur.json": "ur.maududi",
}


def fetch(url: str, retries: int = 3) -> dict:
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.loads(r.read())
        except Exception as exc:
            print(f"   ⚠️  Attempt {attempt}/{retries} failed: {exc}")
            if attempt < retries:
                time.sleep(2 * attempt)
    raise RuntimeError(f"Failed to fetch {url}")


def build_surah_list(edition_data: dict) -> list:
    """
    Convert alquran.cloud full-quran response into the nested structure
    ingest.py expects:

      [
        {
          "id":               1,
          "name":             "الفاتحة",
          "transliteration":  "Al-Fatiha",
          "englishName":      "Al-Fatiha",
          "verses": [
            {
              "id":          1,
              "text":        "...",
              "translation": "..."
            }
          ]
        },
        ...
      ]
    """
    surahs = []
    for s in edition_data["surahs"]:
        verses = []
        for ayah in s["ayahs"]:
            verses.append({
                "id":          ayah["numberInSurah"],
                "text":        ayah["text"],
                "translation": ayah["text"],  # ingest.py checks both keys
            })
        surahs.append({
            "id":              s["number"],
            "name":            s["name"],         # Arabic name e.g. الفاتحة
            "transliteration": s["englishName"],  # e.g. Al-Fatiha
            "englishName":     s["englishName"],
            "verses":          verses,
        })
    return surahs


for filename, edition in EDITIONS.items():
    out_path = os.path.join("data", filename)
    print(f"⬇️   Fetching {edition} → {out_path} ...")

    resp = fetch(f"{BASE}/quran/{edition}")

    if resp.get("code") != 200:
        print(f"   ❌ API error: {resp.get('status')}")
        continue

    surahs = build_surah_list(resp["data"])
    total_ayahs = sum(len(s["verses"]) for s in surahs)

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(surahs, f, ensure_ascii=False, indent=2)

    print(f"   ✅  {len(surahs)} surahs / {total_ayahs} ayahs saved to {out_path}")

print("\n✨  Done. Now re-run:  python ingest.py")