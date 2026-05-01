# download_tafsir.py  —  downloads English + 2 Urdu tafsirs
import requests, json, os, time

os.makedirs("data", exist_ok=True)

BASE = "https://cdn.jsdelivr.net/gh/spa5k/tafsir_api@main/tafsir"

EDITIONS = [
    ("en-tafisr-ibn-kathir",      "tafsir_en_ibn_kathir.json",   "Ibn Kathir (English)"),
    ("ur-tafseer-ibn-e-kaseer",   "tafsir_ur_ibn_kathir.json",   "Ibn Kathir (Urdu)"),
    ("ur-tafsir-bayan-ul-quran",  "tafsir_ur_bayan_ul_quran.json","Bayan ul Quran - Dr. Israr Ahmad (Urdu)"),
]

for slug, filename, label in EDITIONS:
    print(f"\n📥 Downloading: {label}")
    all_surahs = []

    for surah_num in range(1, 115):
        url = f"{BASE}/{slug}/{surah_num}.json"
        try:
            r = requests.get(url, timeout=15)
            if r.status_code == 200:
                all_surahs.append(r.json())
                print(f"   ✅ Surah {surah_num}/114", end="\r")
            else:
                print(f"   ⚠️  Surah {surah_num} — HTTP {r.status_code}")
        except Exception as e:
            print(f"   ❌ Surah {surah_num} error: {e}")
        time.sleep(0.15)

    save_path = f"data/{filename}"
    with open(save_path, "w", encoding="utf-8") as f:
        json.dump(all_surahs, f, ensure_ascii=False, indent=2)
    print(f"\n   💾 Saved → {save_path}  ({len(all_surahs)} surahs)")

print("\n\n🎉 All tafsir downloads complete!")