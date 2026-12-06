# chat — the kitchen window

Ask in one sentence: *"fünf Hähnchengerichte mit hohem FD-Anteil"*, *"was koche
ich Donnerstag, vegetarisch"*, *"wie ziehe ich einen Fond"*. The model decides
which tool answers; the page draws the dishes the tools found.

`/chat` is a Vue route in Tandoor's own frontend (drawer and phone bottom nav),
backed by `POST /api/plugins/chat/turn/`.

## Shape

| File | Holds |
|---|---|
| `tools.py` | one function and one JSON schema per capability; `SPECS` is the whole specification of what can be asked |
| `library.py` | the library as flat rows — name, photo, axes, ingredient names, nutrition per portion, cached 120 s per space |
| `engine.py` | the tool loop, the German brief, the trace, `AiLog` |
| `models.py` | `ChatSession` / `ChatMessage`, so a reload restores the conversation |
| `vue3/src/plugins/chat/pages/ChatPage.vue` | the page |

Adding a capability means one function in `tools.py`, one schema entry in
`SPECS`, one line in `HANDLERS`. There is no router and no keyword list.

## What it is not

- **Read-only.** Every tool answers; none writes. Planning, shopping and
  saving a new recipe are the next slice and belong behind a tap on a card, so
  the model can never change the household's plan by being wrong.
- **Not streaming.** `gunicorn` runs two sync workers; an open SSE connection
  holds one of them. A turn answers in 3–8 s.
- **Not `litellm.completion`.** That entry point imports its MCP helper
  whenever `tools` is passed, and the `mcp` package is not in this image — a
  `ModuleNotFoundError` before any request leaves. The call goes over HTTP to
  the space's own `AiProvider` row, with the protocol prefix stripped from the
  model name (`openai/atlas-recipe-global` → `atlas-recipe-global`): the
  gateway's key is scoped to the bare alias and answers 403 to the prefixed
  name. Measured 2026-12-06: 0,9 s for a tool call, ~0,0006 $ for a turn.

## The tools (slice 1)

`lage`, `suche_rezepte`, `rezept`, `vorschlaege`, `grundlagen`,
`zutaten_match`, `achsen`.

Each answers with `text` (what the model reads) and `cards` (what the page
draws). A card's id comes from the database, so a tile always opens a recipe
that exists.
