"""Planning a handful of chosen days, not a calendar week.

The household does not plan a week: sometimes it is Saturday plus Wednesday,
sometimes just the next four days. So the unit here is a *set of dates* the cook
picked, and everything else follows from it — how many recipes that means, which
dish belongs to which day, what goes on the list.

Four rules shape an offer, taken from what this kitchen already does rather than
from a model's taste:

* nothing cooked or planned in the last three weeks comes back;
* a dish whose ``Saison`` fits the month beats one whose does not;
* Monday to Thursday a dish over 45 minutes only wins if nothing shorter does;
* a dish the household rated is weighted by that rating, a dish nobody cooked
  yet gets a small bonus so the library keeps moving.

There is no model in this path, deliberately. Asking Atlas in-process (the
provider row points at LiteLLM) threw the 1 GiB Tandoor container out on
2026-12-03, and a page that draws cards has to answer in well under a second.
What a model is good at here — writing a recipe the library does not have yet —
belongs to the import pipeline, not to the click that draws three cards.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from django.db.models import Avg, Count, Max
from django.utils import timezone

from cookbook.models import CookLog, MealPlan, MealType, Recipe

# The season a month belongs to, as the taxonomy spells it (`Saison::Sommer`).
SEASON_BY_MONTH = {
    12: "Winter", 1: "Winter", 2: "Winter",
    3: "Frühling", 4: "Frühling", 5: "Frühling",
    6: "Sommer", 7: "Sommer", 8: "Sommer",
    9: "Herbst", 10: "Herbst", 11: "Herbst",
}

OPTIONS_PER_DAY = 3
SHORTLIST_PER_DAY = 8
NO_REPEAT_DAYS = 21
HORIZON_DAYS = 21
FAST_MINUTES = 30
LONG_MINUTES = 45
CACHE_SECONDS = 6 * 60 * 60
MEAL_TYPE_NAME = "Abendessen"
WEEKDAYS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")

AXIS_PREFIXES = ("Beilage::", "Hauptzutat::", "Herkunft::", "Aufwand::", "Saison::")

# What may be a dinner. The library also holds 62 `Rezepttyp::Grundlagen` pages
# (reference tables, techniques, components), four `Beilagen` and four
# `Vorspeisen` — measured 2026-12-03. Ranking those as evenings offered a
# Zimtschnecke and a plain "Kartoffeln" next to a Bœuf Bourguignon, so the pool is
# restricted to types that can carry a meal. A recipe filed nowhere is left out
# too: it is already invisible in every book.
# The leaf is the stable half of a type keyword; the prefix moved once already.
# Dishes are filed under `Rezeptkategorie::Hauptgericht` / `::Pfannengericht` /
# `::Nudelgericht` (singular leaves), the meal slot under `Mahlzeit::`, and the
# old `Rezepttyp::` tree still holds 62 reference pages. Matching `Rezepttyp::`
# alone left a pool of four dishes out of 279 on 2026-12-04, because every real
# dinner had been refiled under `Rezeptkategorie` and looked like "not a dinner".
TYPE_PREFIXES = ("Rezepttyp::", "Rezeptkategorie::", "Mahlzeit::", "Kategorie::")
DINNER_LEAVES = frozenset({
    "Hauptgericht", "Hauptgerichte", "Pfannengericht", "Pfannengerichte",
    "Nudelgericht", "Nudelgerichte", "Curry", "Suppe", "Suppen", "Auflauf",
    "Auflauf & Ofengericht", "Salat", "Salate", "Eintopf", "Eintopfgerichte",
    "Fingerfood", "One-Pot", "One-Pot-Gerichte", "Sandwich und Wrap",
    "Burger, Sandwiches & Wraps", "Grillgericht", "Pizza und Flammkuchen", "Tarte",
})


# --- dates -------------------------------------------------------------------

def parse_days(raw: str) -> list[date]:
    """`2026-12-05,2026-12-09` -> the two dates, in the order given."""
    days: list[date] = []
    for part in (raw or "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            days.append(datetime.strptime(part, "%Y-%m-%d").date())
        except ValueError:
            continue
    return sorted(set(days))


def horizon(today: date | None = None, count: int = HORIZON_DAYS) -> list[date]:
    today = today or timezone.localdate()
    return [today + timedelta(days=i) for i in range(count)]


def next_days(count: int, today: date | None = None) -> list[date]:
    return horizon(today, count)


def weekday_label(day: date) -> str:
    return WEEKDAYS[day.weekday()]


def day_label(day: date) -> str:
    return f"{weekday_label(day)} {day.day}.{day.month}."


def season_of(day: date) -> str:
    return SEASON_BY_MONTH[day.month]


# --- what the plan may draw from ---------------------------------------------

@dataclass(frozen=True)
class Dish:
    recipe_id: int
    name: str
    image_url: str
    working_time: int
    rating: float | None
    rating_count: int
    last_cooked: date | None
    seasons: tuple[str, ...]
    axes: tuple[str, ...]

    @property
    def minutes(self) -> str:
        return f"{self.working_time} Min" if self.working_time else ""

    @property
    def rating_label(self) -> str:
        return f"{self.rating:.2f}".replace(".", ",") if self.rating is not None else ""


def _axes(names: set[str]) -> tuple[str, ...]:
    """Only the five axes a cook reads, deepest value per axis, in a fixed order."""
    out: dict[str, str] = {}
    for name in sorted(names):
        for prefix in AXIS_PREFIXES:
            if name.startswith(prefix):
                out[prefix] = name.split("::")[-1]
    return tuple(out[p] for p in AXIS_PREFIXES if p in out)


def _blocked(space, days: list[date]) -> set[int]:
    """Recipe ids cooked or planned in the three weeks around these days."""
    if not days:
        return set()
    start = timezone.make_aware(datetime.combine(min(days) - timedelta(days=NO_REPEAT_DAYS), datetime.min.time()))
    end = timezone.make_aware(datetime.combine(max(days) + timedelta(days=1), datetime.min.time()))
    blocked: set[int] = set()
    blocked.update(CookLog.objects.filter(space=space, created_at__gte=start, created_at__lt=end)
                   .values_list("recipe_id", flat=True))
    blocked.update(MealPlan.objects.filter(space=space, from_date__gte=start, from_date__lt=end)
                   .values_list("recipe_id", flat=True))
    blocked.discard(None)
    return {int(pk) for pk in blocked if pk}


def _ratings(space) -> dict[int, tuple[float, int]]:
    rows = (CookLog.objects.filter(space=space, rating__isnull=False)
            .values("recipe_id").annotate(avg=Avg("rating"), n=Count("id")))
    return {int(r["recipe_id"]): (float(r["avg"]), r["n"]) for r in rows if r["recipe_id"]}


def _last_cooked(space) -> dict[int, date]:
    rows = CookLog.objects.filter(space=space).values("recipe_id").annotate(last=Max("created_at"))
    return {int(r["recipe_id"]): timezone.localtime(r["last"]).date()
            for r in rows if r["recipe_id"] and r["last"]}


def pool(days: list[date], space) -> list[Dish]:
    """Every dish the plan may propose, with the facts the ranking needs."""
    if not days or space is None:
        return []
    blocked = _blocked(space, days)
    ratings = _ratings(space)
    last = _last_cooked(space)
    recipes = Recipe.objects.filter(space=space).prefetch_related("keywords")
    if blocked:
        recipes = recipes.exclude(pk__in=blocked)
    dishes: list[Dish] = []
    for recipe in recipes:
        names = {k.name for k in recipe.keywords.all()}
        leaves = {n.split("::")[-1] for n in names if n.startswith(TYPE_PREFIXES)}
        if not leaves & DINNER_LEAVES:
            continue
        seasons = tuple(n.split("::")[-1] for n in names if n.startswith("Saison::"))
        rating, count = ratings.get(recipe.pk, (None, 0))
        dishes.append(Dish(
            recipe_id=recipe.pk,
            name=recipe.name,
            image_url=recipe.image.url if recipe.image else "",
            working_time=recipe.working_time or 0,
            rating=rating,
            rating_count=count,
            last_cooked=last.get(recipe.pk),
            seasons=seasons,
            axes=_axes(names),
        ))
    return dishes


def score(dish: Dish, day: date) -> float:
    """What makes a dish a good answer for *this* day. Higher is better."""
    total = 1.0
    if dish.rating is not None:
        # A verdict from this kitchen outranks every rule below.
        weight = 1.4 if dish.rating_count >= 3 else 0.9
        total += (dish.rating - 3.0) * weight
    if dish.seasons:
        total += 1.2 if season_of(day) in dish.seasons else -0.9
    if day.weekday() <= 3:  # Mon-Thu
        if 0 < dish.working_time <= FAST_MINUTES:
            total += 1.0
        elif dish.working_time > LONG_MINUTES:
            total -= 0.8
    if dish.last_cooked is None:
        total += 0.3
    return total


def _jitter(seed: str, day: date, recipe_id: int) -> float:
    """Stable shuffle: a reload keeps the offers, a new seed changes them."""
    raw = f"{seed}:{day.isoformat()}:{recipe_id}".encode()
    return int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") % 1000 / 1000.0


def shortlists(dishes: list[Dish], days: list[date], seed: str,
               taken: set[int] | None = None) -> dict[str, list[Dish]]:
    """`SHORTLIST_PER_DAY` dishes per day, no dish twice in the same request."""
    taken = set(taken or ())
    out: dict[str, list[Dish]] = {}
    for day in days:
        ranked = sorted(
            (d for d in dishes if d.recipe_id not in taken),
            key=lambda d: score(d, day) + _jitter(seed, day, d.recipe_id),
            reverse=True,
        )
        chosen = ranked[:SHORTLIST_PER_DAY]
        out[day.isoformat()] = chosen
        taken.update(d.recipe_id for d in chosen[:OPTIONS_PER_DAY])
    return out


# --- assembling the offers ----------------------------------------------------

def seeds_for(days: list[date], base: str, overrides: str = "") -> dict[str, str]:
    """One seed per day: a single base, with `2026-12-05:abcd` overrides.

    The whole page state lives in the query string — the same rule the picker
    follows — so a day can be re-rolled without a session, a cache or a POST,
    and a bookmark keeps showing what it showed.
    """
    per_day = {}
    for pair in (overrides or "").split(","):
        if ":" in pair:
            day, seed = pair.split(":", 1)
            if day and seed:
                per_day[day] = seed
    return {day.isoformat(): per_day.get(day.isoformat(), base) for day in days}


def offers(days: list[date], space, seeds: dict[str, str],
           exclude: set[int] | None = None) -> dict[str, list[Dish]]:
    """Three dishes per day, from the ranking above.

    The ranking is the engine, not a fallback. Measured 2026-12-03: asking the
    Atlas model in-process threw the Tandoor container (1 GiB cap) out, and the
    page needs an answer in under a second anyway. What the model is good at —
    writing a recipe that does not exist yet — happens through the import
    pipeline, not on the click that draws three cards.
    """
    dishes = pool(days, space)
    by_id = {d.recipe_id: d for d in dishes}
    taken = set(exclude or ())
    out: dict[str, list[Dish]] = {}
    for day in days:
        key = day.isoformat()
        ranked = shortlists(dishes, [day], seeds.get(key, "0"), taken=taken)[key]
        picked = ranked[:OPTIONS_PER_DAY]
        taken.update(d.recipe_id for d in picked)
        out[key] = [d for d in picked if d.recipe_id in by_id]
    return out


def new_seed() -> str:
    """A short seed for the URL: same seed, same offers."""
    return secrets.token_hex(4)


# --- the plan itself ----------------------------------------------------------

def evening(space) -> MealType | None:
    return (MealType.objects.filter(space=space, name=MEAL_TYPE_NAME).first()
            or MealType.objects.filter(space=space).order_by("id").first())


def planned(space, days: list[date]) -> dict[str, dict]:
    """What already stands on the plan for these days, one entry per day."""
    if not days:
        return {}
    start = timezone.make_aware(datetime.combine(min(days), datetime.min.time()))
    end = timezone.make_aware(datetime.combine(max(days) + timedelta(days=1), datetime.min.time()))
    out: dict[str, dict] = {}
    for row in MealPlan.objects.filter(space=space, from_date__gte=start, from_date__lt=end):
        key = timezone.localtime(row.from_date).date().isoformat()
        out.setdefault(key, {
            "title": row.get_label(),
            "recipe_id": row.recipe_id,
            "pk": row.pk,
            "servings": row.servings,
        })
    return out


# --- the shopping list --------------------------------------------------------

def push_shopping(space, user, entries) -> int:
    """Put plan entries on the household list; one `ShoppingListRecipe` per dish.

    `RecipeShoppingEditor` cannot be used here: it calls a DRF permission helper
    that expects `request.query_params`, and a page view has a plain WSGIRequest.
    The rows it would create are these, so this builds them the same way — one
    entry per ingredient, scaled from the recipe's own servings to the planned
    ones, and nothing the food row marks `ignore_shopping`.
    """
    from decimal import Decimal

    from cookbook.models import Ingredient, ShoppingListEntry, ShoppingListRecipe

    added = 0
    for mealplan in entries:
        if mealplan.recipe is None or mealplan.shoppinglistrecipe_set.exists():
            continue
        recipe = mealplan.recipe
        base = Decimal(recipe.servings or 1)
        factor = Decimal(mealplan.servings or base) / base if base else Decimal(1)
        list_recipe = ShoppingListRecipe.objects.create(
            recipe=recipe, mealplan=mealplan, servings=mealplan.servings,
            space=space, created_by=user,
        )
        rows = []
        for ingredient in (Ingredient.objects
                           .filter(step__recipe=recipe, space=space, food__ignore_shopping=False)
                           .select_related("food", "unit")):
            if ingredient.food is None:
                continue
            rows.append(ShoppingListEntry(
                list_recipe=list_recipe,
                food=ingredient.food,
                unit=ingredient.unit,
                ingredient=ingredient,
                amount=(ingredient.amount or Decimal(0)) * factor,
                space=space,
                created_by=user,
            ))
        ShoppingListEntry.objects.bulk_create(rows)
        added += 1
    return added
