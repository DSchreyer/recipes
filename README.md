# Tandoor — a household fork

A fork of [Tandoor Recipes](https://github.com/vabene1111/recipes) for one
household, pinned at upstream tag **2.7.8** (`bd52e514`). Everything below is
what the fork adds; for installation, configuration and the feature set take
upstream's documentation: <https://docs.tandoor.dev>.

The fork is not a general-purpose distribution. It carries the household's own
German UI work and three plugins, and upstream has moved on since the pin — see
[Upstream and drift](#upstream-and-drift) before deploying anything.

## Screenshots

What the fork adds, screen by screen. Everything shown here is either a plugin
of its own or a page that does not exist in upstream Tandoor.

| | |
|---|---|
| ![Heute](docs/screenshots/home.jpg) | ![Was koche ich?](docs/screenshots/kitchen.jpg) |
| **Heute** — `StartPage.vue`: today's plan, one scroll of suggestions, one tap to log a cook | **Was koche ich?** — the picker plugin: a funnel over 221 recipes instead of a wall of chips |
| ![Plan](docs/screenshots/plan.jpg) | ![Popup](docs/screenshots/plan-popup.jpg) |
| **Woche planen** — `/plan`, the planner plugin: a dish card per slot, drag it to another day | **The dish popup** — a tap opens numbers per portion, `FD`, the steps and a plan action, without leaving the plan |
| ![Küchen-Chat](docs/screenshots/chat.jpg) | ![Recipe](docs/screenshots/recipe.jpg) |
| **Küchen-Chat** — `/chat`: one sentence, seven tools over the library, the answer drawn as real recipe cards | **Recipe view** — the ingredient note is small print, and butter that goes in twice is two rows |
| ![Import](docs/screenshots/import.jpg) | |
| **Import** — URL, text, a wish or a stack of photos, all through the plugin | |

## What differs from upstream

| Area | Where | Difference |
|---|---|---|
| Planner plugin | `vue3/src/plugins/kitchen/pages/PlanPage.vue`, `recipes/plugins/kitchen/plan.py` | `/plan`: a Vue page over `plan-data/`, a dish popup with per-portion nutrition and the steps, and a `Vorauswahl` funnel — the Django picker and the cook history stay server-rendered |
| Cookbook shelf | `vue3/src/pages/BooksPage.vue`, `components/display/BookCard.vue` | covers are a 2x2 mosaic of the book's own photos, the whole card is the link, Bearbeiten/Löschen behind a kebab, live name filter, `Rezepte \| Alles` keeps the Grundlagen (freezing, salting, stocks) out of the way |
| Inside a book | `vue3/src/pages/BookViewPage.vue`, `BookRecipeTile.vue`, `utils/recipe_axes.ts` | compact tiles instead of full cards, four axis chips, remaining keywords grouped by axis, most-cooked first, one scroll instead of 19 pages |
| Recipe view | `components/display/IngredientsTable.vue`, `RecipeView.vue` | the ingredient note is small print in the food's own cell on the web and an italic second line under 700 px; no bubble, no icon, no column. Merkmale fold to one line |
| Home screen | `vue3/src/pages/HomePage.vue` | one scroll of 24-per-page suggestions, the count ends the scroll, today's plan with a one-tap cook log |
| Plan | `vue3/src/pages/PlanPage.vue`, `components/plan/*` | breakfast, lunch, snack and dinner as rows a card can be dropped into, a plan for any set of days rather than a calendar week, a dinner pool that reads keyword leaves, the plan as JSON for the Atlas site |
| Kitchen plugin | `recipes/plugins/kitchen/` | picker page with a Vorauswahl funnel, quarter-star ratings, an editable cook history, the diary bridge to SparkyFitness — see its README |
| Kitchen chat | `recipes/plugins/chat/`, `vue3/src/plugins/chat/` | `/chat`: a sentence in, dishes out. The model picks a tool (search, detail, planner, Grundlagen, fridge match), each tool answers with real ids, the page draws the cards — see its README |
| AI import | `recipes/plugins/ai_import/` | URL, text and photo-stack import through the plugin's own `/api/` endpoint, per-space prompt and preview; a split ingredient is two rows with its own portion — see its README |
| Recipe wish | `vue3/src/pages/RecipeWishPage.vue` | a recipe from a sentence: constraints, a draft edited where it is read, steps with titles and ingredient placeholders |
| Search and lists | `cookbook/` | search by ingredient food name, a filter chip bar over all axes, the caller's rating on every recipe list, a search in about a second |
| Shopping | `cookbook/` | one product is one line |

Nothing upstream was removed and no upstream migration was touched: every fork
change is a template, a Vue component, a plugin or a helper, and the chat plugin
brings its own two tables (`chat.0001_initial`).

## Build and deploy

The frontend changes on almost every deploy:

```bash
./deploy-vue.sh 172         # next free tag number
```

The script runs the Vite build, assembles a clean docker context from `HEAD`
plus this worktree's `vue3/src` and the built `cookbook/static/vue3`, builds
`atlas-tandoor:2.7.8-kitchen-v<tag>`, bumps the image tag in
`/opt/atlas/compose/tandoor/compose.yml` and calls `atlasctl deploy tandoor`.
`HEAD` is the base on purpose: this checkout is shared with other work in
progress, and the image must not ship it.

A backend or plugin change without a frontend change needs the same tag from a
full build:

```bash
docker build -t atlas-tandoor:2.7.8-kitchen-v<tag> .
```

`atlasctl deploy tandoor` only runs `up -d`; the image has to exist first, and a
locally built image is never rebuilt by it.

After a deploy the browser may keep serving the old bundle from the PWA service
worker — unregister it (or use a private window) before judging a UI change.

## Upstream and drift

[CHANGELOG.md](CHANGELOG.md) lists what the fork adds, by area.

Upstream released **2.7.9** on 2026-12-01: batch delete and check on the shopping
list, admin fields for user preferences, recipe properties for foods with
incomplete data, plus five security advisories — SSRF in the Nextcloud storage
provider, a household cache that survived a batch update, cook logs of private
recipes leaking through the API, books accepting recipes from non-owners, and an
import duplicate check that leaked the existence of private recipes. None of it
is merged here. Merging means rebasing the household's commits over a release;
until that happens the fork sits on the 2.7.8 code base.

Upstream repository, docs and release notes:
<https://github.com/vabene1111/recipes> · <https://docs.tandoor.dev>. Licence and
copyright are upstream's.
