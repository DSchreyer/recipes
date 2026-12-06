"""One turn of the chat: the model picks tools, the tools answer, the cook reads.

The loop is deliberately small. There is no router, no intent list and no
second model call that judges the first: the schemas in ``tools.py`` are the
whole specification of what the kitchen can be asked, and a new tool is
available to every question the moment it is registered.

Two things this module owns and nothing else does:

* the brief — a short German system message that says what the household means
  by an FD, that every number has to come from a tool, and that the app draws
  the dishes itself so the text stays short;
* the trace — which tool was called with what, kept with the answer, because a
  wrong answer is diagnosed from the trace and not from the wording.
"""

from __future__ import annotations

import json
import re

import requests
from cookbook.models import AiLog

from recipes.plugins.kitchen import plan as kplan
from recipes.plugins.kitchen.wish import provider

from . import library, tools
from .models import ChatMessage, ChatSession

# Five rounds is two more than a well-asked question needs (search, then the
# details of one dish) and stops a model that keeps re-searching.
MAX_ROUNDS = 6
# The model gets the last eight turns: enough for "und für sechs Personen" to
# mean the dish before it, short enough that the prompt does not grow per turn.
HISTORY_TURNS = 8
MAX_TOKENS = 2000
MAX_CARDS = 12
CHAT_FUNCTION = 'CHAT'

# The tools whose cards replace the last set: a second search is a better
# answer to the same question, not a longer list. A detail call adds the one
# dish being talked about beside them. Without this the page showed ten tiles
# under an answer that recommended five — measured on the first live turn.
# Tools whose cards are the answer to the current question, so they replace an
# earlier set rather than piling onto it. A created recipe does too: after
# "leg das an" the tile is the dish that was just written.
SET_TOOLS = frozenset({'suche_rezepte', 'zutaten_match', 'vorschlaege',
                       'rezept_anlegen', 'rezept_importieren'})

EMPHASIS = re.compile(r'\*\*|__|`')


def _plain(text: str) -> str:
    """The page prints text, not markdown: **Oyakodon** was read with its stars."""
    return EMPHASIS.sub('', text)

BRIEF = """Du bist der Küchen-Chat von Atlas, dem Haushalts-Server von Daniel und \
Franziska in Fürth. Du kennst die Rezeptsammlung nur über deine Werkzeuge: was nicht \
aus einem Werkzeugergebnis kommt, weißt du nicht.

Was der Haushalt meint:
- FD ist Gramm Protein je 100 kcal. „Hoher FD" heißt: nach FD sortieren, nicht nach Gramm. \
FD 7 ist gut, ein Hähnchengericht liegt bei 13, eine Sahnesauce unter 2.
- Nährwerte sind pro Portion. „Für sechs Personen" ist eine andere Frage als „für zwei".
- Grundlagen sind Technik- und Referenzseiten (Fonds, Garen, Backen), keine Gerichte.
- Wochentage und „morgen" rechnest du von heute aus.

Wie du antwortest:
- Deutsch, knapp, ohne Floskeln, ohne Anrede, ohne Markdown. Zwei bis vier Sätze.
- Die gefundenen Gerichte zeigt die App selbst als Karten unter deiner Antwort. \
Wiederhole die Liste nicht — sag, welches du empfiehlst und warum, oder was dir fehlt.
- Jede Zahl, jeder Name und jede Rezeptnummer kommt aus einem Werkzeug. Erfinde nichts. \
Wenn ein Werkzeug nichts findet, sag es und schlag die nächste sinnvolle Suche vor.
- Ein Werkzeugergebnis kann mehr Treffer haben als angezeigt; wenn der Haushalt „mehr" \
will, frag mit einem anderen Filter oder einem höheren Limit.
- Anlegen darfst du, aber nur auf Verlangen („leg das an", „nimm das in die Sammlung", \
„speicher das"). Dann rezept_anlegen mit einer Beschreibung aus ein bis drei Sätzen; das \
Foto sucht das Werkzeug selbst. Nenn in der Antwort die neue Nummer und was drin ist. \
Ein bestehendes Rezept änderst und löschst du nie.
- Das Internet ist für das, was die Sammlung nicht hat: web_suche für Rezeptseiten und \
Grundlagen, web_seite um eine Seite zu lesen, rezept_importieren, wenn dort ein Rezept \
steht. Lies die Seite vor dem Importieren, und sag in der Antwort, woher es kommt.
- zutaten_match nennt unter „unbekannt" die Zutaten, die in der Sammlung gar nicht \
vorkommen. Glaub ihm: such nicht ein zweites Mal nach genau diesen Zutaten, sondern \
sag, dass sie fehlen.
- Die Karten unter deiner Antwort sind alles, was die Werkzeuge gefunden haben. Wenn das \
die Frage nicht beantwortet, sag in einem Halbsatz, was die Karten dann zeigen.

Heute ist {date}, {weekday}. Die Sammlung hat {recipes} Rezepte, davon {general} \
Grundlagen-Seiten."""


def _brief(space, rows) -> str:
    today = kplan.timezone.localdate()
    return BRIEF.format(date=today.strftime('%d.%m.%Y'), weekday=kplan.weekday_label(today),
                        recipes=len(rows), general=sum(1 for r in rows if r['general']))


def _history(session: ChatSession) -> list[dict]:
    """The last turns, as the model reads them: text only, no cards."""
    turns = list(session.messages.order_by('-id')[:HISTORY_TURNS])
    out = []
    for message in reversed(turns):
        content = (message.content or '').strip()
        if content:
            out.append({'role': message.role, 'content': content})
    return out


def _trace_line(name: str, args: dict, payload: dict) -> dict:
    """One readable line per call: the tool, its arguments, what came back."""
    text = payload.get('text') if isinstance(payload, dict) else None
    summary = ''
    if isinstance(text, dict):
        for key in ('name', 'geplant', 'treffer', 'gefunden', 'vorschlaege', 'gerichte',
                    'seiten', 'achsen', 'fehler', 'bibliothek'):
            if key in text:
                value = text[key]
                summary = (value if key in ('name', 'fehler')
                           else f'{key}: {len(value) if isinstance(value, (list, dict)) else value}')
                break
    return {'werkzeug': name, 'argumente': args, 'ergebnis': summary,
            'karten': len(payload.get('cards') or []) if isinstance(payload, dict) else 0}


def _wire_model(ai) -> str:
    """The name the gateway itself accepts.

    Tandoor stores `openai/atlas-recipe-global` — the protocol prefix litellm's
    Python client wants. Spoken to over HTTP the gateway wants the bare alias,
    and a key scoped to that alias refuses the prefixed name with a 403 that
    reads like a bad credential. Stripping the prefix is the whole difference.
    """
    name = (ai.model_name or '').strip()
    for prefix in ('openai/', 'openai_like/', 'hosted_vllm/', 'ollama/'):
        if name.startswith(prefix):
            return name[len(prefix):]
    return name


def _call(ai, messages: list[dict]) -> dict:
    """One request to the space's provider, straight over HTTP.

    Not `litellm.completion`: in this image that entry point imports its MCP
    helper whenever `tools` is passed, and the `mcp` package is not installed —
    a ModuleNotFoundError before any request leaves. The HTTP shape is the same
    one measured to answer with tool calls in 0.9 s.
    """
    url = (ai.url or '').rstrip('/') + '/chat/completions'
    body = {
        'model': _wire_model(ai),
        'messages': messages,
        'tools': tools.SPECS,
        'tool_choice': 'auto',
        'max_tokens': MAX_TOKENS,
        'temperature': 0.2,
    }
    response = requests.post(url, json=body, timeout=120,
                             headers={'Authorization': f'Bearer {ai.api_key}',
                                      'Content-Type': 'application/json'})
    if response.status_code != 200:
        raise RuntimeError(f'Provider antwortet {response.status_code}: {response.text[:200]}')
    return response.json()


def _log(space, user, ai, prompt_tokens: int, completion_tokens: int, cost: float) -> None:
    """One AiLog row per turn, so the household's AI spend stays in one place."""
    AiLog.objects.create(
        space=space, created_by=user, ai_provider=ai, function=CHAT_FUNCTION,
        credit_cost=round(cost * 100, 4) if ai.log_credit_cost else 0,
        input_tokens=int(prompt_tokens), output_tokens=int(completion_tokens),
    )


def _message_dict(message: dict) -> dict:
    out: dict = {'role': 'assistant', 'content': message.get('content') or ''}
    calls = message.get('tool_calls') or []
    if calls:
        out['tool_calls'] = []
        for call in calls:
            arguments = (call.get('function') or {}).get('arguments')
            if not isinstance(arguments, str):
                arguments = json.dumps(arguments or {}, ensure_ascii=False)
            out['tool_calls'].append({'id': call.get('id') or f'call_{len(out["tool_calls"])}',
                                      'type': 'function',
                                      'function': {'name': (call.get('function') or {}).get('name'),
                                                   'arguments': arguments}})
    return out


def _run_tool(space, user, request, call_id: str, name: str, raw_arguments: str) -> tuple[dict, str]:
    """Run one tool call. An unknown name or bad JSON is answered, not raised:
    the model can correct itself when it reads what went wrong."""
    handler = tools.HANDLERS.get(name)
    try:
        arguments = json.loads(raw_arguments or '{}')
        if not isinstance(arguments, dict):
            arguments = {}
    except ValueError:
        arguments = {}
    if handler is None:
        payload = {'text': {'fehler': f'Unbekanntes Werkzeug: {name}'}, 'cards': []}
        return payload, json.dumps(payload['text'], ensure_ascii=False)
    try:
        if name in tools.WRITE_HANDLERS:
            payload = handler(space, user, request, **arguments)
        else:
            payload = handler(space, **arguments)
    except TypeError as exc:
        payload = {'text': {'fehler': f'Falsche Argumente für {name}: {exc}'}, 'cards': []}
    except Exception as exc:  # a tool must never take the turn down
        payload = {'text': {'fehler': f'{name} ist gescheitert: {type(exc).__name__}'}, 'cards': []}
    return payload, json.dumps(payload.get('text') or {}, ensure_ascii=False)


def answer(space, user, text: str, session_key: str = '', request=None) -> dict:
    """One question, one answer. Writes both turns and answers with the reply."""
    text = (text or '').strip()
    session = None
    if session_key:
        session = ChatSession.objects.filter(key=session_key, space=space, user=user).first()
    if session is None:
        session = ChatSession.objects.create(space=space, user=user,
                                             title=text[:110])
    if not text:
        return {'session': session.key, 'reply': None}

    ai = provider(space)
    if ai is None:
        return {'session': session.key,
                'reply': {'text': 'Kein AI-Provider eingerichtet.', 'cards': [], 'steps': []}}

    rows = library.rows(space)
    messages = [{'role': 'system', 'content': _brief(space, rows)}]
    messages += _history(session)
    messages.append({'role': 'user', 'content': text})

    ChatMessage.objects.create(session=session, role='user', content=text)

    cards: list[dict] = []
    steps: list[dict] = []
    tokens = 0
    prompt_tokens = 0
    completion_tokens = 0
    cost = 0.0
    said = ''
    for _ in range(MAX_ROUNDS):
        try:
            completion = _call(ai, messages)
        except Exception as exc:
            said = f'Die AI hat nicht geantwortet ({type(exc).__name__}). Noch einmal fragen hilft oft.'
            break
        usage = completion.get('usage') or {}
        prompt_tokens += int(usage.get('prompt_tokens') or 0)
        completion_tokens += int(usage.get('completion_tokens') or 0)
        tokens += int(usage.get('total_tokens') or 0)
        cost += float(usage.get('cost') or 0)
        message = (completion.get('choices') or [{}])[0].get('message') or {}
        messages.append(_message_dict(message))
        calls = message.get('tool_calls') or []
        if not calls:
            said = (message.get('content') or '').strip()
            break
        for call in calls:
            name = (call.get('function') or {}).get('name') or ''
            arguments = (call.get('function') or {}).get('arguments')
            raw = arguments if isinstance(arguments, str) else json.dumps(arguments or {}, ensure_ascii=False)
            try:
                parsed = json.loads(raw or '{}')
            except ValueError:
                parsed = {}
            payload, as_json = _run_tool(space, user, request, call.get('id') or '', name, raw)
            steps.append(_trace_line(name, parsed if isinstance(parsed, dict) else {}, payload))
            fresh = [card for card in payload.get('cards') or [] if card.get('id')]
            if name in SET_TOOLS and fresh:
                cards = fresh
            elif name == 'rezept':
                for card in fresh:
                    if all(card.get('id') != seen.get('id') for seen in cards):
                        cards.append(card)
            messages.append({'role': 'tool', 'tool_call_id': call.get('id') or '',
                             'name': name, 'content': as_json})
    else:
        said = 'Das wurde mir zu lang — bitte enger fragen.'

    if not said:
        said = ('Ich habe dazu nichts gefunden.' if not cards
                else 'Hier ist, was ich dazu in der Sammlung gefunden habe.')
    said = _plain(said).strip()
    cards = cards[:MAX_CARDS]
    try:
        _log(space, user, ai, prompt_tokens, completion_tokens, cost)
    except Exception:  # accounting must never cost an answer
        pass

    ChatMessage.objects.create(session=session, role='assistant', content=said,
                               cards=cards, steps=steps, tokens=tokens, cost=round(cost, 6))
    session.save(update_fields=['updated_at'])
    return {'session': session.key,
            'reply': {'text': said, 'cards': cards, 'steps': steps,
                      'tokens': tokens, 'cost': round(cost, 6)}}
