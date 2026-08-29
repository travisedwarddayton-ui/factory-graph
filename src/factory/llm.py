"""Shared OpenAI-compatible LLM client (the local vLLM endpoint). temperature 0 for determinism.
Endpoint/model overridable via env. Kept tiny and dependency-light so any node can import it."""
from __future__ import annotations

import os

import requests

BASE = os.environ.get("FACTORY_LLM_BASE", "http://localhost:8000/v1")
MODEL = os.environ.get("FACTORY_LLM_MODEL", "qwen3-30b")


class OpenAICompatLLM:
    def complete(self, system: str, user: str) -> str:
        resp = requests.post(f"{BASE}/chat/completions", timeout=600, json={
            "model": MODEL, "temperature": 0, "max_tokens": 5000,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
        })
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]
