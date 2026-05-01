from flask import Flask, request, jsonify
from flask_cors import CORS
from firebase_admin import auth as admin_auth, credentials
from ai.chains import run_agent
import firebase_admin
import os
from dotenv import load_dotenv

load_dotenv()

# ── Initialize Firebase Admin SDK ─────────────────────────
if not firebase_admin._apps:
    key_path = os.getenv("FIREBASE_KEY_PATH")
    if not key_path:
        raise RuntimeError("FIREBASE_KEY_PATH is not set in your .env file!")
    cred = credentials.Certificate(key_path)
    firebase_admin.initialize_app(cred)

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}}, supports_credentials=True)


def verify_token(req):
    """Extract and verify Firebase ID token from Authorization header."""
    auth_header = req.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header.replace("Bearer ", "").strip()
    try:
        decoded = admin_auth.verify_id_token(token)
        return decoded  # contains uid, email, etc.
    except Exception:
        return None


@app.route("/ask", methods=["POST"])
def ask():
    if request.method == "OPTIONS":
        response = jsonify({})
        response.headers.add("Access-Control-Allow-Origin", "*")
        response.headers.add("Access-Control-Allow-Headers", "Content-Type, Authorization")
        response.headers.add("Access-Control-Allow-Methods", "POST, OPTIONS")
        return response, 200
    # ── Step 1: Verify Firebase token ──────────────────────
    decoded_token = verify_token(request)
    if not decoded_token:
        return jsonify({"error": "Unauthorized. Please log in."}), 401

    # ── Step 2: Parse request body ─────────────────────────
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "Invalid JSON body."}), 400

    query = data.get("query", "").strip()
    if not query:
        return jsonify({"error": "Query cannot be empty."}), 400

    # Use Firebase UID as unique session_id per user
    session_id = decoded_token.get("uid", "default_session")

    # Optional: verified Quran verse context sent from frontend
    quran_context = data.get("quran_context", "").strip()

    # ── Step 3: Run AI agent ───────────────────────────────
    try:
        result = run_agent(query, session_id=session_id, quran_context=quran_context)
    except Exception as e:
        print(f"[ERROR] run_agent failed: {e}")
        return jsonify({
            "answer":       "Sorry, an error occurred while processing your request. Please try again.",
            "queryType":    "general",
            "contextFound": False,
            "sunnahLinks":  [],
            "hadithCount":  0
        }), 500

    # ── Step 4: Return full result ─────────────────────────
    return jsonify({
        "answer":       result["answer"],
        "queryType":    result["query_type"],
        "contextFound": result["context_found"],
        "sunnahLinks":  result.get("sunnah_links", []),
        "hadithCount":  result.get("hadith_count", 0)
    })


@app.route("/health", methods=["GET"])
def health():
    """Simple health-check endpoint."""
    return jsonify({"status": "ok"}), 200


if __name__ == "__main__":
    app.run(debug=True, port=5000, use_reloader=False)