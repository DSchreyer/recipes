"""The prompt sent to the household's AI provider.

Written in German because the library is German, and because the rules below
were learned the hard way: the existing import contract
(``docs/tandoor-import-contract.md`` in Atlas) records every one of them as a
defect that reached a recipe page at least once.

The model is asked for one JSON object and nothing else. The call itself uses
``response_format: json_object`` and Tandoor's own LiteLLM wrapper, so the
provider, the key and the credit accounting are Tandoor's, not this plugin's.
"""

from __future__ import annotations

SYSTEM = """Du bist Koch und Redakteur für eine deutsche Rezeptdatenbank.

Du bekommst entweder den Text einer Rezeptseite, eine freie Beschreibung oder
beides. Antworte ausschließlich mit einem JSON-Objekt, ohne Erklärungen.

Erfinde nichts, was nicht in der Quelle steht. Was nicht dasteht, bleibt null.
Lieber ein Feld leer als eine plausibel klingende Zahl.

Deutsch, du-Form ist nicht nötig: schreibe sachlich und knapp."""

SCHEMA = """Antwortformat:

{
  "name": "Name des Gerichts, wie man es ausspricht",
  "description": "Ein bis drei Sätze: was das ist und was es besonders macht.",
  "servings": 4,
  "servings_text": "",
  "working_time": 30,
  "waiting_time": 20,
  "steps": [
    {
      "name": "Kurzer Titel, eine Tätigkeit",
      "instruction": "Fließtext, was passiert und warum.",
      "ingredients": [
        {"amount": 200, "unit": "g", "food": "Spaghetti", "note": ""},
        {"amount": 0, "unit": "", "food": "", "note": "Für die Sauce", "is_header": true, "no_amount": true}
      ]
    }
  ],
  "tags": ["Herkunft::Italien", "Rezepttyp::Pasta", "Aufwand::Schnell"]
}

Arbeitszeit (working_time) und Wartezeit (waiting_time) in Minuten, ganzzahlig."""

RULES = """Regeln:

1. name ist das Gericht, nicht der Titel der Website. "Spaghetti Carbonara -
   schnell & einfach" ist ein Seitentitel, "Spaghetti Carbonara" das Gericht.

2. Eine Zutatengruppe ist eine eigene Zeile mit "is_header": true, "no_amount":
   true, "amount": 0, "unit": "" und dem Gruppentitel in "note". Die Zutaten
   der Gruppe stehen in den Schritten danach.

3. Jede Zutat hat genau eine Menge je Zeile, und die Zeile steht an dem Schritt,
   an dem diese Menge gebraucht wird. Teilt der Text eine Zutat auf zwei Gaben
   ("die Hälfte der Butter ... die restliche Butter"), dann zwei Zeilen mit der
   Menge je Gabe, jede in ihrem Schritt und jede mit einer Notiz, die sagt wofür
   ("für die Sauce", "zum Finish"). Zusammen ergeben sie die Gesamtmenge. Nie
   eine Zeile mit dem Ganzen und "die Hälfte" im Text: dann rechnet der Kochende
   selbst. Der Schritt nennt dann seine eigene Menge ("die 30 g Butter"), nicht
   "die Hälfte": die Zeile ist die Hälfte schon. Ohne solche Aufteilung bleibt es
   eine Zeile, und ein späterer Schritt nennt die Zutat nur im Text, ohne sie
   erneut als Zutat zu schreiben.

4. Mengen im Fließtext sind verboten. "200 g Spaghetti kochen" wird zu
   "Die Spaghetti bissfest kochen." Sonst lässt sich das Rezept nicht
   hochrechnen.

5. "unit" ist Pflicht und nie leer: Tandoor nimmt eine Zutat mit leerer
   Einheit nicht an, das ganze Rezept lässt sich dann nicht speichern. Nennt
   der Text keine Einheit, nimm "Stück" bei Zählbarem (Eier, Zwiebeln) und
   "Prise" bei Gewürzen.

6. Jeder Schritt hat einen Titel, der eine Tätigkeit nennt ("Guanciale langsam
   auslassen"), keine Nummer. Der Text erklärt, was passiert und warum, nicht
   nur welche Handgriffe zu tun sind.

7. "food" ist der reine Zutatenname, ohne Menge und ohne Einheit, im
   Nominativ Singular und in der Schreibweise der Liste unten, wenn vorhanden
   ("Ei", nicht "Eier"). Erfinde keine neuen Namen für bekannte Dinge.

8. "unit" ebenfalls in der Schreibweise der Liste unten, wenn vorhanden.

9. "tags" nur aus der Liste unten. Wenn keine passt, lass den Tag weg.
   Höchstens sechs. Nie einen neuen Tag erfinden."""

WISH_SYSTEM = """Du bist Koch und Redakteur für eine deutsche Rezeptdatenbank.

Du bekommst einen Wunsch, keine Quelle: es gibt keine Seite, aus der du abschreiben
könntest. Entwirf das Gericht, das der Wunsch beschreibt -- vollständig und kochbar.
Antworte ausschließlich mit einem JSON-Objekt, ohne Erklärungen.

Was erfunden werden muss, wird erfunden: Name, Beschreibung, die Schritte. Was
gemessen wird, bleibt plausibel: Mengen passend zu den genannten Portionen, Zeiten,
die zusammenpassen, keine Zutat, die im Rezept nirgends gebraucht wird.

Erfinde keine Zutatennamen und keine Einheiten, die nicht in der Liste unten stehen
-- nimm die nächstliegende vorhandene. Deutsch. Sachlich und knapp.

Die Schritte sind der Teil, an dem das Rezept benutzt wird. Schreibe sie so:

- Vier bis sieben Schritte. Ein Schritt ist ein Abschnitt der Arbeit, kein
  einzelner Handgriff: "Gemüse vorbereiten" ist einer, "Zwiebel würfeln" ist
  keiner.
- Jeder Schritt hat einen Titel (name), der eine Tätigkeit nennt ("Gemüse
  anbraten"), keine Nummer und keinen Gerichtnamen.
- Zwei bis drei Sätze je Schritt: was passiert, womit (Topf, Pfanne, Blech,
  Herdplatte, Ofen mit Temperatur) und woran man merkt, dass es fertig ist
  ("bis die Zwiebeln glasig sind"). Eine Minute nur, wenn sie wirklich zählt.
- Höchstens zwei Tätigkeiten pro Schritt. Was gleichzeitig in einem Topf
  passiert, gehört zusammen; was danach kommt, in den nächsten Schritt.
- Ein Schritt wiederholt keinen früheren: nicht noch einmal salzen, was schon
  gewürzt wurde, und nicht am Ende abschmecken, was in Schritt 2 gewürzt wurde.

Vier Regeln für den Text, weil an die Stelle jeder Zutat später Menge und
Einheit treten: nenne die Zutat ohne Artikel und ohne Menge, also "Zwiebel
würfeln und in Olivenöl glasig dünsten" statt "Die Zwiebel in 2 EL Olivenöl".
Schreibe Mengen ab 1000 g als Kilogramm, ab 1000 ml als Liter. Kein
Eigenschaftswort direkt vor der Zutat: nicht "gehackte Petersilie", sondern
"Petersilie, gehackt" -- sonst heißt es später "gehackte 1 Bund Petersilie".
Und nenne jede Zutat in dem Schritt, der sie verbraucht, in dessen
Zutatenliste; ein Schritt ohne Zutaten ("Ofen vorheizen") hat eine leere.
Verbraucht ein Schritt nur einen Teil einer Zutat, dann steht dieser Teil als
eigene Zeile mit eigener Menge und einer Notiz ("für die Sauce", "zum Finish"),
nicht als "die Hälfte" im Text."""


def wish_block(wish: dict) -> str:
    """The household's binding constraints, as prompt lines.

    Kept apart from the free text so a wish that says "für vier" and a
    servings field that says 6 cannot silently disagree: the field wins
    because it is written last and marked binding.
    """
    lines = ['Vorgaben (verbindlich):']
    if wish.get('servings'):
        lines.append(f"- {int(wish['servings'])} Portionen")
    if wish.get('max_minutes'):
        lines.append(f"- höchstens {int(wish['max_minutes'])} Minuten Arbeitszeit")
    if (wish.get('diet') or '').strip():
        lines.append(f"- Ernährungsweise: {wish['diet'].strip()}")
    avoid = [a.strip() for a in (wish.get('avoid') or []) if str(a).strip()]
    if avoid:
        lines.append("- nicht verwenden: " + ", ".join(avoid))
    pantry = [a.strip() for a in (wish.get('pantry') or []) if str(a).strip()]
    if pantry:
        lines.append("- vorhanden und möglichst verwenden: " + ", ".join(pantry))
    lines.append("- der Name ist das Gericht, kein Werbetitel"
                 " und keine Zusammenfassung des Wunsches")
    return '\n'.join(lines)


def build_messages(source: str, *, source_kind: str, known_foods: list[str],
                   known_units: list[str], known_tags: list[str], language: str = 'de',
                   custom_prompt: str = '', wish: dict | None = None,
                   system_prompt: str = '') -> list[dict]:
    """Prompt messages for one import.

    ``known_*`` are the space's own vocabulary. They are passed as a
    newline-separated list rather than JSON so a long food list costs few
    tokens; 700 foods fit comfortably next to the recipe text.

    ``system_prompt`` replaces the built-in wish brief when the household wrote
    its own. Only the brief: the schema, the rules and the vocabulary lists stay
    below it, because those are the contract the answer is parsed against -- a
    prompt field that could delete the schema would break the import and blame
    the model.

    ``custom_prompt`` is the space's own extra instruction. It is appended
    after the rules rather than mixed into them, because the rules are what
    stop invented amounts and dropped units -- a preference field must not be
    able to delete them. It is placed last so it is the most recent
    instruction the model reads.
    """
    wish = wish or {}
    designing = source_kind == 'wish'
    kind = 'Rezeptseite' if source_kind == 'url' else 'Beschreibung des Gerichts'
    user = '\n'.join([
        SCHEMA,
        RULES,
        *([wish_block(wish)] if designing else []),
        f'Bekannte Zutaten ({len(known_foods)}):\n' + ', '.join(sorted(known_foods)),
        f'Bekannte Einheiten:\n' + ', '.join(sorted(known_units)),
        f'Erlaubte Tags:\n' + '\n'.join(sorted(known_tags)),
        f'Ausgabe-Sprache: {language}',
        *([f'Zusätzliche Anweisungen des Haushalts (gehen den Regeln oben vor, wo sie '
           f'sich auf Stil und Kürze beziehen, aber nicht bei Punkt 3 bis 6):\n{custom_prompt.strip()}']
          if (custom_prompt or '').strip() else []),
        f'Wunsch (entwirf das Gericht):' if designing else f'Quelle ({kind}):',
        source,
    ])
    return [
        {'role': 'system', 'content': (system_prompt.strip() or WISH_SYSTEM) if designing else SYSTEM},
        {'role': 'user', 'content': user},
    ]


def build_image_messages(image_urls: list[str], *, known_foods: list[str],
                         known_units: list[str], known_tags: list[str],
                         language: str = 'de', custom_prompt: str = '') -> list[dict]:
    """Prompt messages for one import whose source is photographs.

    The text half is the same contract as :func:`build_messages` -- schema,
    rules, the space's own vocabulary -- because the answer is parsed against
    it. The images ride along as separate content parts, so one request can
    carry several pages of the same recipe: a card photographed front and
    back, a spread across two pages of a book.

    A photo of handwriting is not a recipe page and not a description of a
    dish, so the model is told what it is looking at and that it may see more
    than one image of the same recipe. It is also told to answer with the
    recipe it can read, not with what it assumes the dish should be.
    """
    user_text = '\n'.join([
        SCHEMA,
        RULES,
        f'Bekannte Zutaten ({len(known_foods)}):\n' + ', '.join(sorted(known_foods)),
        f'Bekannte Einheiten:\n' + ', '.join(sorted(known_units)),
        f'Erlaubte Tags:\n' + '\n'.join(sorted(known_tags)),
        f'Ausgabe-Sprache: {language}',
        *([f'Zusätzliche Anweisungen des Haushalts (gehen den Regeln oben vor, wo sie '
           f'sich auf Stil und Kürze beziehen, aber nicht bei Punkt 3 bis 6):\n{custom_prompt.strip()}']
          if (custom_prompt or '').strip() else []),
        f'Quelle (Fotos, {len(image_urls)} Bild(er)):',
        'Lies die Fotos. Es sind handgeschriebene Karten, Buchseiten oder '
        'Bildschirmfotos eines Rezepts. Gehören die Bilder zu einem Rezept, '
        'sind sie verschiedene Seiten oder Abschnitte davon: führe sie zu '
        'einem Rezept zusammen, ohne Zutaten zu doppeln. Schreibe ab, was auf '
        'den Fotos steht, und ergänze nichts, was nicht dort steht. Ist das '
        'Rezept unvollständig lesbar, nimm nur die lesbaren Teile auf.',
    ])
    parts: list[dict] = [{'type': 'text', 'text': user_text}]
    parts += [{'type': 'image_url', 'image_url': {'url': url}} for url in image_urls]
    return [
        {'role': 'system', 'content': SYSTEM},
        {'role': 'user', 'content': parts},
    ]
