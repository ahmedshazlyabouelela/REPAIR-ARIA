"""Agent inbox and deduplication by message ID."""
from __future__ import annotations

from collections import deque
from typing import TYPE_CHECKING

from ..models import Message

if TYPE_CHECKING:
    from .context import AgentContext


class Agent:
    def __init__(self, agent_id):
        self.id = agent_id
        self.inbox: deque[Message] = deque()
        self.seen_messages: set[str] = set()
        self.reason = 'Not started'
        self.on_read=None

    def receive(self, message):
        self.inbox.append(message)

    def messages(self):
        while self.inbox:
            message = self.inbox.popleft()
            duplicate=message.id in self.seen_messages
            if self.on_read: self.on_read(message,duplicate)
            if duplicate:
                continue
            self.seen_messages.add(message.id)
            yield message

    def step(self, ctx: 'AgentContext'):
        raise NotImplementedError
