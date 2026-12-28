"""Deterministic delivery of agent messages."""
from __future__ import annotations

import copy
import heapq
import random
from dataclasses import asdict

from .models import Config, Message
from .protocol import Conversations, FEEDBACK


class MessageBus:
    def __init__(self, config: Config):
        self.config = config
        self.rng = random.Random(config.seed + 1009)
        self.queue: list[tuple[int, int, Message]] = []
        self.message_counter = 0
        self.queue_counter = 0
        self.conversations = Conversations()
        self.feedback_rng = random.Random(config.seed + 3049)
        self.faults = {}
        self.injected = set()
        self.rows = {}
        self.sent = 0
        self.delivered = 0
        self.duplicates = 0
        self.log: list[dict] = []

    def send(self, tick, sender, receiver, kind, payload):
        self.message_counter += 1
        uid = f'msg-{self.message_counter:06d}'
        message = Message(uid, sender, receiver, kind, tick, copy.deepcopy(payload),
                          **self.conversations.envelope(uid,sender,receiver,kind,payload))
        rng = self.feedback_rng if kind in FEEDBACK else self.rng
        delay = rng.randint(1, self.config.max_message_delay)
        force_copy = False
        if kind == 'BID':
            if self.faults.get('late_bid') and 'late' not in self.injected:
                self.injected.add('late')
                delay = max(delay, self.conversations.deadlines[payload['auction_id']]+2-tick)
            elif self.faults.get('duplicate_bid') and 'duplicate' not in self.injected:
                self.injected.add('duplicate')
                force_copy = True
        self._enqueue(tick + delay, message)
        self.sent += 1
        row = {**asdict(message), 'deliver_tick':tick+delay, 'deliveries':[]}
        self.log.append(row)
        self.rows[uid] = row
        if rng.random() < self.config.duplicate_rate or force_copy:
            self._enqueue(tick + delay + 1, message)
            self.duplicates += 1
        return message.id

    def _enqueue(self, tick, message):
        self.queue_counter += 1
        heapq.heappush(self.queue, (tick, self.queue_counter, message))

    def deliver(self, tick):
        ready = []
        while self.queue and self.queue[0][0] <= tick:
            _, _, msg = heapq.heappop(self.queue)
            row = self.rows[msg.id]
            row['deliveries'].append({'tick':tick, 'duplicate':bool(row['deliveries'])})
            ready.append(msg)
            self.delivered += 1
        return ready
