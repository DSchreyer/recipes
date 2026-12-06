# Tandoor — a household fork

A fork of [Tandoor Recipes](https://github.com/vabene1111/recipes) for one
household, pinned at upstream tag **2.7.8** (`bd52e514`) with 56 commits on top.
Everything below is the difference; for installation, configuration and the
feature set take upstream's documentation: <https://docs.tandoor.dev>.

The fork is not a general-purpose distribution. It carries the household's own
German UI work, and upstream has moved on since the pin — see
[Upstream](#upstream-and-drift) before deploying anything.

## What differs from upstream

| Area | Where | Difference |
|---|---|---|
| Cookbook shelf | `vue3/src/pages/BooksPage.vue`, `components/display/BookCard.vue` | covers are a 2x2 mosaic of the book's own photos, the whole card is the link, Bearbeiten/Löschen behind a kebab, live name filter, `Rezepte \| Alles` keeps the Grundlagen (freezing, salting, stocks) out of the way |
| Inside a book | `vue3/src/pages/BookViewPage.vue`, `BookRecipeTile.vue`, `utils/recipe_axes.ts` | compact tiles instead of full cards, four axis chips, remaining keywords grouped by axis, most-cooked first, one scroll instead of 19 pages |
| Recipe view | `components/display/IngredientsTable.vue`, `RecipeView.vue` | the ingredient note is small print in the food's own cell on the web and an italic second line under 700 px; no bubble, no icon, no column. Merkmale fold to one line |
| Home screen | `vue3/src/pages/HomePage.vue` | one scroll of 24-per-page suggestions, the count ends the scroll, the suggestions sit under the next days |
| Plan | `vue3/src/pages/PlanPage.vue`, `components/plan/*` | breakfast/lunch/dinner as rows a card can be dropped into, a plan for any set of days rather than a calendar week, a dinner pool that reads keyword leaves |
| Kitchen plugin | `recipes/plugins/kitchen/` | picker page, quarter-star ratings, cook log, diary bridge to SparkyFitness — see its README |
| Kitchen chat | `recipes/plugins/chat/`, `vue3/src/plugins/chat/` | `/chat`: a sentence in, dishes out. The model picks a tool (search, detail, planner, Grundlagen, fridge match), each tool answers with real ids, the page draws the cards — see its README |
| AI import | `recipes/plugins/ai_import/` | URL, text and photo-stack import through the plugin's own `/api/` endpoint, per-space prompt and preview; a split ingredient is two rows with its own portion — see its README |
| Search and lists | `cookbook/` | search by ingredient food name, the caller's rating on every recipe list |

Nothing upstream was removed and no upstream migration was touched: every fork
change is a template, a Vue component, a plugin or a helper, and the chat
plugin brings its own two tables (`chat.0001_initial`).

## Build and deploy

The frontend changes on almost every deploy:

```bash
./deploy-vue.sh 170         # next free tag number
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

[CHANGELOG.md](CHANGELOG.md) lists every fork commit on top of the pin.

Upstream released **2.7.9** on 2026-12-01: batch delete on the shopping list,
user-preference admin fields, recipe properties for incomplete foods, plus six
security fixes — SSRF in the Nextcloud storage provider, a household cache that
survived a batch update, cook logs of private recipes leaking through the API,
and recipe books accepting recipes from non-owners. None of it is merged here.
Merging means rebasing 56 commits over a release; until that happens the fork
sits on the 2.7.8 code base.

Upstream repository, docs and release notes:
<https://github.com/vabene1111/recipes> · <https://docs.tandoor.dev>. Licence and
copyright are upstream's.
