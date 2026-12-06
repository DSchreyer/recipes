"""Everything the chat may look at, built once.

Every tool answers a question about the same library, so every tool needs the
same facts: name, photo, times, rating, the axes, the ingredient names and the
nutrition per portion. Building that once per space and keeping it for two
minutes is what makes a five-round tool loop affordable — 281 recipes with
their ingredients cost ~0.6 s, and a turn that calls three tools must not pay
it three times.

The numbers are not re-derived here. ``plan._nutrition`` already sums the food
properties per portion and knows the FD unit; ``plan._axes`` already knows which
axis a keyword belongs to. This module only adds what a search needs (the
ingredient names, the creation date, the plain description).
"""

from __future__ import annotations

from django.core.cache import cache
from django.db.models import Prefetch

from cookbook.models import Property, Recipe
from recipes.plugins.kitchen import plan as kplan

CACHE_SECONDS = 120

# `Ernaehrung` and `Ernährung` are one axis; a second spelling must not read as
# a second question.
AXIS_ALIASES = {
    "Ernährung": "Ernaehrung",
    "Rezepttypen": "Rezepttyp",
    "Kategorien": "Rezeptkategorie",
}

GENERAL = "Grundlagen"


def _axes_of(names: set[str]) -> dict[str, list[str]]:
    """`Herkunft::Italien::Latium` -> {'Herkunft': ['Latium']}, one value per path.

    The tree is flat: the parent and the leaf are two rows, and the deepest
    segment is the answer to the cook's question. Same rule as `plan._axes`,
    but keeping every axis instead of the five a card shows.
    """
    out: dict[str, set[str]] = {}
    for name in names:
        if "::" not in name:
            continue
        head, _, rest = name.partition("::")
        if not rest:
            continue
        out.setdefault(AXIS_ALIASES.get(head, head), set()).add(rest.split("::")[-1])
    return {axis: sorted(values) for axis, values in sorted(out.items())}


def _build(space) -> list[dict]:
    conversions = kplan._conversions()
    ratings = kplan._ratings(space)
    last = kplan._last_cooked(space)
    recipes = (Recipe.objects.filter(space=space)
               .prefetch_related("keywords",
                                 "steps__ingredients__unit",
                                 Prefetch("steps__ingredients__food__properties",
                                          queryset=Property.objects.select_related("property_type")))
               .order_by("name"))
    rows: list[dict] = []
    for recipe in recipes:
        names = {k.name for k in recipe.keywords.all()}
        foods: list[str] = []
        steps_text: list[str] = []
        for step in recipe.steps.all():
            steps_text.append(" ".join(filter(None, (step.name, step.instruction))))
            for item in step.ingredients.all():
                if item.is_header or item.food is None:
                    continue
                if item.food.name not in foods:
                    foods.append(item.food.name)
        types = sorted({n.split("::")[-1] for n in names if n.startswith(kplan.TYPE_PREFIXES)})
        axes = _axes_of(names)
        rating, count = ratings.get(recipe.pk, (None, 0))
        nutrition = kplan._nutrition(recipe, conversions)
        rows.append({
            "id": recipe.pk,
            "name": recipe.name,
            "image": recipe.image.url if recipe.image else "",
            "url": f"/recipe/{recipe.pk}",
            "minutes": recipe.working_time or 0,
            "waiting": recipe.waiting_time or 0,
            "servings": float(recipe.servings or 1),
            "rating": round(float(rating), 2) if rating is not None else None,
            "rating_count": count,
            "last_cooked": last[recipe.pk].isoformat() if last.get(recipe.pk) else None,
            "created": recipe.created_at.date().isoformat() if recipe.created_at else None,
            "axes": axes,
            "types": types,
            "main": kplan._leaf(names, "Hauptzutat::"),
            "effort": kplan._leaf(names, "Aufwand::"),
            "vegetarian": bool({n.split("::")[-1] for n in names} & kplan.VEGETARIAN_LEAVES),
            "general": GENERAL in types,
            "description": (recipe.description or "").strip()[:400],
            # Only the reference pages carry their own instructions into the
            # index: "wie ziehe ich einen Fond" is answered by the text of the
            # page, not by its title, and a dish is found by its ingredients.
            "guide": (" ".join(steps_text)[:3000] if GENERAL in types else ""),
            "foods": foods,
            "nutrition": nutrition.as_dict() if nutrition else None,
        })
    return rows


def rows(space, fresh: bool = False) -> list[dict]:
    """The whole library as flat dicts, cached per space."""
    if space is None:
        return []
    key = f"chat.library.{space.pk}"
    cached = None if fresh else cache.get(key)
    if cached is not None:
        return cached
    built = _build(space)
    cache.set(key, built, CACHE_SECONDS)
    return built


def clear(space) -> None:
    """Forget the snapshot — a recipe was created and must be findable now."""
    if space is not None:
        cache.delete(f"chat.library.{space.pk}")


def by_id(space) -> dict[int, dict]:
    return {row["id"]: row for row in rows(space)}


def card(row: dict, state: str = "") -> dict:
    """What the page draws for one dish: a tile, never a paragraph."""
    nutrition = row.get("nutrition") or {}
    out = {
        "id": row["id"],
        "name": row["name"],
        "image": row["image"],
        "url": row.get("url") or f"/recipe/{row['id']}",
        "minutes": row["minutes"],
        "servings": row["servings"],
        "rating": row["rating"],
        "axes": [v for values in row["axes"].values() for v in values[:1]],
        "fd": nutrition.get("fd"),
        "protein": nutrition.get("protein"),
        "kcal": nutrition.get("kcal"),
        "vegetarian": row["vegetarian"],
    }
    if state:
        out["state"] = state
    return out


def short(row: dict) -> dict:
    """What the model reads per dish: the facts, no prose, no empty fields."""
    nutrition = row.get("nutrition") or {}
    out = {
        "id": row["id"],
        "name": row["name"],
        "minuten": row["minutes"],
        "portionen": row["servings"],
        "fd": nutrition.get("fd"),
        "protein_g": nutrition.get("protein"),
        "kcal": nutrition.get("kcal"),
        "bewertung": row["rating"],
        "zuletzt_gekocht": row["last_cooked"],
        "veggie": row["vegetarian"],
        "art": row["types"],
    }
    if nutrition.get("covered") is not None:
        out["gerechnet"] = f"{nutrition['covered']} von {nutrition['total']} Zutaten"
    axes = {axis: values for axis, values in row["axes"].items()
            if axis not in ("Methode",) and values}
    if axes:
        out["achsen"] = {axis: values[:3] for axis, values in axes.items()}
    return out
