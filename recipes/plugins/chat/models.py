"""A conversation with the kitchen, kept.

The chat is one POST per turn and the model gets the last few turns back as
context, so the conversation has to live somewhere. It lives here and not in
the browser: a reload, a phone in the kitchen and the laptop at the desk are the
same conversation, and *"was hatten wir gestern besprochen"* is answerable.

Nothing here is a cache of the library. Messages hold text, the cards the tools
produced (ids included) and what the tools did, so a reopened conversation
shows the same dishes it showed when it was asked.
"""

from __future__ import annotations

import uuid

from django.db import models


def new_key() -> str:
    return uuid.uuid4().hex


class ChatSession(models.Model):
    space = models.ForeignKey('cookbook.Space', on_delete=models.CASCADE,
                              related_name='chat_sessions')
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE,
                             related_name='chat_sessions')
    key = models.CharField(max_length=32, unique=True, default=new_key, editable=False)
    title = models.CharField(max_length=120, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('-updated_at',)

    def __str__(self) -> str:
        return self.title or self.key


class ChatMessage(models.Model):
    """One turn. ``role`` is 'user' or 'assistant'."""

    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE,
                                related_name='messages')
    role = models.CharField(max_length=16)
    content = models.TextField(blank=True, default='')
    # The dishes the tools returned, in the order they were found. The page
    # draws them under the text; a reopened turn draws the same tiles.
    cards = models.JSONField(default=list, blank=True)
    # What was called and what came back, in one line each: the answer is
    # readable without it, the trace is how a wrong answer gets diagnosed.
    steps = models.JSONField(default=list, blank=True)
    tokens = models.IntegerField(default=0)
    cost = models.FloatField(default=0.0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('id',)
