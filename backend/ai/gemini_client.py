"""Google Gen AI SDK client wrapper for PANOPTIS (lazy-loaded for fast startup)."""

import os


class GeminiClientError(RuntimeError):
    """Raised when Gemini API is unconfigured or fails."""


class GeminiClient:
    """Thin wrapper around the official google-genai Client."""

    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = (api_key or os.getenv("GEMINI_API_KEY") or "").strip()
        self.model = (model or os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()
        if not self.api_key:
            raise GeminiClientError(
                "GEMINI_API_KEY is not configured. Please add it to .env or Settings."
            )
        # Lazy import avoids ~2s cold startup penalty when AI is not yet used
        from google import genai

        self._client = genai.Client(api_key=self.api_key)

    def generate(
        self,
        contents: list,
        tools: list | None = None,
        system_instruction: str | None = None,
    ):
        """Call Gemini generate_content with optional tools and system instruction."""
        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=tools,
            temperature=0.2,
        )
        try:
            return self._client.models.generate_content(
                model=self.model,
                contents=contents,
                config=config,
            )
        except Exception as exc:
            raise GeminiClientError(f"Gemini API request failed: {exc}") from exc

    def test_connection(self) -> dict:
        """Verify API key and model connectivity with a minimal prompt."""
        try:
            resp = self._client.models.generate_content(
                model=self.model,
                contents="Reply with OK.",
            )
            text = (resp.text or "").strip()
            return {
                "ok": True,
                "model": self.model,
                "message": f"Connected to {self.model} (response: {text[:40]}).",
            }
        except Exception as exc:
            return {
                "ok": False,
                "model": self.model,
                "message": f"Connection failed: {exc}",
            }
