import os
from dotenv import load_dotenv

load_dotenv()

# ─── Groq AI ──────────────────────────────────────────────────
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
MODEL_NAME   = "llama-3.3-70b-versatile"
APP_NAME     = "AI Islamic Mentor"

# ─── Firebase ─────────────────────────────────────────────────
FIREBASE_API_KEY             = os.getenv("FIREBASE_API_KEY")
FIREBASE_AUTH_DOMAIN         = os.getenv("FIREBASE_AUTH_DOMAIN")
FIREBASE_PROJECT_ID          = os.getenv("FIREBASE_PROJECT_ID")
FIREBASE_STORAGE_BUCKET      = os.getenv("FIREBASE_STORAGE_BUCKET")
FIREBASE_MESSAGING_SENDER_ID = os.getenv("FIREBASE_MESSAGING_SENDER_ID")
FIREBASE_APP_ID              = os.getenv("FIREBASE_APP_ID")
FIREBASE_KEY_PATH            = "firebase/firebase-key.json"