from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class GeminiClient:
    """Small optional Gemini wrapper for replacing heuristic agents later."""

    model: str = "gemini-2.5-flash"

    def generate(self, prompt: str) -> str:
        try:
            from google import genai
        except Exception as exc:
            raise RuntimeError("google-genai is not installed") from exc

        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise RuntimeError("Set GEMINI_API_KEY or GOOGLE_API_KEY")

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(model=self.model, contents=prompt)
        return (response.text or "").strip()
