# Changelog

Every commit of this fork that is not in upstream. Newest first. Version numbers
are the upstream tag the image is built from plus the deploy tag of
`deploy-vue.sh` (`2.7.8-kitchen-v170` at the time of writing).

## Unreleased — 2026-11-30 … 2026-12-06 · 56 commits

### Recipe view

- The ingredient note is small print in the food's own cell: `.78em`,
  `opacity .62`, beside the food from 700 px up and an italic second line below
  it. No comment icon, no tooltip, no extra column.
- `Merkmale` fold to one line on the recipe page.
- A calendar without thumbnails in the plan, so a week stays one row.

### AI import

- An ingredient that goes into the pot twice is **two rows**, each with its own
  amount and a note naming the helping (`50 g für die Sauce`, `50 g zum Finish`).
  The step names its own amount instead of "die Hälfte"; `{{ ingredients[n] }}`
  therefore resolves per step to the half it needs.
- Prompt rule 3 rewritten for that (it explicitly asked for the opposite until
  now), and the wish prompt says the same.
- A stack of photos: one recipe per photo, or one recipe over all of them.
- No ingredient leaves the import with an empty unit — the save failed at the
  last click otherwise.
- A wish looks in the library before it writes, and the button says what the
  call costs.

### Kitchen planner

- Plan any set of days you pick, not a calendar week; a tap leaves the page as
  it was.
- Breakfast, lunch and dinner as rows, and a dish card can be dropped into one.
- A field on every day reads a sentence and writes the recipe; a dish the
  library lacks is written from the day it is missing on.
- `Vorauswahl`: one quiet strip, five questions (including Fisch), one active
  state for the whole strip, the count sits beside the switch that made it, and
  a Mischung composes while the rest narrow.
- Dish popup: per portion stays the headline, the whole pot is a footnote, the
  `FD` unit is explained once, steps are sentences to cook by, and `178,6 g` is
  written in German notation.

### Home screen

- One scroll, 24 recipe suggestions a page; the scroll ends on the count, the
  suggestions sit under the next days.

### Shelf

- `Rezepte | Alles`: the Grundlagen stay out of the dinner books.

### Search and lists

- Search by ingredient food name (about 1.1 s per search), the caller's rating on
  every recipe list.

### Deployment

- `deploy-vue.sh <tag>` builds the image from `HEAD` plus this worktree's Vue
  sources, so a sibling worker's unfinished backend edit never ships.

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
