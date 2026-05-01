# ═══════════════════════════════════════════════════════════
# ingest.py  —  Run ONCE to build your local ChromaDB
# Command:  python ingest.py
# ═══════════════════════════════════════════════════════════
import json, os, time, chromadb
from chromadb.utils import embedding_functions

DATA = "data"   # folder where all your JSON files live

print("🔄  Loading embedding model (first run downloads ~90 MB)...")
ef = embedding_functions.SentenceTransformerEmbeddingFunction(
    model_name="all-MiniLM-L6-v2"
)

client = chromadb.PersistentClient(path="./islamic_db")

# ── wipe old collections so re-runs are safe ──────────────
for name in ["quran", "hadith", "tafsir"]:
    try:
        client.delete_collection(name)
        print(f"   🗑  Deleted old '{name}' collection")
    except Exception:
        pass

quran_col  = client.create_collection("quran",  embedding_function=ef)
hadith_col = client.create_collection("hadith", embedding_function=ef)
tafsir_col = client.create_collection("tafsir", embedding_function=ef)

BATCH         = 100    # Reduced from 500 — prevents connection pool exhaustion
BATCH_DELAY   = 0.1    # Seconds to pause between batches
RETRY_LIMIT   = 3      # How many times to retry a failed batch
RETRY_DELAY   = 3      # Seconds to wait before retrying


def batch_add(col, docs, ids, metas):
    """
    Insert documents in small batches with retry logic.
    Prevents ChromaDB InternalError / compaction pool timeouts.
    """
    total = len(docs)
    for i in range(0, total, BATCH):
        chunk_docs  = docs [i:i+BATCH]
        chunk_ids   = ids  [i:i+BATCH]
        chunk_metas = metas[i:i+BATCH]

        for attempt in range(1, RETRY_LIMIT + 1):
            try:
                col.add(
                    documents=chunk_docs,
                    ids=chunk_ids,
                    metadatas=chunk_metas
                )
                break   # success — move to next batch
            except Exception as e:
                if attempt < RETRY_LIMIT:
                    print(f"   ⚠️  Batch {i}–{i+len(chunk_docs)} failed "
                          f"(attempt {attempt}/{RETRY_LIMIT}): {e}")
                    print(f"   ⏳  Retrying in {RETRY_DELAY}s...")
                    time.sleep(RETRY_DELAY)
                else:
                    print(f"   ❌  Batch {i}–{i+len(chunk_docs)} permanently failed: {e}")
                    raise

        time.sleep(BATCH_DELAY)   # small breathing room between batches


# ═══════════════════════════════════════════════════════════
# 1.  QURAN
#     Files: quran.json (Arabic), quran_en.json, quran_ur.json
# ═══════════════════════════════════════════════════════════
print("\n📖  Ingesting Quran...")

def load_json(filename):
    path = os.path.join(DATA, filename)
    if not os.path.exists(path):
        print(f"   ⚠️  Missing: {path}")
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)

arabic_data = load_json("quran.json")
en_data     = load_json("quran_en.json")
ur_data     = load_json("quran_ur.json")

# Build surah-level lookup  {surah_id_str: surah_obj}
def build_surah_lookup(data):
    lookup = {}
    for s in (data if isinstance(data, list) else []):
        sid = str(s.get("id") or s.get("index") or s.get("surahNumber") or "")
        if sid:
            lookup[sid] = s
    return lookup

ar_lookup = build_surah_lookup(arabic_data)
en_lookup = build_surah_lookup(en_data)
ur_lookup = build_surah_lookup(ur_data)

# Build ayah-level lookup within a surah  {ayah_id_str: ayah_obj}
def build_ayah_lookup(surah_obj):
    verses = surah_obj.get("verses") or surah_obj.get("ayahs") or []
    m = {}
    for v in verses:
        vid = str(v.get("id") or v.get("number") or v.get("verseNumber") or "")
        if vid:
            m[vid] = v
    return m

docs, ids, metas = [], [], []

for sid, ar_surah in ar_lookup.items():
    en_surah = en_lookup.get(sid, {})
    ur_surah = ur_lookup.get(sid, {})

    surah_name    = ar_surah.get("transliteration") or ar_surah.get("englishName") or f"Surah {sid}"
    surah_name_ar = ar_surah.get("name", "")

    en_map = build_ayah_lookup(en_surah)
    ur_map = build_ayah_lookup(ur_surah)

    ar_verses = ar_surah.get("verses") or ar_surah.get("ayahs") or []

    for ar_v in ar_verses:
        vid = str(ar_v.get("id") or ar_v.get("number") or ar_v.get("verseNumber") or "")
        arabic_text = ar_v.get("text", "")

        en_v    = en_map.get(vid, {})
        ur_v    = ur_map.get(vid, {})
        en_text = en_v.get("translation") or en_v.get("text", "")
        ur_text = ur_v.get("translation") or ur_v.get("text", "")

        # ChromaDB embeds this text for semantic search
        embed_text = f"{en_text} {ur_text}".strip()
        if not embed_text:
            continue

        doc_id = f"q_{sid}_{vid}"
        if doc_id in ids:          # safety: skip duplicates
            continue

        docs.append(embed_text)
        ids.append(doc_id)
        metas.append({
            "surah_num":     int(sid)  if sid.isdigit()  else 0,
            "surah_name":    surah_name,
            "surah_name_ar": surah_name_ar,
            "ayah_num":      int(vid)  if vid.isdigit()  else 0,
            "arabic":        arabic_text,
            "english":       en_text,
            "urdu":          ur_text,
            "type":          "quran"
        })

batch_add(quran_col, docs, ids, metas)
print(f"   ✅  {len(docs)} ayahs ingested")

# ═══════════════════════════════════════════════════════════
# 2.  HADITH
#     All eng-*.json  +  urd-*.json files in data/
# ═══════════════════════════════════════════════════════════
print("\n📿  Ingesting Hadith...")

HADITH_FILES = [
    # (filename,              collection_label,        language)
    ("eng-bukhari.json",      "Sahih Bukhari",         "english"),
    ("urd-bukhari.json",      "Sahih Bukhari",         "urdu"),
    ("eng-muslim.json",       "Sahih Muslim",          "english"),
    ("urd-muslim.json",       "Sahih Muslim",          "urdu"),
    ("eng-abudawud.json",     "Abu Dawud",             "english"),
    ("urd-abudawud.json",     "Abu Dawud",             "urdu"),
    ("eng-tirmidhi.json",     "Tirmidhi",              "english"),
    ("urd-tirmidhi.json",     "Tirmidhi",              "urdu"),
    ("eng-ibnmajah.json",     "Ibn Majah",             "english"),
    ("urd-ibnmajah.json",     "Ibn Majah",             "urdu"),
    ("eng-nasai.json",        "Nasai",                 "english"),
    ("urd-nasai.json",        "Nasai",                 "urdu"),
]

def flatten_hadiths(raw):
    """
    Handles all shapes fawazahmed0 JSON can take:
      - {"hadiths": [...]}
      - [{"hadiths": [...]}, ...]
      - flat list of hadith objects
    """
    hadiths = []
    if isinstance(raw, dict):
        if "hadiths" in raw:
            hadiths = raw["hadiths"]
        elif "chapters" in raw:
            for ch in raw["chapters"]:
                hadiths.extend(ch.get("hadiths", []))
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                if "hadiths" in item:
                    hadiths.extend(item["hadiths"])
                elif "chapters" in item:
                    for ch in item["chapters"]:
                        hadiths.extend(ch.get("hadiths", []))
                else:
                    hadiths.append(item)
    return hadiths

docs, ids, metas = [], [], []
seen_hadith_ids = set()
total_files_loaded = 0

for filename, collection, lang in HADITH_FILES:
    path = os.path.join(DATA, filename)
    if not os.path.exists(path):
        print(f"   ⏭️  Skipping (not found): {filename}")
        continue

    raw = load_json(filename)
    hadiths = flatten_hadiths(raw)
    count = 0

    for h in hadiths:
        text = (h.get("text") or h.get("hadith") or
                h.get("body") or h.get("matn") or
                h.get("content") or "")
        if isinstance(text, list):
            text = " ".join(str(x) for x in text)
        text = str(text).strip()
        if not text or len(text) < 20:
            continue

        number  = str(h.get("hadithnumber") or h.get("id") or h.get("number") or count)
        chapter = str(h.get("chapterTitle") or h.get("chapter") or
                      h.get("book")         or h.get("bookName") or "")
        grade   = str(h.get("grades", [{}])[0].get("grade", "") if h.get("grades") else
                      h.get("grade", ""))

        doc_id = f"h_{collection.replace(' ','_')}_{lang}_{number}_{count}"
        if doc_id in seen_hadith_ids:
            continue
        seen_hadith_ids.add(doc_id)

        docs.append(text)
        ids.append(doc_id)
        metas.append({
            "collection": collection,
            "language":   lang,
            "chapter":    chapter,
            "number":     number,
            "grade":      grade,
            "type":       "hadith"
        })
        count += 1

    print(f"   ✅  {filename:<30}  {count} hadiths")
    total_files_loaded += 1

batch_add(hadith_col, docs, ids, metas)
print(f"   ✅  {len(docs)} total hadiths from {total_files_loaded} files")

# ═══════════════════════════════════════════════════════════
# 3.  TAFSIR
#     All tafsir_*.json files in data/
# ═══════════════════════════════════════════════════════════
print("\n📚  Ingesting Tafsir...")

TAFSIR_FILES = [
    # (filename,                          source_label,                    language)
    ("tafsir_en_ibn_kathir.json",         "Ibn Kathir",                    "english"),
    ("tafsir_ur_ibn_kathir.json",         "Ibn Kathir",                    "urdu"),
    ("tafsir_ur_bayan_ul_quran.json",     "Bayan ul Quran (Dr. Israr)",    "urdu"),
    ("tafsir_en_maarif_ul_quran.json",    "Maarif ul Quran (Mufti Shafi)", "english"),
]

docs, ids, metas = [], [], []
seen_tafsir_ids = set()

for filename, source, lang in TAFSIR_FILES:
    path = os.path.join(DATA, filename)
    if not os.path.exists(path):
        print(f"   ⏭️  Skipping (not found): {filename}")
        continue

    raw = load_json(filename)
    count = 0

    # raw is a list of surah objects
    surah_list = raw if isinstance(raw, list) else raw.get("surahs", [])

    for surah_obj in surah_list:
        surah_num  = surah_obj.get("surahNumber") or surah_obj.get("id") or 0
        surah_name = surah_obj.get("surahName") or surah_obj.get("name") or f"Surah {surah_num}"
        ayahs      = (surah_obj.get("ayahs") or surah_obj.get("verses") or
                      surah_obj.get("ayahCount") or [])

        # sometimes the structure is {"surahNumber":1, "ayahs":[{"ayahNumber":1,"text":"..."}]}
        if isinstance(ayahs, int):
            continue

        for ayah in ayahs:
            ayah_num = (ayah.get("ayahNumber") or ayah.get("number") or
                        ayah.get("id") or ayah.get("verseNumber") or 0)
            text = (ayah.get("text") or ayah.get("tafsir") or
                    ayah.get("content") or ayah.get("translation") or "")
            text = str(text).strip()
            if not text or len(text) < 30:
                continue

            doc_id = f"t_{source.replace(' ','_')}_{lang}_{surah_num}_{ayah_num}"
            if doc_id in seen_tafsir_ids:
                continue
            seen_tafsir_ids.add(doc_id)

            docs.append(text)
            ids.append(doc_id)
            metas.append({
                "surah_num":  int(surah_num),
                "surah_name": str(surah_name),
                "ayah_num":   int(ayah_num),
                "source":     source,
                "language":   lang,
                "type":       "tafsir"
            })
            count += 1

    print(f"   ✅  {filename:<45}  {count} entries")

batch_add(tafsir_col, docs, ids, metas)
print(f"   ✅  {len(docs)} total tafsir entries")

# ═══════════════════════════════════════════════════════════
# SUMMARY
# ═══════════════════════════════════════════════════════════
print("\n" + "═"*50)
print("  🎉  INGESTION COMPLETE")
print("═"*50)
print(f"  Quran  : {quran_col.count():>6} ayahs")
print(f"  Hadith : {hadith_col.count():>6} hadiths")
print(f"  Tafsir : {tafsir_col.count():>6} entries")
print(f"  DB path: ./islamic_db/")
print("═"*50)