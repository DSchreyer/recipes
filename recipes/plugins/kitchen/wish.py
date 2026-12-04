"""One sentence in, a recipe in the library out.

The planner can only offer what the library holds. A dish that is not there is
the one question the ranking cannot answer, so the day section carries a sentence
box: "Linsen-Dal mit Spinat, 30 Minuten" comes back as a real recipe, tagged, and
lands on that day.

The AI path already exists in ``recipes.plugins.ai_import``. This module calls its
pieces (prompt, shaping, vocabulary, litellm) rather than refactoring the import
dialog to share them: that dialog is the one AI surface the household uses weekly,
the plugin's tests do not run in the deployed image, and a refactor nobody can
verify is worse than thirty duplicated lines.

The call costs ~15 s and ~250 MiB, which is why the container's memory limit went
from 1g to 2g on 2026-12-03: at 1g the same completion killed the process and nginx
answered 502.
"""
from __future__ import annotations

import litellm
from cookbook.helper.ai_helper import AiCallbackHandler
from cookbook.models import AiLog, AiProvider, Recipe
from cookbook.serializer import RecipeSerializer
from django.db.models import Q

from recipes.plugins.ai_import import prompt, shaping, source
from recipes.plugins.ai_import.models import settings_for
from recipes.plugins.ai_import.vocabulary import resolve_keywords
from recipes.plugins.ai_import.views import MAX_TOKENS, _vocabulary, completion_model


class WishError(Exception):
    """The wish could not become a recipe. The message is shown to the cook."""


def provider(space) -> AiProvider | None:
    """The provider the import dialog would pick: the space's own, else the global."""
    return (AiProvider.objects.filter(Q(space=space) | Q(space__isnull=True))
            .order_by("space_id").first())


def draft(space, user, text: str, servings: int = 2, minutes: int | None = None,
          language: str = "de") -> tuple[dict, list[str]]:
    """Ask the model for the dish described in `text`; return the recipe payload.

    `source_kind='wish'` is the import dialog's own name for "there is no page to
    read, design the dish" -- the same flag its constraint form sets.
    """
    text = (text or "").strip()
    if not text:
        raise WishError("Ein Satz fehlt noch.")
    ai = provider(space)
    if ai is None:
        raise WishError("Kein AI-Provider eingerichtet.")
    vocab = _vocabulary(space)
    wish = {"servings": servings}
    if minutes:
        wish["minutes"] = minutes
    messages = prompt.build_messages(
        source.source_from_text(text),
        source_kind="wish",
        known_foods=vocab["foods"],
        known_units=vocab["units"],
        known_tags=vocab["tags"],
        language=language,
        custom_prompt=settings_for(space).custom_prompt,
        wish=wish,
        system_prompt=getattr(settings_for(space), "wish_prompt", ""),
    )
    litellm.callbacks = [AiCallbackHandler(space, user, ai, AiLog.F_FILE_IMPORT)]
    request = {
        "api_key": ai.api_key,
        "model": completion_model(ai.model_name),
        "response_format": {"type": "json_object"},
        "messages": messages,
        "max_tokens": MAX_TOKENS,
    }
    if ai.url:
        request["api_base"] = ai.url
    try:
        completion = litellm.completion(**request)
    except Exception as exc:  # timeout, refused key, dead gateway
        raise WishError(f"Die AI hat nicht geantwortet: {type(exc).__name__}") from exc
    try:
        answer = shaping.parse_model_answer(completion.choices[0].message.content or "")
    except shaping.ShapeError as exc:
        raise WishError(f"Die Antwort war unbrauchbar: {exc}") from exc
    keywords, _rejected = resolve_keywords(space, answer.get("tags") or [])
    warnings: list[str] = []
    try:
        payload = shaping.to_recipe_payload(
            answer,
            units=vocab["unit_index"],
            foods=vocab["food_index"],
            keywords=keywords,
            warnings=warnings,
            options={
                "placeholders_enabled": settings_for(space).placeholders_enabled,
                "enforce_step_titles": settings_for(space).enforce_step_titles,
            },
        )
    except shaping.ShapeError as exc:
        raise WishError(f"Ohne Namen oder Schritte kommt kein Rezept heraus: {exc}") from exc
    return payload, warnings


def save(space, payload: dict, request) -> Recipe:
    """Persist the payload through the same serializer the import dialog posts to.

    Tandoor's nested serializers create a missing Food or Unit by name, so the
    payload's ``{'name': 'Linsen'}`` rows are enough; the scope comes from
    ``request.space``, which is set for every /api/ path.
    """
    request.space = space
    serializer = RecipeSerializer(data=payload, context={"request": request})
    if not serializer.is_valid():
        raise WishError(f"Das Rezept war unvollständig: {serializer.errors}")
    return serializer.save(created_by=request.user)
