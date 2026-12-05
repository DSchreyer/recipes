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
import re
import secrets
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from django.db.models import Avg, Count, Max, Prefetch
from django.utils import timezone

from cookbook.models import CookLog, MealPlan, MealType, Property, Recipe, UnitConversion

# The season a month belongs to, as the taxonomy spells it (`Saison::Sommer`).
SEASON_BY_MONTH = {
    12: "Winter", 1: "Winter", 2: "Winter",
    3: "Frühling", 4: "Frühling", 5: "Frühling",
    6: "Sommer", 7: "Sommer", 8: "Sommer",
    9: "Herbst", 10: "Herbst", 11: "Herbst",
}

OPTIONS_PER_DAY = 3
SHORTLIST_PER_DAY = 8
# A mix draws from wider than a filter does: its three roles are three questions.
MIX_SHORTLIST = 30
NO_REPEAT_DAYS = 21
HORIZON_DAYS = 21
FAST_MINUTES = 30
LONG_MINUTES = 45
CACHE_SECONDS = 6 * 60 * 60
MEAL_TYPE_NAME = "Abendessen"
WEEKDAYS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")

AXIS_PREFIXES = ("Beilage::", "Hauptzutat::", "Herkunft::", "Aufwand::", "Saison::")

# --- nutrition ----------------------------------------------------------------
#
# The library carries nutrition on the *food* rows: 493 of 763 ingredients know
# their kcal, protein, carbohydrate and fat per 100 g (measured 2026-12-05,
# `cookbook.models.Property` with `property_type.name` in NUTRIENT_TYPES). No
# recipe carries a value of its own, so a dish's numbers are summed from its
# ingredients, and only where the ingredient has a mass. An ingredient measured
# in "Zehe" or "Prise" without a stored conversion cannot be counted; the panel
# says how many were.

NUTRIENT_TYPES = ("Kalorien", "Proteine", "Kohlenhydrate", "Fett")
MASS_IN_GRAMS = {"Gramm": 1.0, "g": 1.0, "Kilogramm": 1000.0, "kg": 1000.0,
                 "Milliliter": 1.0, "ml": 1.0, "Liter": 1000.0, "l": 1000.0}
# Units with a customary weight, for the ingredients that carry none. Rough on
# purpose: a spoon of oil and a spoon of flour differ by a fifth, which is not
# what decides a dinner. Without them only a third of the ingredients counted.
CUSTOMARY_GRAMS = {"Esslöffel": 15.0, "EL": 15.0, "Teelöffel": 5.0, "TL": 5.0,
                   "Prise": 0.5, "Schuss": 10.0, "Spritzer": 2.0, "Zehe": 4.0,
                   "Bund": 30.0, "Dose": 400.0}
VEGETARIAN_LEAVES = frozenset({"Vegetarisch", "vegetarisch", "Vegan", "vegan", "vegetarian"})
# "Proteinreich" is a fact, not a mood: 25 g per portion is a third of the day.
PROTEIN_RICH_G = 25.0

# What the household asks the plan for. Each one is a different question, not an
# extra filter bolted onto the last: "Mischung" is a *composition* of the three
# cards (one that carries protein, one vegetarian, one quick), the other four
# narrow the pool. Daniel, 2026-12-05: "nicht nur proteinreich und vegetarisch …
# manchmal will ich einfach eine gute mischung".
MODES = {
    "mix": "Mischung",
    "protein": "Viel Protein",
    "veg": "Vegetarisch",
    "quick": "Schnell",
    "fish": "Fisch",
}
MODE_DEFAULT = "mix"
MIX_ROLES = (("protein", "Viel Protein"), ("veg", "Vegetarisch"), ("quick", "Schnell"))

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
    nutrition: "Nutrition | None" = None
    vegetarian: bool = False
    text: str = ""
    # `Hauptzutat` and `Aufwand` as leaves: a mix must not put three rice
    # dishes on one evening, and a weekend dish is a different evening.
    main: str = ""
    effort: str = ""

    @property
    def minutes(self) -> str:
        return f"{self.working_time} Min" if self.working_time else ""

    @property
    def rating_label(self) -> str:
        return f"{self.rating:.2f}".replace(".", ",") if self.rating is not None else ""


@dataclass(frozen=True)
class Nutrition:
    """What one portion of a dish carries, and how much of it could be counted."""

    kcal: float
    protein: float
    carbs: float
    fat: float
    covered: int
    total: int
    kcal_all: float = 0.0
    protein_all: float = 0.0

    @property
    def protein_rich(self) -> bool:
        return self.protein >= PROTEIN_RICH_G

    @property
    def fd(self) -> float:
        """The Franzi-Dani unit: grams of protein per 100 kcal.

        Raw grams compare a starter with a roast; calories per gram compare a
        salad with a sauce. The number the household actually argues about is
        "does this keep us full without costing the day's energy" — and that is
        protein against kcal, normalised so a big plate and a small plate are
        the same axis. FD 7 means seven grams of protein for every 100 kcal.
        """
        return 100.0 * self.protein / self.kcal if self.kcal > 0 else 0.0

    def as_dict(self) -> dict:
        return {
            "kcal": round(self.kcal), "protein": round(self.protein, 1),
            "carbs": round(self.carbs, 1), "fat": round(self.fat, 1),
            "covered": self.covered, "total": self.total,
            "protein_rich": self.protein_rich, "fd": round(self.fd, 1),
            "kcal_total": round(self.kcal_all), "protein_total": round(self.protein_all, 1),
        }


@dataclass(frozen=True)
class Filters:
    """What the household asked for before the ranking ran.

    Every field is in the URL, so "vegetarisch, unter 30 Minuten, mit Linsen"
    is a bookmark and not a session.
    """

    mode: str = MODE_DEFAULT
    max_minutes: int | None = None
    q: str = ""

    @property
    def active(self) -> bool:
        return self.mode != MODE_DEFAULT or bool(self.max_minutes) or bool(self.q.strip())

    def as_dict(self) -> dict:
        return {"mode": self.mode, "max": self.max_minutes or 0, "q": self.q.strip()}

    def matches(self, dish: "Dish") -> bool:
        """The hard questions. `mix` asks none of them — it composes instead."""
        if self.mode == "protein" and not _is_protein(dish):
            return False
        if self.mode == "veg" and not dish.vegetarian:
            return False
        if self.mode == "quick" and not _is_quick(dish):
            return False
        if self.mode == "fish" and not _is_fish(dish):
            return False
        if self.max_minutes and dish.working_time and dish.working_time > self.max_minutes:
            return False
        needle = self.q.strip().lower()
        if needle and needle not in dish.text:
            return False
        return True


def _is_protein(dish: "Dish") -> bool:
    return dish.nutrition is not None and dish.nutrition.protein_rich


def _is_quick(dish: "Dish") -> bool:
    return 0 < dish.working_time <= FAST_MINUTES


FISH_MAINS = frozenset({"Fisch", "Meeresfrüchte", "Fisch & Meeresfrüchte"})


def _is_fish(dish: "Dish") -> bool:
    """Daniel picked this over a *Wochenende* button on 2026-12-05.

    `Hauptzutat` is the honest test; the name is the fallback for the dishes
    filed before the taxonomy, because a *Bacalhau* is a fish whether or not
    somebody remembered to tag it.
    """
    return dish.main in FISH_MAINS or "fisch" in dish.name.lower()


def filters_from(data) -> Filters:
    """Read the four switches out of a query dict or a JSON body."""
    def flag(name):
        value = data.get(name)
        if isinstance(value, bool):
            return value
        return str(value or "").strip().lower() in {"1", "true", "ja", "on", "yes"}

    minutes = str(data.get("max") or "").strip()
    mode = str(data.get("mode") or "").strip().lower()
    if mode not in MODES:
        # Links written before the modes existed still work: protein=1 was a
        # switch, it is now a mode.
        mode = "protein" if flag("protein") else "veg" if flag("veg") else MODE_DEFAULT
    return Filters(mode=mode,
                   max_minutes=int(minutes) if minutes.isdigit() and int(minutes) > 0 else None,
                   q=str(data.get("q") or ""))


def _unit_grams(amount, unit, food_id, conversions: dict) -> float | None:
    """Ingredient amount in grams, or None when the unit has no mass behind it."""
    if amount is None:
        return None
    name = getattr(unit, "name", "") or ""
    mass = MASS_IN_GRAMS.get(name, CUSTOMARY_GRAMS.get(name))
    if mass is not None:
        return float(amount) * mass
    if unit is None:
        return None
    for key in ((unit.pk, food_id), (unit.pk, None)):
        found = conversions.get(key)
        if found:
            base_amount, converted_amount = found
            if converted_amount:
                return float(amount) * float(base_amount) / float(converted_amount)
    return None


def _conversions() -> dict:
    """`(unit, food) -> (base_amount, converted_amount)` in one query."""
    out: dict = {}
    for row in UnitConversion.objects.select_related("converted_unit"):
        if not row.converted_amount or not row.base_amount:
            continue
        grams = float(row.base_amount)
        if (getattr(row.base_unit, "name", "") or "") in ("Kilogramm", "kg", "Liter", "l"):
            grams *= 1000.0
        key = (row.converted_unit_id, row.food_id)
        out.setdefault(key, (grams, float(row.converted_amount)))
    return out


def _nutrition(recipe, conversions: dict) -> Nutrition | None:
    """Sum the ingredient nutrition per portion. None when nothing could be weighed."""
    totals = {name: 0.0 for name in NUTRIENT_TYPES}
    covered = 0
    total = 0
    for step in recipe.steps.all():
        for ingredient in step.ingredients.all():
            food = ingredient.food
            if food is None or ingredient.is_header:
                continue
            total += 1
            grams = _unit_grams(ingredient.amount, ingredient.unit, food.pk, conversions)
            if grams is None:
                continue
            # `properties_food_amount` is the weight the food's values refer to (usually 100 g).
            base = float(getattr(food, "properties_food_amount", None) or 100.0)
            counted = False
            for prop in food.properties.all():
                name = prop.property_type.name if prop.property_type else ""
                if name in totals and prop.property_amount is not None:
                    totals[name] += float(prop.property_amount) * grams / base
                    counted = True
            if counted:
                covered += 1
    if not covered:
        return None
    servings = float(recipe.servings or 1) or 1.0
    return Nutrition(
        kcal=totals["Kalorien"] / servings, protein=totals["Proteine"] / servings,
        carbs=totals["Kohlenhydrate"] / servings, fat=totals["Fett"] / servings,
        covered=covered, total=total,
        kcal_all=totals["Kalorien"], protein_all=totals["Proteine"],
    )


def _leaf(names: set[str], prefix: str) -> str:
    """The deepest `Hauptzutat::…` value, or "" when the dish carries none."""
    found = ""
    for name in sorted(names):
        if name.startswith(prefix):
            found = name.split("::")[-1]
    return found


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
    conversions = _conversions()
    recipes = (Recipe.objects.filter(space=space)
               .prefetch_related("keywords",
                                 "steps__ingredients__unit",
                                 Prefetch("steps__ingredients__food__properties",
                                          queryset=Property.objects.select_related("property_type"))))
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
        leaves_all = {n.split("::")[-1] for n in names}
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
            nutrition=_nutrition(recipe, conversions),
            vegetarian=bool(leaves_all & VEGETARIAN_LEAVES),
            text=" ".join([recipe.name.lower(), *sorted(n.lower() for n in names)]),
            main=_leaf(names, "Hauptzutat::"),
            effort=_leaf(names, "Aufwand::"),
        ))
    return dishes


def score(dish: Dish, day: date, filters: "Filters | None" = None) -> float:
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
    if filters is not None and filters.mode == "protein" and dish.nutrition is not None:
        # Only when the box is ticked: otherwise a stir-fry would outrank a
        # dish this kitchen rated five stars, for a number nobody asked about.
        total += min(dish.nutrition.protein / 12.0, 2.5)
    if dish.last_cooked is None:
        total += 0.3
    return total


def _jitter(seed: str, day: date, recipe_id: int) -> float:
    """Stable shuffle: a reload keeps the offers, a new seed changes them."""
    raw = f"{seed}:{day.isoformat()}:{recipe_id}".encode()
    return int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") % 1000 / 1000.0


def _pick(ranked: list[Dish], seed: str, day: date, count: int) -> list[Dish]:
    """`count` dishes out of the shortlist, the best ones likelier than the rest.

    A pure sort made "Neue Vorschläge" a lie: the score spread is about four
    points and the seed only shifted a dish by up to one, so the same three
    cards came back every time. The shortlist is already the answer to "what
    fits this day"; which three of it the household sees is the seed's job.
    """
    remaining = list(ranked[:SHORTLIST_PER_DAY])
    picked: list[Dish] = []
    while remaining and len(picked) < count:
        weights = [1.0 / (index + 1.2) for index in range(len(remaining))]
        roll = int.from_bytes(hashlib.sha256(
            f"{seed}:{day.isoformat()}:pick{len(picked)}".encode()).digest()[:4], "big") % 10_000 / 10_000.0
        target, running = roll * sum(weights), 0.0
        index = len(remaining) - 1
        for position, weight in enumerate(weights):
            running += weight
            if target <= running:
                index = position
                break
        picked.append(remaining.pop(index))
    return sorted(picked, key=lambda d: score(d, day), reverse=True)


def shortlists(dishes: list[Dish], days: list[date], seed: str,
               taken: set[int] | None = None,
               filters: "Filters | None" = None) -> dict[str, list[Dish]]:
    """`SHORTLIST_PER_DAY` dishes per day, no dish twice in the same request."""
    taken = set(taken or ())
    out: dict[str, list[Dish]] = {}
    for day in days:
        ranked = sorted(
            (d for d in dishes if d.recipe_id not in taken),
            key=lambda d: score(d, day, filters) + _jitter(seed, day, d.recipe_id),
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


def _weighted(options: list[Dish], seed: str, day: date, salt: str) -> Dish | None:
    """One dish out of a short package, the front ones likelier."""
    if not options:
        return None
    weights = [1.0 / (index + 1.2) for index in range(len(options))]
    roll = int.from_bytes(hashlib.sha256(
        f"{seed}:{day.isoformat()}:{salt}".encode()).digest()[:4], "big") % 10_000 / 10_000.0
    target, running = roll * sum(weights), 0.0
    for index, weight in enumerate(weights):
        running += weight
        if target <= running:
            return options[index]
    return options[-1]


def _compose(ranked: list[Dish], seed: str, day: date, count: int,
             roles: dict | None = None) -> list[Dish]:
    """The three cards of a *Mischung*: protein, vegetarian, quick — one each.

    A filter would answer "all three must be protein"; a mix answers "one of the
    three should be". That is the difference Daniel asked for, and it is why the
    mix runs no filter at all: the pool stays whole and the hand is composed
    from it, one card per role, no two sharing their main ingredient.
    """
    tests = {"protein": _is_protein, "veg": lambda d: d.vegetarian, "quick": _is_quick}
    picked: list[Dish] = []
    used: set[str] = set()
    for role, _label in MIX_ROLES:
        fresh = [d for d in ranked if tests[role](d) and d.recipe_id not in {p.recipe_id for p in picked}]
        if not fresh:
            continue
        options = [d for d in fresh if d.main and d.main not in used] or fresh
        choice = _weighted(options[:5], seed, day, role)
        if choice is None:
            continue
        picked.append(choice)
        used.add(choice.main)
        if roles is not None:
            roles[choice.recipe_id] = role
    rest = [d for d in ranked if d.recipe_id not in {p.recipe_id for p in picked}]
    while rest and len(picked) < count:
        options = [d for d in rest if d.main and d.main not in used] or rest
        choice = _weighted(options[:5], seed, day, f"fill{len(picked)}")
        if choice is None:
            break
        picked.append(choice)
        used.add(choice.main)
        rest = [d for d in rest if d.recipe_id != choice.recipe_id]
    return sorted(picked, key=lambda d: score(d, day), reverse=True)


def _diverse(picked: list[Dish], ranked: list[Dish]) -> list[Dish]:
    """No two cards of one evening share their main ingredient, where possible.

    Three rice dishes is not a choice, it is one dish written three times.
    """
    seen: set[str] = set()
    out: list[Dish] = []
    for dish in picked:
        if dish.main and dish.main in seen:
            used = {d.recipe_id for d in out} | {d.recipe_id for d in picked}
            swap = next((d for d in ranked if d.recipe_id not in used
                         and d.main and d.main not in seen), None)
            if swap is not None:
                out.append(swap)
                seen.add(swap.main)
                continue
        out.append(dish)
        seen.add(dish.main)
    return out


def offers(days: list[date], space, seeds: dict[str, str],
           exclude: set[int] | None = None,
           filters: "Filters | None" = None,
           stats: dict | None = None,
           roles: dict | None = None) -> dict[str, list[Dish]]:
    """Three dishes per day, from the ranking above.

    The ranking is the engine, not a fallback. Measured 2026-12-03: asking the
    Atlas model in-process threw the Tandoor container (1 GiB cap) out, and the
    page needs an answer in under a second anyway. What the model is good at —
    writing a recipe that does not exist yet — happens through the import
    pipeline, not on the click that draws three cards.

    `roles`, filled in place, says why each card is on screen when the mode is a
    mix: "protein", "veg", "quick". Without it the household sees three dishes
    and no reason they belong together.
    """
    filters = filters or Filters()
    dishes = pool(days, space)
    narrowed = [d for d in dishes if filters.matches(d)]
    if stats is not None:
        stats["total"] = len(dishes)
        # In a mix nothing is filtered out, so the honest number is how many
        # dishes can fill one of its three roles.
        stats["matched"] = (sum(1 for d in narrowed
                                if _is_protein(d) or d.vegetarian or _is_quick(d))
                            if filters.mode == MODE_DEFAULT else len(narrowed))
    by_id = {d.recipe_id: d for d in narrowed}
    taken = set(exclude or ())
    out: dict[str, list[Dish]] = {}
    for day in days:
        key = day.isoformat()
        seed = seeds.get(key, "0")
        if filters.mode == MODE_DEFAULT:
            # A role can sit at rank 20 of the day: a mix drawn from the top
            # eight would keep offering three of the same kind.
            wide = sorted((d for d in narrowed if d.recipe_id not in taken),
                          key=lambda d: score(d, day, filters) + _jitter(seed, day, d.recipe_id),
                          reverse=True)[:MIX_SHORTLIST]
            picked = _compose(wide, seed, day, OPTIONS_PER_DAY, roles)
        else:
            shortlist = shortlists(narrowed, [day], seed, taken=taken, filters=filters)[key]
            picked = _diverse(_pick(shortlist, seed, day, OPTIONS_PER_DAY), shortlist)
        taken.update(d.recipe_id for d in picked)
        out[key] = [d for d in picked if d.recipe_id in by_id]
    return out


STEP_NOISE = re.compile(r"notiz|hinweis|quelle|herkunft|tipp", re.IGNORECASE)
MARKDOWN = re.compile(r"(\*\*|__|^#+\s*|`)")


def _plain(text: str) -> str:
    """Steps are read in a popup, not on a recipe page: `**Herkunft**` is noise."""
    return MARKDOWN.sub("", text)


PLACEHOLDER = re.compile(r"\{\{\s*ingredients\[(\d+)\]\s*\}\}")


def _fill(text: str, ingredients: list) -> str:
    """`{{ ingredients[2] }}` becomes "1 Stück Zwiebel würfeln" in the popup.

    Tandoor keeps those placeholders in the instruction text and substitutes
    them when it renders the recipe page. The popup says the same sentence the
    cook will read in the kitchen, so it does the same substitution here.
    """

    if "{{" not in text:
        return text

    def swap(match) -> str:
        index = int(match.group(1))
        if index >= len(ingredients):
            return ""
        item = ingredients[index]
        name = item.food.name if item.food else (item.note or "")
        amount = _number(item.amount) if item.amount else ""
        unit = item.unit.name if item.unit is not None else ""
        return " ".join(part for part in (amount, unit, name) if part)

    return PLACEHOLDER.sub(swap, text)


def _number(value) -> str:
    """500 stays 500. Stripping ".rstrip('0')" off a formatted string once turned
    a bottle of wine into five millilitres, which the popup then printed."""
    number = float(value)
    # German writes 0,5 — the popup speaks the same language as the rest.
    return str(int(round(number))) if number == round(number) else f"{number:g}".replace(".", ",")


def nutrition_for(space, recipe_ids: list[int]) -> dict[int, dict]:
    """The numbers for dishes that are already planned.

    A fixed day showed its name and nothing else, so the household could not
    compare what it had chosen with what it was being offered.
    """
    if not recipe_ids or space is None:
        return {}
    conversions = _conversions()
    rows = (Recipe.objects.filter(space=space, pk__in=recipe_ids)
            .prefetch_related("steps__ingredients__unit",
                              Prefetch("steps__ingredients__food__properties",
                                       queryset=Property.objects.select_related("property_type"))))
    return {r.pk: _nutrition(r, conversions) for r in rows}


def detail(space, recipe_ids: list[int]) -> dict[int, dict]:
    """What the popup shows: the description, the ingredient list, the yield.

    Fetched for the dozen dishes on screen, never for the pool: the ranking
    only needs numbers, and a description per card was the one thing that made
    the first version of this page slow.
    """
    if not recipe_ids or space is None:
        return {}
    out: dict[int, dict] = {}
    rows = (Recipe.objects.filter(space=space, pk__in=recipe_ids)
            .prefetch_related("steps__ingredients__unit", "steps__ingredients__food"))
    for recipe in rows:
        ingredients = []
        for step in recipe.steps.all():
            for item in step.ingredients.all():
                if item.is_header:
                    continue
                amount = ""
                if item.amount and item.unit is not None:
                    amount = f"{_number(item.amount)} {item.unit.name}"
                elif item.amount:
                    amount = _number(item.amount)
                name = item.food.name if item.food else (item.note or item.original_text or "")
                if not name:
                    continue
                ingredients.append({"amount": amount, "name": name,
                                    "note": item.note if item.food else ""})
        steps = []
        for step in recipe.steps.all():
            header = (step.name or "").strip() if step.show_as_header else ""
            # Imported recipes carry a "Notizen" block with the source URL in
            # markdown; it is bookkeeping, not cooking.
            if header and STEP_NOISE.search(header):
                continue
            text = _fill(_plain((step.instruction or "").strip()), list(step.ingredients.all()))
            if text:
                steps.append({"text": text, "header": header})
        out[recipe.pk] = {
            "description": (recipe.description or "").strip(),
            "servings": recipe.servings or 1,
            "ingredients": ingredients,
            "steps": steps,
        }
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
