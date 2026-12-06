# Changelog

What this fork adds to upstream Tandoor. It is not a commit log — grouped by the
part of the app it changes, feature first, fixes folded in. Upstream base is tag
**2.7.8** (`bd52e514`); the first fork commit is from 2026-11-13.

## Kitchen picker plugin — `recipes/plugins/kitchen/`

- A picker page over the recipe library, reached from its own sidebar entry.
- The picker is a funnel, not a wall of 84 chips: `Vorauswahl` asks five
  questions (Region, Klasse, Beilage, Aufwand and what is missing), a *Mischung*
  composes an axis while the others narrow, and the strip says how many dishes
  are left. On a phone it is one filter bar instead of the whole funnel.
- Quarter-star ratings, stored as a decimal — given from the stove, on the
  recipe card, and readable in an editable, searchable cook history with local
  dates and display names.
- A dish popup that keeps you on the plan: per-portion nutrition stays the
  headline, the whole pot is a footnote, `FD` (grams of protein in total) is
  explained once, and the steps are readable there.
- German number and unit notation throughout (`178,6 g`, `0,5`, one full stop
  after a date).
- A wish looks in the library before it writes; a dish the library lacks is
  written from the day it is missing on, and filed under the dinner leaf the pool
  reads.
- The planner rolls the first four days on its own, plans any set of days you
  pick, shows breakfast, lunch, snack and dinner as rows a card can be dropped
  into, and a tap leaves the page as it was.
- A weekday default of *nur Bewährtes*, and a nudge for dishes that were cooked
  but never rated.
- The plan and a cook both become diary entries in SparkyFitness (the diary
  budget follows the provider it has to afford; the key is read from the stack's
  secret file).
- The plan as JSON, so the Atlas site can render the same days.

## Kitchen chat plugin — `recipes/plugins/chat/`

- `/chat`: a sentence in, dishes out. The model picks one tool — search, recipe
  detail, planner, Grundlagen, fridge match — and every tool answers with real
  recipe ids, so the page draws the cards and the prose carries no markup.

## AI import plugin — `recipes/plugins/ai_import/`

- A URL or a request becomes a Tandoor-shaped recipe: per-space settings, an
  editable prompt, a preview, placeholders and images.
- Mounted under `/api/` so Tandoor's token auth reaches it; the client and the
  Website mode in the import dialog call that mount, not upstream's AI endpoint.
- Steps name each ingredient bare so the amount can take its place, and no
  placeholder is ever written whose index points at the wrong ingredient.
- An ingredient that goes into the pot twice is two rows, each with its own
  amount and a note naming the helping (`50 g für die Sauce`, `50 g zum Finish`);
  the step names its own amount instead of "die Hälfte".
- A stack of photos: one recipe per photo, or one recipe over all of them.
- No ingredient leaves the import with an empty unit — the save failed at the
  last click otherwise.

## Recipe wish — `vue3/src/pages/RecipeWishPage.vue`

- A recipe from a sentence rather than a website: servings, time budget, diet and
  what is in the fridge.
- The draft is edited where it is read, not in a second editor: the step field
  shows the sentence, the amount keeps its unit, the unit is picked rather than
  printed, step titles read as headings, and the brief stays the household's.

## Recipe view

- The ingredient note is small print in the food's own cell: `.78em`,
  `opacity .62`, beside the food from 700 px up and an italic second line below.
  No comment icon, no tooltip, no extra column.
- `Merkmale` fold to one line, the similar-recipes block sits on the page instead
  of in the tag column, and `passt dazu` shows the shelf around the dish.

## Search and lists

- Find a recipe through its ingredients' food names, ranked on the recipe's own
  vectors: a search costs about 1.1 s instead of 5.5 s.
- A filter chip bar over sort, rating, working time and every keyword axis; an
  active chip says which filter it is and how to undo it; counts run over the
  whole shelf.
- The grid scrolls instead of paging, the tile tells more, and every recipe list
  carries the caller's rating.
- A failed request is not an empty result, and `times_cooked` no longer answers
  500.

## Home screen — `vue3/src/pages/HomePage.vue`

- Today's plan with a one-tap cook log, in German, with a quieter keyword list.
- One scroll of 24 suggestions a page; the scroll ends on the count and the
  suggestions sit under the next days, where they were asked for.
- A question the home screen can ask: `bis 20`, `bis 30`, `schnell und gut`,
  `überrasch mich`.

## Shelf and books

- Covers are a 2x2 mosaic of the book's own recipe photos, the whole card is the
  link, editing sits behind a kebab, and a live name filter searches the shelf.
- Inside a book: compact tiles instead of full recipe cards, four axis chips,
  the remaining keywords grouped by axis, most-cooked first.
- `Rezepte | Alles`: the Grundlagen stay out of the dinner books.

## Shopping

- One product is one line, whatever it was called in the recipe.

## Deployment

- `deploy-vue.sh <tag>` builds the image from `HEAD` plus this worktree's Vue
  sources, so a sibling worker's unfinished backend edit never ships; old build
  contexts are pruned afterwards.

## Not merged: upstream 2.7.9 (2026-12-01)

Upstream moved to 2.7.9 while this fork stayed on 2.7.8. The release adds batch
delete and check on the shopping list, admin fields for user preferences and
recipe properties for foods with incomplete data, and fixes six issues, five of
them security advisories:

- GHSA-prx6-8h4v-xwfp — SSRF in the Nextcloud storage provider
- GHSA-qh6m-2g74-8mpq — household cache not invalidated on batch update
- GHSA-966w-q86h-97hr — cook logs of private recipes visible through the API
- GHSA-r966-7v5h-6rm2 — only book owners may add recipes to a book
- GHSA-4q9f-j6cr-xr9j — import duplicate check leaked the existence of private
  recipes
- migration 0243 creating a second primary address (#4899)

Until the rebase happens, none of the above is in this image.
