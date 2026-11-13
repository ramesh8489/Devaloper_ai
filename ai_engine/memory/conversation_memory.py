"""Conversation memory interface for context windowing and future LangGraph persistence."""

from __future__ import annotations

from dataclasses import dataclass, field

from ai_engine.providers.base import ChatMessage


@dataclass
class ConversationMemoryManager:
    """Maintains bounded conversation history without mutating external storage directly."""

    max_messages: int = 30
    system_prompt: str = ""
    _history: list[ChatMessage] = field(default_factory=list)

    def add_message(self, role: str, content: str) -> None:
        self._history.append(ChatMessage(role=role, content=content))
        if len(self._history) > self.max_messages:
            self._history = self._history[-self.max_messages :]

    def build_messages(self, extra_messages: list[ChatMessage] | None = None) -> list[ChatMessage]:
        messages: list[ChatMessage] = []
        if self.system_prompt:
            messages.append(ChatMessage(role="system", content=self.system_prompt))
        messages.extend(self._history)
        if extra_messages:
            messages.extend(extra_messages)
        return messages

    def clear(self) -> None:
        self._history.clear()

