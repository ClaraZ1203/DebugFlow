import os
import sys
from pathlib import Path


def load_env_file(env_file: Path) -> None:
    if not env_file.exists():
        return

    for raw_line in env_file.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def main() -> int:
    env_path = Path(__file__).parent / ".env"
    load_env_file(env_path)

    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        print("FAIL: Missing API key.")
        print("Set GEMINI_API_KEY (or GOOGLE_API_KEY) in environment")
        print("or create scripts/.env with one of these keys.")
        return 1

    try:
        from google import genai
    except Exception:
        print("FAIL: google-genai is not installed.")
        print("Install with: pip install google-genai")
        return 1

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents="Reply with exactly: OK",
            # contents="whats your model?",
        )

        text = (response.text or "").strip()
        print(f"SUCCESS: gemini-2.5-flash responded: {text}")
        return 0
    except Exception as exc:
        print(f"FAIL: gemini-2.5-flash request failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
