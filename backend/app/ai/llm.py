import hashlib
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

# --- Where things live ---
BACKEND_DIR = Path(__file__).resolve().parents[2]
CACHE_DIR = Path(__file__).resolve().parents[3] / "data" / "cache"

load_dotenv(BACKEND_DIR / ".env")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def _get_client():
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is missing. Add it to backend/.env")
    return genai.Client(api_key=key)


def _cache_path(system, prompt):
    raw = MODEL + "||" + system + "||" + prompt
    name = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{name}.json"


    
def ask_json(prompt, system=""):
    """Send a prompt to Gemini and return its JSON response."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = _cache_path(system, prompt)

    # 1. Try to use the cached response.
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            path.unlink(missing_ok=True)

    # 2. Ask Gemini if no valid cache exists.
    client = _get_client()
    response = None

    for attempt in range(5):
        try:
            response = client.models.generate_content(
                model=MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system or None,
                    response_mime_type="application/json",
                ),
            )
            break

        except Exception as e:
            msg = str(e)

            if "PerDay" in msg:
                raise RuntimeError(
                    "Daily free quota used up for this model. "
                    "Switch GEMINI_MODEL or use another key."
                ) from e

            temporary = (
                "503" in msg or "429" in msg or "UNAVAILABLE" in msg
            )

            if temporary and attempt < 4:
                wait = 2 ** attempt * 3
                print(f"AI busy, retrying in {wait}s... ({attempt + 1}/5)")
                time.sleep(wait)
            else:
                raise

    # 3. Validate the AI response.
    text = (response.text or "").strip()

    if not text:
        raise RuntimeError("Gemini returned an empty response.")

    text = text.replace("```json", "").replace("```", "").strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise RuntimeError("Gemini returned invalid JSON.") from e

    # 4. Save valid response in cache.
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    return data



if __name__ == "__main__":
    result = ask_json(
        "Return JSON with keys 'word' and 'language' for the word 'namaste'.",
        system="You answer only with JSON.",
    )
    print(result)