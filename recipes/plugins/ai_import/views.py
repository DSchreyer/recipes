"""``POST /api/plugins/ai-import/from-source/``

One endpoint, two inputs: a URL to crawl, or free text describing a dish. The
answer is the same shape Tandoor's import dialog already consumes, so the
household reviews it in the editor and saves it there.

What this deliberately reuses instead of rebuilding:

* ``AiProvider`` — the space's provider row, which in Atlas points at LiteLLM.
  No second place to configure a model, no key in this plugin.
* ``can_perform_ai_request`` — ``Space.ai_enabled`` and credits, which is the
  per-space off switch the household asked for.
* ``AI_ALLOWED_URLS`` — Tandoor's own guard on a provider URL.
* ``AiCallbackHandler`` — credit and token accounting in ``AiLog``.
* ``recipe-from-source`` response shape — no new frontend.
"""

from __future__ import annotations

import base64
import traceback

import litellm
from cookbook.helper.ai_helper import AiCallbackHandler, can_perform_ai_request
from cookbook.models import AiLog, AiProvider, Recipe
from cookbook.views.api import AiEndpointThrottle
from django.conf import settings
from django.db.models import Q
from django.utils.translation import gettext_lazy as _
from django_scopes import scopes_disabled
from litellm.exceptions import BadRequestError, Timeout as LitellmTimeout
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import prompt, shaping, source
from .images import images_from_html
from .models import settings_for
from .vocabulary import (food_index, food_suggestions, keyword_index,
                         resolve_keywords, space_foods, space_units)

# Enough for a long page plus the schema and rules. Reasoning models spend
# part of this thinking; at 8000 Atlas measured an empty answer with
# finish_reason=length.
MAX_TOKENS = 16000


class ImportRequestSerializer(serializers.Serializer):
    url = serializers.CharField(required=False, allow_blank=True, max_length=2048)
    text = serializers.CharField(required=False, allow_blank=True)
    ai_provider_id = serializers.IntegerField()
    language = serializers.CharField(required=False, default='de', max_length=8)
    # a wish is a text request with constraints: servings, a time budget, a diet,
    # what not to use, what is in the fridge. Empty for a URL import.
    wish = serializers.DictField(required=False)

    def validate(self, attrs):
        if not (attrs.get('url') or '').strip() and not (attrs.get('text') or '').strip():
            raise serializers.ValidationError('URL oder Text angeben')
        return attrs


def completion_model(name: str) -> str:
    """The model string litellm itself accepts for an OpenAI-compatible server.

    Tandoor stores a bare model name on its ``AiProvider`` (``atlas-recipe-global``,
    or ``llama3:8b`` for a local server). ``litellm.completion`` cannot route a
    bare name on its own -- it needs to be told which protocol to speak. The
    alias has no slash and is not a known provider, so it is prefixed with
    ``openai/``, which means "speak the OpenAI chat-completions protocol to the
    ``api_base`` given". Measured 2026-11-13: the bare name raised
    ``LLM Provider NOT provided``; the prefixed name answered through LiteLLM.

    The same measurement also caught a silent side effect: an unqualified name
    made LiteLLM create a Food and a Unit for every ingredient in the request.
    There is a test that counts them.
    """
    if '/' in name:
        return name
    return f'openai/{name}'


def _vocabulary(space) -> dict:
    """Everything the model may choose from, read once per request."""
    keywords = keyword_index(space)
    return {
        'foods': [f.name for f in space_foods(space)],
        'units': [u.name for u in space_units(space)],
        'tags': [k.name for k in keywords.values()],
        'food_index': food_index(space),
        'unit_index': {u.name.casefold().strip(): u for u in space_units(space)},
        'space': space,
    }


class FromSourceView(APIView):
    throttle_classes = [AiEndpointThrottle]
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        serializer = ImportRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'error': True, 'msg': serializer.errors},
                            status=status.HTTP_400_BAD_REQUEST)

        if not can_perform_ai_request(request.space):
            return Response({
                'error': True,
                'msg': _('AI ist für diesen Space ausgeschaltet oder das Guthaben ist aufgebraucht.'),
            }, status=status.HTTP_400_BAD_REQUEST)

        with scopes_disabled():
            provider = (AiProvider.objects
                        .filter(pk=serializer.validated_data['ai_provider_id'])
                        .filter(Q(space=request.space) | Q(space__isnull=True))
                        .first())
        if provider is None:
            return Response({'error': True, 'msg': _('Unbekannter AI-Provider.')},
                            status=status.HTTP_400_BAD_REQUEST)
        if provider.url and provider.url not in settings.AI_ALLOWED_URLS:
            return Response({'error': True, 'msg': f'AI provider URL not allowed: {provider.url}'},
                            status=status.HTTP_400_BAD_REQUEST)

        url = (serializer.validated_data.get('url') or '').strip()
        html = ''
        try:
            if url:
                text, canonical, html = source.source_and_images_from_url(url)
                source_kind = 'url'
            else:
                text, canonical = source.source_from_text(serializer.validated_data['text']), ''
                # with constraints the model has to design the dish, not read one
                source_kind = 'wish' if serializer.validated_data.get('wish') else 'text'
        except source.FetchError as exc:
            return Response({'error': True, 'msg': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        space_settings = settings_for(request.space)
        vocab = _vocabulary(request.space)
        messages = prompt.build_messages(
            text,
            source_kind=source_kind,
            known_foods=vocab['foods'],
            known_units=vocab['units'],
            known_tags=vocab['tags'],
            language=serializer.validated_data.get('language') or 'de',
            custom_prompt=space_settings.custom_prompt,
            wish=serializer.validated_data.get('wish'),
            system_prompt=getattr(space_settings, 'wish_prompt', ''),
        )

        litellm.callbacks = [AiCallbackHandler(request.space, request.user, provider, AiLog.F_FILE_IMPORT)]
        ai_request = {
            'api_key': provider.api_key,
            'model': completion_model(provider.model_name),
            'response_format': {'type': 'json_object'},
            'messages': messages,
            'max_tokens': MAX_TOKENS,
        }
        if provider.url:
            ai_request['api_base'] = provider.url

        try:
            completion = litellm.completion(**ai_request)
        except LitellmTimeout:
            return Response({'error': True, 'msg': _('Die AI hat zu lange gebraucht.')},
                            status=status.HTTP_408_REQUEST_TIMEOUT)
        except BadRequestError as exc:
            return Response({'error': True, 'msg': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            traceback.print_exc()
            return Response({'error': True, 'msg': _('Die AI-Antwort ist fehlgeschlagen.')},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        try:
            answer = shaping.parse_model_answer(completion.choices[0].message.content or '')
        except shaping.ShapeError as exc:
            return Response({'error': True, 'msg': f'Die AI-Antwort war unbrauchbar: {exc}'},
                            status=status.HTTP_422_UNPROCESSABLE_ENTITY)
        answer.setdefault('source_url', canonical)

        keywords, rejected_tags = resolve_keywords(request.space, answer.get('tags') or [])
        warnings: list[str] = []
        try:
            recipe = shaping.to_recipe_payload(
                answer,
                units=vocab['unit_index'],
                foods=vocab['food_index'],
                keywords=keywords,
                warnings=warnings,
                options={
                    'placeholders_enabled': space_settings.placeholders_enabled,
                    'enforce_step_titles': space_settings.enforce_step_titles,
                },
            )
        except shaping.ShapeError as exc:
            return Response({'error': True, 'msg': f'Die AI-Antwort war unbrauchbar: {exc}'},
                            status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        proposed_foods = [i.get('food') or '' for s in answer.get('steps') or []
                          for i in (s.get('ingredients') or []) if not i.get('is_header')]
        duplicates = []
        if canonical:
            with scopes_disabled():
                duplicates = list(Recipe.objects.filter(space=request.space, source_url=canonical)
                                  .values('id', 'name'))

        images = []
        if space_settings.images_enabled and html:
            images = images_from_html(html, canonical or url)

        return Response({
            'recipe': recipe,
            'images': images,
            'duplicates': duplicates,
            'unknown_foods': food_suggestions(request.space, proposed_foods),
            'rejected_tags': rejected_tags,
            'warnings': warnings,
        }, status=status.HTTP_200_OK)


MAX_PHOTOS = 12
MAX_PHOTO_BYTES = 12 * 1024 * 1024


class PhotoBatchView(APIView):
    """``POST /api/plugins/ai-import/photo-batch/`` -- a stack of photos in.

    Two questions arrive with the files: how many recipes are in this stack,
    and which photo belongs to which. ``mode=each`` means one photo is one
    recipe (ten holiday cards, ten dishes); ``mode=one`` means every photo is a
    page of the same one (front and back of a card, a spread over two book
    pages) and they travel in a single request so the model can merge them.

    Nothing is saved. Every group comes back as a draft in the shape the
    editor already uses, and the caller decides per draft. A batch that saves
    itself is how a library fills with half-read recipes nobody looked at.

    One bad photo does not sink the stack: its error is returned in ``errors``
    with the file name, and the other drafts still arrive. Ten photographed
    cards and one blurry one should leave nine recipes to review, not zero.
    """

    throttle_classes = [AiEndpointThrottle]
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        files = request.FILES.getlist('files')
        mode = (request.data.get('mode') or 'each').strip()
        if mode not in ('each', 'one'):
            mode = 'each'
        if not files:
            return Response({'error': True, 'msg': _('Keine Fotos übergeben.')},
                            status=status.HTTP_400_BAD_REQUEST)
        if len(files) > MAX_PHOTOS:
            return Response({'error': True,
                             'msg': f'Zu viele Fotos auf einmal (höchstens {MAX_PHOTOS}).'},
                            status=status.HTTP_400_BAD_REQUEST)

        if not can_perform_ai_request(request.space):
            return Response({
                'error': True,
                'msg': _('AI ist für diesen Space ausgeschaltet oder das Guthaben ist aufgebraucht.'),
            }, status=status.HTTP_400_BAD_REQUEST)

        with scopes_disabled():
            provider = (AiProvider.objects
                        .filter(pk=request.data.get('ai_provider_id') or 0)
                        .filter(Q(space=request.space) | Q(space__isnull=True))
                        .first())
        if provider is None:
            return Response({'error': True, 'msg': _('Unbekannter AI-Provider.')},
                            status=status.HTTP_400_BAD_REQUEST)
        if provider.url and provider.url not in settings.AI_ALLOWED_URLS:
            return Response({'error': True, 'msg': f'AI provider URL not allowed: {provider.url}'},
                            status=status.HTTP_400_BAD_REQUEST)

        groups = [[f] for f in files] if mode == 'each' else [list(files)]
        space_settings = settings_for(request.space)
        vocab = _vocabulary(request.space)
        language = (request.data.get('language') or 'de').strip()[:8] or 'de'

        drafts, errors = [], []
        for group in groups:
            label = group[0].name if len(group) == 1 else f'{len(group)} Fotos'
            urls = []
            for photo in group:
                if not (photo.content_type or '').startswith('image/'):
                    errors.append({'photo': photo.name, 'msg': 'Kein Bild.'})
                    break
                if photo.size > MAX_PHOTO_BYTES:
                    errors.append({'photo': photo.name, 'msg': 'Das Bild ist zu groß (höchstens 12 MB).'})
                    break
                encoded = base64.b64encode(photo.read()).decode()
                urls.append(f'data:{photo.content_type};base64,{encoded}')
            if len(urls) != len(group):
                continue

            messages = prompt.build_image_messages(
                urls,
                known_foods=vocab['foods'],
                known_units=vocab['units'],
                known_tags=vocab['tags'],
                language=language,
                custom_prompt=space_settings.custom_prompt,
            )
            litellm.callbacks = [AiCallbackHandler(request.space, request.user, provider, AiLog.F_FILE_IMPORT)]
            ai_request = {
                'api_key': provider.api_key,
                'model': completion_model(provider.model_name),
                'response_format': {'type': 'json_object'},
                'messages': messages,
                'max_tokens': MAX_TOKENS,
            }
            if provider.url:
                ai_request['api_base'] = provider.url

            try:
                completion = litellm.completion(**ai_request)
                answer = shaping.parse_model_answer(completion.choices[0].message.content or '')
                keywords, rejected_tags = resolve_keywords(request.space, answer.get('tags') or [])
                warnings: list[str] = []
                recipe = shaping.to_recipe_payload(
                    answer,
                    units=vocab['unit_index'],
                    foods=vocab['food_index'],
                    keywords=keywords,
                    warnings=warnings,
                    options={
                        'placeholders_enabled': space_settings.placeholders_enabled,
                        'enforce_step_titles': space_settings.enforce_step_titles,
                    },
                )
            except shaping.ShapeError as exc:
                errors.append({'photo': label, 'msg': f'Unbrauchbare Antwort: {exc}'})
                continue
            except LitellmTimeout:
                errors.append({'photo': label, 'msg': 'Die AI hat zu lange gebraucht.'})
                continue
            except Exception as exc:  # noqa: BLE001 - one photo must not sink the stack
                traceback.print_exc()
                errors.append({'photo': label, 'msg': str(exc)[:200]})
                continue

            drafts.append({
                'photo': label,
                'photos': [f.name for f in group],
                'recipe': recipe,
                'warnings': warnings,
                'rejected_tags': rejected_tags,
            })

        return Response({'mode': mode, 'drafts': drafts, 'errors': errors},
                        status=status.HTTP_200_OK)
