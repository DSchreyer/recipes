"""The chat's tools: plain functions over the library, one schema each.

Nothing here routes an intent. The model reads the schemas and decides what to
call and with which arguments; a tool answers with facts and the dishes behind
them. A new capability is one function plus one schema entry — there is no
keyword list to extend and no second place where a question is understood.

Two rules the functions keep, and every new one must keep:

* the answer carries real ids from the database; a tool never invents a dish;
* the read tools never write. The two that create carry it in their name
  (``rezept_anlegen``, ``rezept_importieren``) and only ever add a new recipe:
  nothing here changes, renames or deletes an existing one, so a wrong answer
  leaves a dish to delete rather than a dinner that no longer exists.
"""

from __future__ import annotations

import re
from datetime import timedelta

from cookbook.models import CookLog, MealPlan, ShoppingListEntry, timezone
from recipes.plugins.kitchen import plan as kplan

from . import cook, library, web

MAX_RESULTS = 25
DEFAULT_RESULTS = 8


# --- matching helpers ---------------------------------------------------------

def _terms(text: str) -> list[str]:
    return [part for part in re.split(r"[\s,;/]+", (text or "").lower().strip()) if len(part) > 1]


def _hits(row: dict, term: str) -> int:
    """3 for the name, 2 for a keyword, 1 for an ingredient — 0 is a miss.

    An ingredient match is what makes "mit Hühnchen" find the dishes that use
    chicken without carrying the `Hauptzutat` keyword; a name match is what
    makes "Curry" find a curry whose keywords say something else.
    """
    if term in row["name"].lower():
        return 3
    keywords = " ".join(value.lower() for values in row["axes"].values() for value in values)
    keywords += " " + " ".join(t.lower() for t in row["types"])
    if term in keywords:
        return 2
    if any(term in food.lower() for food in row["foods"]):
        return 1
    return 0


def _axis_hit(row: dict, axis: str, needle: str) -> bool:
    needle = (needle or "").strip().lower()
    if not needle:
        return True
    values = list(row["axes"].get(axis, []))
    if axis == "Rezepttyp":
        values += row["types"]
    return any(needle in value.lower() or value.lower() in needle for value in values)


def _nutrition(row: dict) -> dict:
    return row.get("nutrition") or {}


SORTS = {
    "relevanz": "Relevanz zur Frage",
    "fd": "FD absteigend (Gramm Protein je 100 kcal)",
    "protein": "Gramm Protein je Portion, absteigend",
    "kcal": "Kalorien je Portion, aufsteigend",
    "bewertung": "Haushaltsbewertung, absteigend",
    "lange_nicht": "am längsten nicht gekocht zuerst",
    "neu": "zuletzt in die Sammlung gekommen zuerst",
    "name": "alphabetisch",
}


def _ordered(rows: list[dict], scores: dict[int, int], sortierung: str) -> list[dict]:
    sortierung = sortierung if sortierung in SORTS else "relevanz"
    if sortierung == "fd":
        return sorted(rows, key=lambda r: (_nutrition(r).get("fd") or -1), reverse=True)
    if sortierung == "protein":
        return sorted(rows, key=lambda r: (_nutrition(r).get("protein") or -1), reverse=True)
    if sortierung == "kcal":
        return sorted(rows, key=lambda r: (_nutrition(r).get("kcal") or 10 ** 6))
    if sortierung == "bewertung":
        return sorted(rows, key=lambda r: (r["rating"] is not None, r["rating"] or 0), reverse=True)
    if sortierung == "lange_nicht":
        # Never cooked first: "" sorts before every date.
        return sorted(rows, key=lambda r: r["last_cooked"] or "")
    if sortierung == "neu":
        return sorted(rows, key=lambda r: r["created"] or "", reverse=True)
    if sortierung == "name":
        return sorted(rows, key=lambda r: r["name"].lower())
    return sorted(rows, key=lambda r: (scores.get(r["id"], 0), r["rating"] or 0), reverse=True)


# --- tools --------------------------------------------------------------------

def suche_rezepte(space, query: str = "", kategorie: str = "", hauptzutat: str = "",
                  herkunft: str = "", ernaehrung: str = "", saison: str = "",
                  max_minuten: int | None = None, min_bewertung: float | None = None,
                  nicht_gekocht_seit_tagen: int | None = None,
                  sortierung: str = "relevanz", mit_grundlagen: bool = False,
                  limit: int = DEFAULT_RESULTS) -> dict:
    """Filter the library and answer with the dishes that survive."""
    terms = _terms(query)
    scores: dict[int, int] = {}
    found: list[dict] = []
    skipped_general = 0
    for row in library.rows(space):
        if row["general"] and not mit_grundlagen:
            skipped_general += 1
            continue
        score = 0
        for term in terms:
            hit = _hits(row, term)
            if not hit:
                score = -1
                break
            score += hit
        if score < 0:
            continue
        if not _axis_hit(row, "Rezepttyp", kategorie):
            continue
        if not _axis_hit(row, "Hauptzutat", hauptzutat):
            continue
        if not _axis_hit(row, "Herkunft", herkunft):
            continue
        if not _axis_hit(row, "Saison", saison):
            continue
        if ernaehrung.strip():
            needle = ernaehrung.strip().lower()
            if needle in ("vegetarisch", "vegan"):
                if not row["vegetarian"]:
                    continue
            elif not _axis_hit(row, "Ernaehrung", ernaehrung):
                continue
        if max_minuten and row["minutes"] and row["minutes"] > int(max_minuten):
            continue
        if min_bewertung is not None and (row["rating"] or 0) < float(min_bewertung):
            continue
        if nicht_gekocht_seit_tagen:
            limit_day = (timezone.localdate() - timedelta(days=int(nicht_gekocht_seit_tagen))).isoformat()
            if row["last_cooked"] and row["last_cooked"] >= limit_day:
                continue
        scores[row["id"]] = score
        found.append(row)
    ordered = _ordered(found, scores, sortierung)
    limit = max(1, min(int(limit or DEFAULT_RESULTS), MAX_RESULTS))
    shown = ordered[:limit]
    return {
        "text": {
            "treffer": len(ordered),
            "sortierung": sortierung,
            "gerichte": [library.short(row) for row in shown],
            # Said out loud, so the model can offer the switch instead of
            # answering a dinner question with a technique page.
            "ohne_grundlagen": skipped_general if not mit_grundlagen else 0,
        },
        "cards": [library.card(row) for row in shown],
    }


def rezept(space, id: int) -> dict:
    """One dish in full: ingredients, steps, nutrition, provenance."""
    row = library.by_id(space).get(int(id))
    if row is None:
        return {"text": {"fehler": f"Kein Rezept mit der Nummer {id}."}, "cards": []}
    detail = kplan.detail(space, [int(id)]).get(int(id), {})
    nutrition = row["nutrition"] or {}
    return {
        "text": {
            "id": row["id"],
            "name": row["name"],
            "portionen": row["servings"],
            "minuten": row["minutes"],
            "warten": row["waiting"],
            "bewertung": row["rating"],
            "zuletzt_gekocht": row["last_cooked"],
            "beschreibung": row["description"],
            "achsen": row["axes"],
            "naehrwerte_pro_portion": nutrition,
            "zutaten": detail.get("ingredients", []),
            "schritte": detail.get("steps", []),
            "url": row["url"],
        },
        "cards": [library.card(row)],
    }


WEEKDAY_NAMES = {
    "montag": 0, "dienstag": 1, "mittwoch": 2, "donnerstag": 3,
    "freitag": 4, "samstag": 5, "sonnabend": 5, "sonntag": 6,
}


def _days_from(tage, anzahl: int = 3) -> list:
    """`["2026-12-10", "Samstag"]` or a plain count, always future dates.

    The household names days, not offsets: "Donnerstag und Samstag" is two
    dates this week or next, and a tool that only counted forward from today
    answered a different question — measured 2026-12-06, where the model called
    it twice with tage=2 and tage=3 and picked dishes itself.
    """
    today = timezone.localdate()
    days = []
    if isinstance(tage, str):
        tage = [tage]
    for raw in tage or []:
        text = str(raw).strip()
        if not text:
            continue
        try:
            days.append(kplan.parse_days(text)[0])
            continue
        except IndexError:
            pass
        weekday = WEEKDAY_NAMES.get(text.lower().rstrip("."))
        if weekday is not None:
            ahead = (weekday - today.weekday()) % 7
            days.append(today + timedelta(days=ahead))
    if not days:
        days = [today + timedelta(days=i) for i in range(max(1, min(int(anzahl or 3), 14)))]
    return sorted(set(days))


def vorschlaege(space, tage: list | None = None, anzahl: int = 3, modus: str = "mix",
                max_minuten: int | None = None, query: str = "") -> dict:
    """The planner's own ranking: three dishes per day, no repeat in three weeks."""
    days = _days_from(tage, anzahl)
    filters = kplan.filters_from({"mode": modus or "mix", "max": max_minuten or "", "q": query or ""})
    seeds = kplan.seeds_for(days, kplan.new_seed())
    roles: dict = {}
    picks = kplan.offers(days, space, seeds, set(), filters=filters, roles=roles)
    out = []
    cards = []
    rows = library.by_id(space)
    for day in days:
        dishes = picks.get(day.isoformat(), [])
        out.append({
            "tag": day.isoformat(),
            "wochentag": kplan.day_label(day),
            "gerichte": [dict(library.short(rows[d.recipe_id]), rolle=roles.get(d.recipe_id, ""))
                         for d in dishes if d.recipe_id in rows],
        })
        cards += [library.card(rows[d.recipe_id]) for d in dishes if d.recipe_id in rows]
    return {"text": {"vorschlaege": out}, "cards": cards}


def grundlagen(space, frage: str = "", limit: int = 3) -> dict:
    """The technique and reference pages — how to braise, what a fond is.

    Matched by score, not by AND: "Fond ziehen" has to find a page called
    "Fonds", because the verb the cook uses is rarely the word the page uses.
    The page's own instructions are part of the index (`library` keeps them for
    the reference pages only), so a question about skimming finds the page that
    explains skimming.
    """
    terms = _terms(frage)
    scored = []
    for row in library.rows(space):
        if not row["general"]:
            continue
        name = row["name"].lower()
        haystack = " ".join([name, row["description"], row.get("guide", ""),
                             *row["foods"]]).lower()
        score = 0
        for term in terms:
            if term in name:
                score += 3
            elif term in haystack:
                score += 1
            elif term[:-2] and term[:-2] in haystack:
                # "Fond ziehen" -> "ziehe"/"ziehen": the stem is enough.
                score += 1
        if terms and not score:
            continue
        scored.append((score, row))
    scored.sort(key=lambda item: -item[0])
    found = [row for _, row in scored]
    limit = max(1, min(int(limit or 3), 6))
    shown = found[:limit]
    texts = []
    detail = kplan.detail(space, [row["id"] for row in shown]) if shown else {}
    for row in shown:
        steps = detail.get(row["id"], {}).get("steps", [])
        texts.append({
            "id": row["id"],
            "name": row["name"],
            "beschreibung": row["description"],
            "text": " ".join(f"{s.get('header') or ''}: {s.get('text') or ''}".strip()
                             for s in steps)[:2500],
        })
    return {"text": {"seiten": texts, "gefunden": len(found)}, "cards": []}


def lage(space) -> dict:
    """What the household is doing right now: plan, last cooks, shopping list."""
    today = timezone.localdate()
    end = today + timedelta(days=10)
    planned = []
    for row in (MealPlan.objects.filter(space=space, from_date__date__gte=today,
                                        from_date__date__lte=end).select_related("recipe")):
        planned.append({"tag": timezone.localtime(row.from_date).date().isoformat(),
                        "gericht": row.recipe.name if row.recipe else row.title,
                        "id": row.recipe_id,
                        "portionen": int(row.servings or 0)})
    cooks = []
    for log in (CookLog.objects.filter(space=space).select_related("recipe")
                .order_by("-created_at")[:6]):
        cooks.append({"gericht": log.recipe.name if log.recipe else "",
                      "id": log.recipe_id,
                      "tag": timezone.localtime(log.created_at).date().isoformat(),
                      "bewertung": float(log.rating) if log.rating is not None else None})
    open_items = list(ShoppingListEntry.objects.filter(space=space, checked=False)
                      .select_related("food").values_list("food__name", flat=True)[:20])
    rows = library.rows(space)
    return {
        "text": {
            "heute": today.isoformat(),
            "wochentag": kplan.weekday_label(today),
            "geplant": planned,
            "zuletzt_gekocht": cooks,
            "einkaufsliste_offen": len(open_items),
            "einkaufsliste": [name for name in open_items if name],
            "bibliothek": {
                "rezepte": len(rows),
                "grundlagen": sum(1 for r in rows if r["general"]),
                "noch_nie_gekocht": sum(1 for r in rows if not r["last_cooked"]),
                "bewertet": sum(1 for r in rows if r["rating"]),
            },
        },
        "cards": [],
    }


def zutaten_match(space, zutaten: list[str], limit: int = 8) -> dict:
    """What can be cooked from these ingredients — coverage first."""
    wanted = [z.strip().lower() for z in (zutaten or []) if z and z.strip()]
    if not wanted:
        return {"text": {"fehler": "Keine Zutaten angegeben."}, "cards": []}
    found = []
    for row in library.rows(space):
        if row["general"]:
            continue
        foods = " | ".join(f.lower() for f in row["foods"])
        have = [z for z in wanted if z in foods]
        if not have:
            continue
        found.append((len(have) / len(wanted), len(have), row, have))
    found.sort(key=lambda item: (item[0], item[1], item[2]["rating"] or 0), reverse=True)
    limit = max(1, min(int(limit or 8), MAX_RESULTS))
    shown = found[:limit]
    # Which of the asked-for ingredients the library does not know at all: the
    # model said "Chorizo gibt es nicht" only after searching twice more, and
    # the 72 hits it saw first were all "Reis" (Reiswein, Reisessig, Reismehl).
    known = set()
    for row in library.rows(space):
        foods = " | ".join(f.lower() for f in row["foods"])
        known.update(z for z in wanted if z in foods)
    return {
        "text": {
            "zutaten": wanted,
            "unbekannt": [z for z in wanted if z not in known],
            "treffer": len(found),
            "gerichte": [dict(library.short(row), hat=have,
                              fehlt=[z for z in wanted if z not in have])
                         for _, _, row, have in shown],
        },
        "cards": [library.card(row) for _, _, row, _ in shown],
    }


def achsen(space, achse: str = "") -> dict:
    """Which values exist on an axis, and how many dishes carry each."""
    counts: dict[str, dict[str, int]] = {}
    for row in library.rows(space):
        for axis, values in row["axes"].items():
            for value in values:
                counts.setdefault(axis, {}).setdefault(value, 0)
                counts[axis][value] += 1
    wanted = (achse or "").strip().lower()
    out = {}
    for axis, values in counts.items():
        if wanted and wanted not in axis.lower():
            continue
        out[axis] = dict(sorted(values.items(), key=lambda item: -item[1])[:40])
    return {"text": {"achsen": out}, "cards": []}


# --- the internet ---------------------------------------------------------------

def web_suche(query: str, limit: int = 6) -> dict:
    """Search the web: titles, links and a snippet each."""
    try:
        found = web.search(query, limit=limit)
    except web.WebError as exc:
        return {"text": {"fehler": str(exc)}, "cards": []}
    return {"text": {"suche": query, "treffer": found}, "cards": []}


def web_seite(url: str) -> dict:
    """Read one page as text: a recipe site, a Wikipedia article, a forum thread."""
    if not re.match(r"^https?://", (url or "").strip(), re.IGNORECASE):
        return {"text": {"fehler": "Nur http(s)-Adressen."}, "cards": []}
    try:
        page = web.page(url.strip())
    except Exception as exc:
        return {"text": {"fehler": f"Seite nicht lesbar: {type(exc).__name__}"}, "cards": []}
    return {"text": page, "cards": []}


def bilder(query: str, limit: int = 5) -> dict:
    """Photo candidates from Wikimedia Commons, with the page they came from."""
    try:
        found = web.find_images(query, limit=limit)
    except web.WebError as exc:
        return {"text": {"fehler": str(exc)}, "cards": []}
    return {"text": {"bilder": found}, "cards": []}


# --- creating -------------------------------------------------------------------

def _created(space, recipe, extra: dict, applied: bool) -> dict:
    """The answer after a write: the new dish as a card, marked as new."""
    library.clear(space)
    row = library.by_id(space).get(recipe.pk)
    text = {
        "angelegt": True,
        "nr": recipe.pk,
        "name": recipe.name,
        "portionen": float(recipe.servings or 1),
        "minuten": recipe.working_time or 0,
        "bild": applied,
        "url": f"/recipe/{recipe.pk}",
    }
    text.update(extra)
    cards = [library.card(row, state="neu")] if row else []
    return {"text": text, "cards": cards}


def rezept_anlegen(space, user, request, beschreibung: str, portionen: int = 2,
                   minuten: int | None = None, bild: str = "") -> dict:
    """A dish that the library does not hold yet, written into it."""
    try:
        payload, warnings = cook.from_text(space, user, beschreibung,
                                           portionen=portionen, minuten=minuten)
        recipe = cook.save(space, payload, request)
    except cook.CookError as exc:
        return {"text": {"angelegt": False, "fehler": str(exc)}, "cards": []}
    shot = _photo(recipe, request, bild or recipe.name)
    return _created(space, recipe, {"warnungen": warnings, "bild_treffer": shot}, shot["gesetzt"])


def rezept_importieren(space, user, request, url: str, bild: str = "") -> dict:
    """A page that is a recipe, saved as one — the import dialog's own reading."""
    try:
        payload, warnings, images = cook.from_url(space, user, url)
        recipe = cook.save(space, payload, request)
    except cook.CookError as exc:
        return {"text": {"angelegt": False, "fehler": str(exc)}, "cards": []}
    # The page's own photo first: it shows the dish as the author made it.
    applied = False
    for candidate in (images or [])[:2]:
        if cook.attach_image(recipe, request, candidate):
            applied = True
            break
    shot = {"gesetzt": applied, "quelle": "seite" if applied else ""}
    if not applied:
        shot = _photo(recipe, request, bild or recipe.name)
    return _created(space, recipe, {"warnungen": warnings, "quelle_url": url,
                                    "bild_treffer": shot}, shot["gesetzt"])


def _photo(recipe, request, query: str) -> dict:
    """Find and attach a photo; report what was tried, so the model can say so."""
    try:
        candidates = web.find_images(query, limit=3)
    except web.WebError as exc:
        return {"gesetzt": False, "fehler": str(exc), "alternativen": []}
    if not candidates:
        return {"gesetzt": False, "grund": "keine Treffer", "alternativen": []}
    ok = cook.attach_image(recipe, request, candidates[0]["url"])
    return {"gesetzt": ok, "titel": candidates[0]["titel"], "seite": candidates[0]["seite"],
            "alternativen": [c["url"] for c in candidates[1:]]}


HANDLERS = {
    "web_suche": web_suche,
    "web_seite": web_seite,
    "bilder": bilder,
    "suche_rezepte": suche_rezepte,
    "rezept": rezept,
    "vorschlaege": vorschlaege,
    "grundlagen": grundlagen,
    "lage": lage,
    "zutaten_match": zutaten_match,
    "achsen": achsen,
    "rezept_anlegen": rezept_anlegen,
    "rezept_importieren": rezept_importieren,
}

# These two are called with the caller's user and request as well: they create a
# recipe, and Tandoor's serializer needs both (``created_by``, ``request.space``).
WRITE_HANDLERS = {"rezept_anlegen", "rezept_importieren"}


def _fn(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
    return {"type": "function", "function": {
        "name": name,
        "description": description,
        "parameters": {"type": "object", "properties": properties,
                       "required": required or []},
    }}


SPECS = [
    _fn("lage", "Was gerade läuft: heutiges Datum, geplante Tage, zuletzt gekochte Gerichte, "
               "offene Einkaufsliste, Größe der Sammlung. Der erste Aufruf bei fast jeder Frage.",
        {}),
    _fn("suche_rezepte",
        "Die Sammlung durchsuchen. Freitext trifft Name, Merkmale und Zutaten; die übrigen "
        "Parameter filtern. Antwortet mit FD, Protein und kcal je Portion.",
        {
            "query": {"type": "string", "description": "Freitext, z. B. 'Hühnchen' oder 'Curry Kokos'"},
            "kategorie": {"type": "string", "description": "Gerichteart, z. B. 'Nudelgericht', 'Curry', 'Dessert'"},
            "hauptzutat": {"type": "string", "description": "Merkmal Hauptzutat, z. B. 'Hähnchen', 'Fisch'"},
            "herkunft": {"type": "string", "description": "Küche, z. B. 'Italien', 'Indien'"},
            "ernaehrung": {"type": "string", "description": "'vegetarisch', 'vegan' oder ein Merkmal"},
            "saison": {"type": "string", "description": "z. B. 'Winter'"},
            "max_minuten": {"type": "integer", "description": "Arbeitszeit in Minuten, ohne Wartezeit"},
            "min_bewertung": {"type": "number", "description": "mindestens diese Haushaltsbewertung (0,25-Schritte)"},
            "nicht_gekocht_seit_tagen": {"type": "integer", "description": "nur Gerichte, die so lange nicht auf dem Tisch standen"},
            "sortierung": {"type": "string", "description": " | ".join(f"{k}: {v}" for k, v in SORTS.items())},
            "mit_grundlagen": {"type": "boolean", "description": "auch Technik- und Referenzseiten durchsuchen"},
            "limit": {"type": "integer", "description": f"1–{MAX_RESULTS}, Standard {DEFAULT_RESULTS}"},
        }),
    _fn("rezept", "Ein Gericht vollständig: Zutaten mit Mengen, Schritte, Nährwerte je Portion, "
                  "Merkmale, Bewertung. Für 'zeig mir', 'warum funktioniert das', 'was gehört rein'.",
        {"id": {"type": "integer", "description": "Rezeptnummer aus einem früheren Ergebnis"}},
        ["id"]),
    _fn("vorschlaege", "Der Planungsvorschlag des Haushalts: drei Gerichte pro Tag, nichts, was in "
                       "den letzten drei Wochen schon auf dem Tisch stand.",
        {
            "tage": {"type": "array", "items": {"type": "string"},
                     "description": "die Tage, als Datum (2026-12-10) oder Wochentag (Donnerstag). "
                                    "Leer heißt: die nächsten Tage."},
            "anzahl": {"type": "integer", "description": "wie viele Tage ab heute, wenn keine genannt"},
            "modus": {"type": "string", "description": "mix | protein | veg | quick | fish"},
            "max_minuten": {"type": "integer"},
            "query": {"type": "string", "description": "eine Bedingung, z. B. 'Kürbis'"},
        }),
    _fn("grundlagen", "Technik- und Referenzseiten der eigenen Sammlung: Fonds, Garen, Backen, "
                      "Vorrat. Benutzen, wenn es ums Wie geht, nicht um ein Gericht.",
        {
            "frage": {"type": "string", "description": "Stichworte, z. B. 'Fond ziehen'"},
            "limit": {"type": "integer"},
        }),
    _fn("zutaten_match", "Was lässt sich aus diesen Zutaten kochen: Gerichte nach Abdeckung sortiert, "
                         "mit dem, was fehlt.",
        {
            "zutaten": {"type": "array", "items": {"type": "string"}},
            "limit": {"type": "integer"},
        },
        ["zutaten"]),
    _fn("achsen", "Welche Merkmalswerte es gibt und wie viele Gerichte sie tragen. Für Fragen wie "
                  "'welche Küchen gibt es' oder wenn ein Filter nichts findet.",
        {"achse": {"type": "string", "description": "Teil eines Achsennamens, z. B. 'Herkunft'"}}),
    _fn("web_suche", "Im Internet suchen: Rezeptseiten, Grundlagen, Herstellerangaben. Gibt Titel, "
                     "Link und Auszug. Die Sammlung bleibt die erste Quelle — das Internet ist für "
                     "das, was dort fehlt.",
        {
            "query": {"type": "string", "description": "Suchbegriffe, deutsch oder englisch"},
            "limit": {"type": "integer", "description": "1–10, Standard 6"},
        },
        ["query"]),
    _fn("web_seite", "Eine Seite als Text lesen. Für eine gefundene Rezeptseite, bevor sie "
                     "importiert oder zitiert wird.",
        {"url": {"type": "string", "description": "die volle http(s)-Adresse"}},
        ["url"]),
    _fn("bilder", "Fotos für ein Gericht suchen (Wikimedia Commons, mit Lizenzseite). Für die "
                  "Auswahl, wenn der Haushalt ein Bild sehen will.",
        {
            "query": {"type": "string", "description": "Gericht oder Zutat, z. B. 'grünes Curry'"},
            "limit": {"type": "integer", "description": "1–8, Standard 5"},
        },
        ["query"]),
    _fn("rezept_anlegen", "Ein neues Rezept anlegen, das die Sammlung noch nicht hat. Nur wenn der "
                          "Haushalt das verlangt ('leg das an', 'nimm das in die Sammlung'). Das "
                          "Rezept wird geschrieben und bekommt ein Foto; die Antwort nennt die "
                          "neue Nummer. Bestehende Rezepte werden nie verändert.",
        {
            "beschreibung": {"type": "string", "description": "das Gericht in ein bis drei Sätzen, "
                                                             "mit Zutaten und was es besonders macht"},
            "portionen": {"type": "integer", "description": "Standard 2"},
            "minuten": {"type": "integer", "description": "Arbeitszeit, wenn der Haushalt eine nennt"},
            "bild": {"type": "string", "description": "Suchbegriff fürs Foto, Standard: der Rezeptname"},
        },
        ["beschreibung"]),
    _fn("rezept_importieren", "Ein Rezept von einer Webseite in die Sammlung übernehmen. Nimmt das "
                              "Foto der Seite, wenn sie eines hat. Nur mit einer URL, die wirklich "
                              "ein Rezept ist.",
        {
            "url": {"type": "string", "description": "die Rezeptseite"},
            "bild": {"type": "string", "description": "Foto-Suchbegriff, falls die Seite keins hat"},
        },
        ["url"]),
]
