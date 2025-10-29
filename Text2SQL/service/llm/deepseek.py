from __future__ import annotations

from typing import Any

import httpx

from ..config import get_settings


class DeepSeekClient:
    def __init__(self) -> None:
        self._settings = get_settings()
        self._client = httpx.Client(
            base_url=self._settings.deepseek_base_url,
            timeout=self._settings.request_timeout,
            headers={
                "Authorization": f"Bearer {self._settings.deepseek_api_key}",
                "Content-Type": "application/json",
            },
        )

    def complete(self, messages: list[dict[str, str]]) -> str:
        payload: dict[str, Any] = {
            "model": self._settings.deepseek_model,
            "messages": messages,
            "temperature": 0.0,
        }
        response = self._client.post("/chat/completions", json=payload)
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"]

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "DeepSeekClient":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
