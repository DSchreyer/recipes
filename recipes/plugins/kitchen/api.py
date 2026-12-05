"""The plan page as JSON, for the Atlas site.

The Django page at ``/api/plugins/kitchen/plan/`` renders inside Tandoor's own
chrome, which is not where the household reads the kitchen. The Atlas site is
server-rendered and already behind the tailnet login, so it asks here instead:
the same four actions (lock, reroll, shopping, wish) and the same ranking, once,
in ``plan.py``. This module translates, it does not decide.
"""
from __future__ import annotations

import json
from datetime import date

from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from cookbook.models import Keyword

from . import plan, wish
from .views import PLAN_DEFAULT_DAYS, _active_space, _dish_rows, _plan_meal, _presets


def _state(request, days, seed: str, overrides: str, filters: plan.Filters | None = None) -> dict:
    """Everything one screen needs: the days, their dishes, what stands on them."""
    space = _active_space(request.user)
    standing = plan.planned(space, days) if space else {}
    picks: dict = {}
    pool_stats: dict = {}
    roles: dict = {}
    if seed and space is not None:
        exclude = {v["recipe_id"] for v in standing.values() if v.get("recipe_id")}
        picks = plan.offers(days, space, plan.seeds_for(days, seed, overrides), exclude,
                            filters=filters, stats=pool_stats, roles=roles)
    details = plan.detail(space, [d.recipe_id for group in picks.values() for d in group]) if picks else {}
    fixed = plan.nutrition_for(space, [v["recipe_id"] for v in standing.values() if v.get("recipe_id")])
    rows = []
    for day in days:
        iso = day.isoformat()
        found = standing.get(iso)
        rows.append({
            "iso": iso,
            "label": plan.day_label(day),
            "weekday": day.strftime("%A"),
            "planned": ({"title": found.get("title"), "recipe_id": found.get("recipe_id"),
                         "servings": int(found["servings"]) if found.get("servings") else None,
                         "nutrition": (fixed[found["recipe_id"]].as_dict()
                                       if found.get("recipe_id") in fixed and fixed[found["recipe_id"]] else None)}
                        if found else None),
            "dishes": [{"id": dish.recipe_id, "name": dish.name, "image": dish.image_url,
                        "axes": list(dish.axes), "minutes": dish.minutes,
                        "vegetarian": dish.vegetarian,
                        "main": dish.main,
                        "role": roles.get(dish.recipe_id, ""),
                        "nutrition": dish.nutrition.as_dict() if dish.nutrition else None,
                        "description": details.get(dish.recipe_id, {}).get("description", ""),
                        "servings": details.get(dish.recipe_id, {}).get("servings"),
                        "ingredients": details.get(dish.recipe_id, {}).get("ingredients", []),
                        "steps": details.get(dish.recipe_id, {}).get("steps", [])}
                       for dish in picks.get(iso, [])],
        })
    # The picker is the horizon *plus* whatever the URL already chose: a link
    # to a date eight months out would otherwise render day sections with no
    # chip lit up, and no way to untick them. Appended, not merged, so the
    # calendar still starts today and the outsider sits at its end.
    grid = plan.horizon()
    grid += sorted(set(days) - set(grid))

    return {
        "days": rows,
        "count": len(rows),
        "presets": [{"label": p["label"], "days": [d.isoformat() for d in plan.parse_days(p["csv"])]}
                    for p in _presets(seed, overrides)],
        "picker": [{"iso": d.isoformat(), "label": plan.day_label(d), "on": d in days}
                   for d in grid],
        "seed": seed,
        "re": overrides,
        "filters": (filters or plan.Filters()).as_dict(),
        "pool": pool_stats,
        "needs_seed": not seed,
    }


def _days(request) -> list[date]:
    raw = ",".join(request.GET.getlist("days")) or request.GET.get("days", "")
    return plan.parse_days(raw) or plan.next_days(PLAN_DEFAULT_DAYS)


@method_decorator(csrf_exempt, name="dispatch")
class PlanDataView(View):
    """GET reads the screen, POST takes one action and answers with the new one."""

    def get(self, request):
        if not request.user.is_authenticated:
            return JsonResponse({"ok": False, "message": "Nicht angemeldet."}, status=403)
        days = _days(request)
        return JsonResponse(_state(request, days, request.GET.get("seed", "").strip(),
                                   request.GET.get("re", "").strip(),
                                   plan.filters_from(request.GET)))

    def post(self, request):
        if not request.user.is_authenticated:
            return JsonResponse({"ok": False, "message": "Nicht angemeldet."}, status=403)
        try:
            body = json.loads(request.body or b"{}")
        except ValueError:
            return JsonResponse({"ok": False, "message": "Kein JSON."}, status=400)

        days = plan.parse_days(",".join(body.get("days") or [])) or plan.next_days(PLAN_DEFAULT_DAYS)
        seed = str(body.get("seed") or "").strip()
        overrides = str(body.get("re") or "").strip()
        filters = plan.filters_from(body)
        action = body.get("action")
        space = _active_space(request.user)
        message, ok = "", True

        if action == "reroll":
            day = plan.parse_days(str(body.get("day") or ""))
            if day:
                # One day rerolls, the rest keep their cards: the shuffle hashes
                # the seed *and* the date, so a per-day seed touches one day only.
                overrides = f"{overrides},{day[0].isoformat()}:{plan.new_seed()}".strip(",")
                message = "Neue Vorschläge für diesen Tag."
            if not seed:
                seed = plan.new_seed()

        elif action == "roll":
            seed = plan.new_seed()
            overrides = ""
            message = "Neu vorgeschlagen."

        elif action == "lock":
            day = plan.parse_days(str(body.get("day") or ""))
            recipe_id = str(body.get("recipe") or "")
            if not day or not recipe_id.isdigit() or space is None:
                ok, message = False, "Tag oder Gericht fehlt."
            else:
                recipe = plan.Recipe.objects.filter(pk=recipe_id, space=space).first()
                if recipe is None:
                    ok, message = False, "Gericht nicht gefunden."
                else:
                    if body.get("replace"):
                        plan.MealPlan.objects.filter(space=space, from_date__date=day[0]).delete()
                    wrote, message = _plan_meal(space, recipe, day[0], request.user)
                    if wrote:
                        # day_label already ends in a full stop ("Mo 5.4.").
                        message = f"{recipe.name} steht am {plan.day_label(day[0])}"

        elif action == "unplan":
            day = plan.parse_days(str(body.get("day") or ""))
            if space is None or not day:
                ok, message = False, "Tag fehlt."
            else:
                gone, _ = plan.MealPlan.objects.filter(space=space, from_date__date=day[0]).delete()
                message = "Wieder frei." if gone else "Da stand nichts."

        elif action == "shopping":
            if space is None or not days:
                ok, message = False, "Keine Tage gewählt."
            else:
                entries = (plan.MealPlan.objects.filter(space=space, from_date__date__in=days)
                           .exclude(recipe__isnull=True).select_related("recipe"))
                added = plan.push_shopping(space, request.user, entries)
                message = (f"Einkaufsliste: {added} Gericht(e) übernommen." if added
                           else "Nichts zu übernehmen — alles steht schon auf der Liste.")

        elif action == "wish":
            day = plan.parse_days(str(body.get("day") or ""))
            wording = str(body.get("text") or "").strip()
            if space is None or not day:
                ok, message = False, "Tag fehlt."
            elif not wording:
                ok, message = False, "Ein Satz fehlt noch."
            else:
                guess = wording.split(",")[0].strip()
                existing = (plan.Recipe.objects.filter(space=space, name__icontains=guess)
                            if len(guess) >= 4 else plan.Recipe.objects.none())
                replace = bool(body.get("replace"))
                if existing.count() == 1:
                    wrote, message = _plan_meal(space, existing.first(), day[0], request.user, replace)
                    message = f"„{existing.first().name}“ stand schon in der Bibliothek. {message}"
                elif existing.count() > 1:
                    ok = False
                    message = ("Mehrere Gerichte passen: "
                               + ", ".join(existing.order_by("name").values_list("name", flat=True)[:4])
                               + ". Genauer beschreiben.")
                else:
                    try:
                        payload, _warnings = wish.draft(space, request.user, wording)
                        recipe = wish.save(space, payload, request)
                        # A wished dish must reach the dinner pool, or the next
                        # plan cannot offer what the household just invented.
                        # The leaf lives under `Rezeptkategorie::` in this library
                        # (a bare "Hauptgerichte" matched nothing and the tag was
                        # silently skipped).
                        dinner = None
                        for name in ("Rezeptkategorie::Hauptgericht", "Hauptgericht", "Hauptgerichte"):
                            dinner = Keyword.objects.filter(space=space, name=name).first()
                            if dinner is not None:
                                break
                        if dinner is None:
                            dinner, _ = Keyword.objects.get_or_create(
                                space=space, name="Rezeptkategorie::Hauptgericht")
                        if not recipe.keywords.filter(pk=dinner.pk).exists():
                            recipe.keywords.add(dinner)
                        wrote, message = _plan_meal(space, recipe, day[0], request.user, replace)
                        message = f"„{recipe.name}“ neu in der Bibliothek. {message}"
                    except wish.WishError as exc:
                        ok, message = False, str(exc)
        elif action == "read":
            message = ""

        else:
            ok, message = False, f"Unbekannte Aktion: {action}"

        state = _state(request, days, seed, overrides, filters)
        state.update({"ok": ok, "message": message})
        return JsonResponse(state)
