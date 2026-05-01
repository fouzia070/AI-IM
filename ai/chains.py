# ai/chains.py
# ═══════════════════════════════════════════════════════════
#  AGENT WORKFLOW
#  ─────────────────────────────────────────────────────────
#  Step 1 → Agent classifies query LOCALLY (zero API calls)
#  Step 2 → Agent retrieves reference from ChromaDB
#  Step 3 → Agent sends reference + query to Groq (explanation only)
#  Step 4 → Agent formats Groq's raw response
#  Step 5 → Agent returns clean, structured answer to user
# ═══════════════════════════════════════════════════════════

import re
from langchain_core.runnables.history import RunnableWithMessageHistory
from langchain_core.chat_history import InMemoryChatMessageHistory
from ai.llm import get_llm
from ai.prompts import get_prompt_by_type
from utils.retriever import retrieve

# ── per-user in-memory chat history ───────────────────────
chat_histories: dict = {}

def get_session_history(session_id: str) -> InMemoryChatMessageHistory:
    if session_id not in chat_histories:
        chat_histories[session_id] = InMemoryChatMessageHistory()
    return chat_histories[session_id]


# ═══════════════════════════════════════════════════════════
# STEP 1 — LOCAL AGENT CLASSIFIER  (NO Groq, NO API call)
# ═══════════════════════════════════════════════════════════
# The agent itself decides the query type using keyword rules.
# Groq is NEVER used here — this is the agent's own intelligence.

TAFSIR_KEYWORDS = [
    # Quran direct references
    "quran", "surah", "surat", "ayah", "ayat", "verse", "verses",
    "chapter", "juz", "para", "parah",
    # Tafsir / translation words
    "tafsir", "tafseer", "translation", "translate", "meaning of",
    "what does", "explain ayah", "explain verse", "explain surah",
    # Arabic surah names (common ones)
    "fatiha", "baqara", "imran", "nisa", "maidah", "anam", "araf",
    "tawba", "yunus", "hud", "yusuf", "kahf", "maryam", "yasin",
    "rahman", "waqia", "mulk", "ikhlas", "falaq", "nas", "fajr",
    "duha", "inshirah", "asr", "kawthar", "nasr", "lahab",
    # Urdu equivalents
    "قرآن", "سورہ", "آیت", "ترجمہ", "تفسیر",
]

HADITH_KEYWORDS = [
    # Hadith direct references
    "hadith", "hadees", "hadeeth", "sunnah", "sunnat",
    "prophet said", "prophet told", "rasool", "rasul",
    "prophet muhammad", "nabi", "messenger",
    "bukhari", "muslim", "tirmidhi", "abu dawud", "nasai",
    "ibn majah", "muwatta", "sahih", "hasan", "daif",
    "narrated", "reported", "companions", "sahaba",
    # Common hadith topic words
    "prayer", "salah", "salat", "fasting", "sawm", "zakat",
    "hajj", "charity", "kindness", "parents", "neighbours",
    # Urdu equivalents
    "حدیث", "سنت", "نبی", "رسول", "صحابہ",
]


def classify_query(user_input: str) -> str:
    """
    AGENT's local classifier — no API, no Groq.

    Logic:
      1. Lowercase the input
      2. Count how many tafsir keywords match
      3. Count how many hadith keywords match
      4. Whichever has more matches wins
      5. If tied or zero matches → 'general'

    This is the AGENT's own decision-making — not outsourced to any LLM.
    """
    text = user_input.lower()

    tafsir_score = sum(1 for kw in TAFSIR_KEYWORDS if kw in text)
    hadith_score = sum(1 for kw in HADITH_KEYWORDS if kw in text)

    if tafsir_score == 0 and hadith_score == 0:
        query_type = "general"
    elif tafsir_score > hadith_score:
        query_type = "tafsir"
    elif hadith_score > tafsir_score:
        query_type = "hadith"
    else:
        # Tie — whichever keyword appears first in the sentence wins
        first_tafsir = min(
            (text.find(kw) for kw in TAFSIR_KEYWORDS if kw in text),
            default=9999
        )
        first_hadith = min(
            (text.find(kw) for kw in HADITH_KEYWORDS if kw in text),
            default=9999
        )
        query_type = "tafsir" if first_tafsir <= first_hadith else "hadith"

    print(f"[AGENT] classify_query → '{query_type}' "
          f"(tafsir_score={tafsir_score}, hadith_score={hadith_score})")
    return query_type


# ═══════════════════════════════════════════════════════════
# STEP 4 — AGENT FORMATTER
# ═══════════════════════════════════════════════════════════
# After Groq returns raw text, the agent cleans and structures it.
# Groq's job was ONLY to explain — the agent handles presentation.

def format_response(raw: str) -> str:
    """
    Agent post-processes Groq's raw output:
    - Removes leaked model tags
    - Normalises bullet points to '-'
    - Ensures blank line before every heading
    - Collapses excess blank lines
    - Cleans up horizontal rules
    - Strips trailing spaces per line
    """
    text = raw.strip()

    # Remove any leaked LLM prompt tags (e.g. from LLaMA models)
    text = re.sub(r"\[/?INST\]|<</?SYS>>", "", text)

    # Normalize bullet styles: * and • → -
    text = re.sub(r"^\* ", "- ", text, flags=re.MULTILINE)
    text = re.sub(r"^• ", "- ", text, flags=re.MULTILINE)

    # Ensure a blank line before every ## or ### heading
    text = re.sub(r"(?<!\n)\n(#{1,3} )", r"\n\n\1", text)

    # Ensure horizontal rules are on their own line with spacing
    text = re.sub(r"(?<!\n)(---)", r"\n\n\1", text)
    text = re.sub(r"(---)\n(?!\n)", r"\1\n\n", text)

    # Collapse 3+ blank lines → exactly 2
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Strip trailing whitespace from every line
    lines = [line.rstrip() for line in text.splitlines()]
    text = "\n".join(lines)

    return text.strip()


# ═══════════════════════════════════════════════════════════
# MAIN AGENT PIPELINE
# ═══════════════════════════════════════════════════════════

def run_agent(user_input: str,
              session_id: str = "default_session",
              quran_context: str = "") -> dict:
    """
    Full agent pipeline — 5 steps, only step 3 uses Groq:

    Step 1 → Agent classifies query type locally (tafsir/hadith/general)
    Step 2 → Agent retrieves matching reference from ChromaDB
    Step 3 → Agent sends reference + query to Groq (explanation only)
    Step 4 → Agent formats the raw Groq response
    Step 5 → Agent returns structured result to app.py
    """

    # ── STEP 1: Agent classifies locally ──────────────────
    query_type = classify_query(user_input)

    # ── STEP 2: Agent retrieves from ChromaDB ─────────────
    # Only the collection matching the query type is searched:
    #   tafsir  → quran + tafsir collections
    #   hadith  → hadith collection only
    #   general → all three collections
    local_context = retrieve(user_input, query_type, top_k=4)
    print(f"[AGENT] ChromaDB retrieval → context found: {bool(local_context)}")

    # Merge with any verified Quran context sent from frontend
    # (frontend sends live ayah text when user mentions a specific surah)
    if quran_context and local_context:
        context = quran_context + "\n\n" + local_context
    elif quran_context:
        context = quran_context
    elif local_context:
        context = local_context
    else:
        context = (
            "No specific reference found in dataset. "
            "Answer from your Islamic knowledge."
        )

    context_found = bool(local_context or quran_context)

    # ── STEP 3: Send reference to Groq for explanation ────
    # Groq's ONLY job: take the retrieved reference material
    # and produce a rich, warm, explanatory response.
    # All routing logic was done by the agent — not Groq.
    prompt = get_prompt_by_type(query_type)
    llm    = get_llm()
    chain  = prompt | llm

    chain_with_history = RunnableWithMessageHistory(
        chain,
        get_session_history,
        input_messages_key="user_input",
        history_messages_key="chat_history"
    )

    invoke_payload: dict = {
        "user_input": user_input,
        "context":    context,
    }

    # general prompt needs hadith_context placeholder
    if query_type == "general":
        invoke_payload["hadith_context"] = (
            local_context if local_context
            else "No verified hadith context — answer from your knowledge."
        )

    print(f"[AGENT] Sending to Groq for explanation (session={session_id})...")
    response = chain_with_history.invoke(
        invoke_payload,
        config={"configurable": {"session_id": session_id}}
    )

    # ── STEP 4: Agent formats the response ────────────────
    # Groq returned raw markdown — agent cleans and structures it
    formatted_answer = format_response(response.content)
    print(f"[AGENT] Response formatted — {len(formatted_answer)} chars")

    # ── STEP 5: Return to app.py ──────────────────────────
    return {
        "answer":        formatted_answer,
        "query_type":    query_type,
        "context_found": context_found,
        "sunnah_links":  [],
        "hadith_count":  0,
    }