"""``POST /api/plugins/chat/turn/`` — one question, one answer.

The page keeps the conversation key and sends only the new sentence: the
context lives in ``ChatSession``/``ChatMessage``, so a reload, a second device
and a wrong answer all look at the same thing. Nothing here renders HTML —
the Vue page draws the reply and the cards.
"""

from __future__ import annotations

import json

from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from recipes.plugins.kitchen.views import _active_space

from . import engine
from .models import ChatSession

MAX_TEXT = 2000


def _session_payload(session: ChatSession | None) -> dict:
    if session is None:
        return {'session': '', 'messages': []}
    return {
        'session': session.key,
        'messages': [{'role': m.role, 'text': m.content, 'cards': m.cards, 'steps': m.steps,
                      'created': m.created_at.isoformat()}
                     for m in session.messages.order_by('id')],
    }


@method_decorator(csrf_exempt, name='dispatch')
class TurnView(View):
    def post(self, request):
        if not request.user.is_authenticated:
            return JsonResponse({'ok': False, 'message': 'Nicht angemeldet.'}, status=403)
        space = _active_space(request.user)
        if space is None:
            return JsonResponse({'ok': False, 'message': 'Kein Haushalt zugeordnet.'}, status=403)
        try:
            body = json.loads(request.body or b'{}')
        except ValueError:
            return JsonResponse({'ok': False, 'message': 'Kein JSON.'}, status=400)
        text = str(body.get('text') or '').strip()[:MAX_TEXT]
        if not text:
            return JsonResponse({'ok': False, 'message': 'Keine Frage.'}, status=400)
        try:
            result = engine.answer(space, request.user, text,
                                   str(body.get('session') or ''), request=request)
        except Exception as exc:  # the page must show a sentence, not a 500 page
            return JsonResponse({'ok': False,
                                 'message': f'Der Chat ist gescheitert ({type(exc).__name__}).'},
                                status=500)
        result['ok'] = True
        return JsonResponse(result)


@method_decorator(csrf_exempt, name='dispatch')
class SessionView(View):
    """GET restores a conversation; POST with ``new`` starts a clean one."""

    def get(self, request):
        if not request.user.is_authenticated:
            return JsonResponse({'ok': False, 'message': 'Nicht angemeldet.'}, status=403)
        space = _active_space(request.user)
        key = (request.GET.get('session') or '').strip()
        session = None
        if key:
            session = ChatSession.objects.filter(key=key, space=space,
                                                 user=request.user).first()
        elif space is not None:
            session = (ChatSession.objects.filter(space=space, user=request.user,
                                                  messages__isnull=False)
                       .distinct().order_by('-updated_at').first())
        payload = _session_payload(session)
        payload['ok'] = True
        return JsonResponse(payload)

    def post(self, request):
        if not request.user.is_authenticated:
            return JsonResponse({'ok': False, 'message': 'Nicht angemeldet.'}, status=403)
        payload = {'ok': True, 'session': '', 'messages': []}
        return JsonResponse(payload)
