# utils/retriever.py
# ─────────────────────────────────────────────────────────
# Single retriever that searches all 3 ChromaDB collections.
# Called by chains.py — no external API needed.
# ─────────────────────────────────────────────────────────
import chromadb
from chromadb.utils import embedding_functions

_client     = None
_quran_col  = None
_hadith_col = None
_tafsir_col = None
_ef         = None

def _get_collections():
    global _client, _quran_col, _hadith_col, _tafsir_col, _ef
    if _client is not None:
        return _quran_col, _hadith_col, _tafsir_col

    _ef = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name="all-MiniLM-L6-v2"
    )
    _client     = chromadb.PersistentClient(path="./islamic_db")
    _quran_col  = _client.get_collection("quran",  embedding_function=_ef)
    _hadith_col = _client.get_collection("hadith", embedding_function=_ef)
    _tafsir_col = _client.get_collection("tafsir", embedding_function=_ef)
    return _quran_col, _hadith_col, _tafsir_col


def retrieve(query: str, query_type: str, top_k: int = 4) -> str:
    """
    Semantic search across ChromaDB.
    Returns a formatted context string ready to inject into the LLM prompt.

    query_type:
        "tafsir"  → searches quran + tafsir collections
        "hadith"  → searches hadith collection (both english + urdu)
        "general" → searches all three collections
    """
    try:
        quran_col, hadith_col, tafsir_col = _get_collections()
    except Exception as e:
        print(f"[retriever] DB not ready: {e}")
        return ""

    context_parts = []

    # ── QURAN results ─────────────────────────────────────
    if query_type in ("tafsir", "general"):
        try:
            res = quran_col.query(query_texts=[query], n_results=top_k)
            if res and res["documents"] and res["documents"][0]:
                context_parts.append("=== QURAN AYAHS (from local dataset) ===")
                for doc, meta in zip(res["documents"][0], res["metadatas"][0]):
                    surah = meta.get("surah_name", "")
                    s_num = meta.get("surah_num", "")
                    a_num = meta.get("ayah_num", "")
                    arabic  = meta.get("arabic",  "")
                    english = meta.get("english", "")
                    urdu    = meta.get("urdu",    "")
                    context_parts.append(
                        f"\n[Surah {surah} ({s_num}:{a_num})]\n"
                        f"Arabic  : {arabic}\n"
                        f"English : {english}\n"
                        f"Urdu    : {urdu}"
                    )
        except Exception as e:
            print(f"[retriever] Quran search error: {e}")

    # ── TAFSIR results ────────────────────────────────────
    if query_type in ("tafsir", "general"):
        try:
            res = tafsir_col.query(query_texts=[query], n_results=top_k)
            if res and res["documents"] and res["documents"][0]:
                context_parts.append("\n=== TAFSIR (from local dataset) ===")
                for doc, meta in zip(res["documents"][0], res["metadatas"][0]):
                    surah  = meta.get("surah_name", "")
                    s_num  = meta.get("surah_num", "")
                    a_num  = meta.get("ayah_num", "")
                    source = meta.get("source", "")
                    lang   = meta.get("language", "")
                    context_parts.append(
                        f"\n[{source} ({lang}) — Surah {surah} {s_num}:{a_num}]\n{doc}"
                    )
        except Exception as e:
            print(f"[retriever] Tafsir search error: {e}")

    # ── HADITH results ────────────────────────────────────
    if query_type in ("hadith", "general"):
        try:
            # Fetch more then filter to prefer Sahih/Hasan
            res = hadith_col.query(query_texts=[query], n_results=top_k * 2)
            if res and res["documents"] and res["documents"][0]:
                context_parts.append("\n=== HADITH (from local dataset) ===")
                shown = 0
                for doc, meta in zip(res["documents"][0], res["metadatas"][0]):
                    if shown >= top_k:
                        break
                    grade      = meta.get("grade", "").lower()
                    collection = meta.get("collection", "")
                    chapter    = meta.get("chapter", "")
                    number     = meta.get("number", "")
                    lang       = meta.get("language", "")

                    # prefer verified grades; skip clearly weak hadiths
                    if grade and any(w in grade for w in ["da'if", "daif", "weak", "fabricated"]):
                        continue

                    context_parts.append(
                        f"\n[{collection} #{number} | {chapter} | {lang} | Grade: {grade or 'N/A'}]\n{doc}"
                    )
                    shown += 1
        except Exception as e:
            print(f"[retriever] Hadith search error: {e}")

    if not context_parts:
        return ""

    return "\n".join(context_parts)