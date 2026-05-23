"""LLM provider abstraction (anthropic | openai | mimo)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, TypedDict

from .config import Config


class Message(TypedDict):
    role: str
    content: str


class LLM(ABC):
    @abstractmethod
    def chat(self, messages: List[Message]) -> str: ...


class AnthropicLLM(LLM):
    def __init__(self, api_key: str, model: str, temperature: float) -> None:
        from anthropic import Anthropic

        self._client = Anthropic(api_key=api_key)
        self._model = model
        self._temperature = temperature

    def chat(self, messages: List[Message]) -> str:
        system_parts = [m["content"] for m in messages if m["role"] == "system"]
        user_parts = [m for m in messages if m["role"] != "system"]
        resp = self._client.messages.create(
            model=self._model,
            max_tokens=3000,
            temperature=self._temperature,
            system="\n\n".join(system_parts) or None,
            messages=[{"role": m["role"], "content": m["content"]} for m in user_parts],
        )
        parts = []
        for block in resp.content:
            if getattr(block, "type", None) == "text":
                parts.append(block.text)
        return "".join(parts).strip()


class OpenAICompatLLM(LLM):
    def __init__(self, api_key: str, model: str, temperature: float, base_url: str | None = None) -> None:
        from openai import OpenAI

        self._client = OpenAI(api_key=api_key, base_url=base_url) if base_url else OpenAI(api_key=api_key)
        self._model = model
        self._temperature = temperature

    def chat(self, messages: List[Message]) -> str:
        resp = self._client.chat.completions.create(
            model=self._model,
            messages=[{"role": m["role"], "content": m["content"]} for m in messages],
            temperature=self._temperature,
            max_tokens=3000,
        )
        return (resp.choices[0].message.content or "").strip()


def build_llm(cfg: Config) -> LLM:
    if cfg.llm_provider == "anthropic":
        if not cfg.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY required")
        return AnthropicLLM(cfg.anthropic_api_key, cfg.llm_model, cfg.temperature)
    if cfg.llm_provider == "openai":
        if not cfg.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY required")
        return OpenAICompatLLM(cfg.openai_api_key, cfg.llm_model, cfg.temperature)
    if cfg.llm_provider == "mimo":
        if not cfg.mimo_api_key:
            raise RuntimeError("MIMO_API_KEY required")
        return OpenAICompatLLM(cfg.mimo_api_key, cfg.llm_model, cfg.temperature, base_url=cfg.mimo_base_url)
    raise ValueError(f"unknown llm_provider: {cfg.llm_provider}")
