"""Legt an: der Import-Weg der Sammlung, dann der Speicherweg der Küche.

Creating a recipe is not a second import pipeline. ``kitchen.wish`` already
turns one sentence into a payload through ``ai_import``'s prompt and shaping and
saves it through Tandoor's own ``RecipeSerializer``; a page is read by
``ai_import.source`` and shaped by the same code. This module only adds the two
things the chat needs on top: a page counts as a source, and a photo gets
attached.

What it never does: change an existing recipe. Every write here creates a new
one, so a wrong answer leaves a dish to delete, not a dinner that no longer
exists.
"""

from __future__ import annotations

import uuid
from io import BytesIO

import litellm
import requests
from django.core.files import File

from cookbook.helper.ai_helper import AiCallbackHandler
from cookbook.helper.image_processing import handle_image
from cookbook.models import AiLog
from recipes.plugins.ai_import import prompt, shaping, source
from recipes.plugins.ai_import.images import images_from_html
from recipes.plugins.ai_import.models import settings_for
from recipes.plugins.ai_import.vocabulary import resolve_keywords
from recipes.plugins.ai_import.views import MAX_TOKENS, _vocabulary, completion_model
from recipes.plugins.kitchen import wish

from . import web

MAX_IMAGE_BYTES = 12 * 1024 * 1024


class CookError(RuntimeError):
    """The dish could not be built. The message is shown to the cook."""


def save(space, payload: dict, request):
    """The kitchen's own save path: Tandoor's serializer, scoped to the space."""
    try:
        return wish.save(space, payload, request)
    except wish.WishError as exc:
        raise CookError(str(exc)) from exc


def from_text(space, user, beschreibung: str, portionen: int = 2,
              minuten: int | None = None) -> tuple[dict, list[str]]:
    """A dish that is not in the library yet, designed by the import prompt."""
    try:
        return wish.draft(space, user, beschreibung, servings=max(1, int(portionen or 2)),
                          minutes=minuten)
    except wish.WishError as exc:
        raise CookError(str(exc)) from exc


def from_url(space, user, url: str) -> tuple[dict, list[str], list[str]]:
    """A page as a recipe: fetch, read, shape — the import dialog's own path.

    The model call repeats ``wish.draft``'s twenty lines instead of sharing them,
    because the two differ in one argument (``source_kind``) and in what they
    return: this one also hands back the page's photo candidates.
    """
    try:
        text, canonical, html = source.source_and_images_from_url(url)
    except source.FetchError as exc:
        raise CookError(str(exc)) from exc
    ai = wish.provider(space)
    if ai is None:
        raise CookError('Kein AI-Provider eingerichtet.')
    space_settings = settings_for(space)
    vocab = _vocabulary(space)
    messages = prompt.build_messages(
        text,
        source_kind='url',
        known_foods=vocab['foods'],
        known_units=vocab['units'],
        known_tags=vocab['tags'],
        language='de',
        custom_prompt=space_settings.custom_prompt,
        system_prompt=getattr(space_settings, 'wish_prompt', ''),
    )
    litellm.callbacks = [AiCallbackHandler(space, user, ai, AiLog.F_FILE_IMPORT)]
    request_body = {
        'api_key': ai.api_key,
        'model': completion_model(ai.model_name),
        'response_format': {'type': 'json_object'},
        'messages': messages,
        'max_tokens': MAX_TOKENS,
    }
    if ai.url:
        request_body['api_base'] = ai.url
    try:
        completion = litellm.completion(**request_body)
    except Exception as exc:  # timeout, refused key, dead gateway
        raise CookError(f'Die AI hat nicht geantwortet: {type(exc).__name__}') from exc
    try:
        answer = shaping.parse_model_answer(completion.choices[0].message.content or '')
    except shaping.ShapeError as exc:
        raise CookError(f'Die Antwort war unbrauchbar: {exc}') from exc
    answer.setdefault('source_url', canonical)
    keywords, _rejected = resolve_keywords(space, answer.get('tags') or [])
    warnings: list[str] = []
    try:
        payload = shaping.to_recipe_payload(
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
        raise CookError(f'Ohne Namen oder Schritte kommt kein Rezept heraus: {exc}') from exc
    images = images_from_html(html or '', canonical or url) if space_settings.images_enabled else []
    return payload, warnings, images


def attach_image(recipe, request, url: str) -> bool:
    """Download a photo and store it the way an import would.

    ``handle_image`` is upstream's own conversion — it shrinks the file and
    normalises the type — and ``import_recipe_image`` in the integrations names
    the file ``<uuid>_<pk>``, which is what the media sweep expects to find.
    """
    url = (url or '').strip()
    if not url.lower().startswith(('http://', 'https://')):
        return False
    try:
        response = requests.get(url, headers=web.HEADERS, timeout=web.TIMEOUT, stream=True)
        if response.status_code != 200:
            return False
        data = response.raw.read(MAX_IMAGE_BYTES + 1, decode_content=True)
    except requests.exceptions.RequestException:
        return False
    if not data or len(data) > MAX_IMAGE_BYTES:
        return False
    kind = (response.headers.get('Content-Type') or '').split(';')[0].lower()
    suffix = {'image/png': '.png', 'image/webp': '.webp'}.get(kind, '.jpg')
    try:
        converted = handle_image(request, File(BytesIO(data), name='image'), filetype=suffix)
        if converted is None:  # not a picture Pillow can read
            return False
        recipe.image = File(converted, name=f'{uuid.uuid4()}_{recipe.pk}{suffix}')
        recipe.save()
    except Exception:  # a photo is not worth losing the recipe over
        return False
    return True
