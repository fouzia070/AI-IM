import requests
import os
from dotenv import load_dotenv

load_dotenv()

key = os.getenv("HADITH_API_KEY", "")

print("=" * 50)
print(f"API Key found: {'YES -> ' + key[:10] + '...' if key else 'NO - KEY IS MISSING!'}")
print("=" * 50)

if not key:
    print("\n❌ Problem: HADITH_API_KEY is not in your .env file")
    print("Fix: Add this line to your .env file:")
    print("     HADITH_API_KEY=your_key_here")
else:
    url = f"https://hadithapi.com/api/hadiths?apiKey={key}&hadithEnglish=anger&status=Sahih&paginate=2"
    print(f"\nCalling API...")
    resp = requests.get(url, timeout=10)
    print(f"Status Code: {resp.status_code}")

    if resp.status_code == 200:
        data = resp.json()
        hadiths = data.get("hadiths", {}).get("data", [])
        print(f"\n✅ SUCCESS! Found {len(hadiths)} hadiths\n")
        for h in hadiths:
            book_slug  = h.get("book", {}).get("bookSlug", "unknown")
            num        = h.get("hadithNumber", "?")
            english    = h.get("hadithEnglish", "")[:80]
            print(f"  Book: {book_slug}")
            print(f"  No. : {num}")
            print(f"  Link: https://sunnah.com/{book_slug.replace('sahih-','').replace('-e','').replace('abu-dawood','abudawud')}:{num}")
            print(f"  Text: {english}...")
            print()
    elif resp.status_code == 401:
        print("❌ INVALID API KEY - Get a new one from hadithapi.com/profile")
    elif resp.status_code == 403:
        print("❌ API KEY MISSING in request")
    else:
        print(f"❌ Error: {resp.text[:300]}")