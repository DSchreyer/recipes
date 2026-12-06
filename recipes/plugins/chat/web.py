"""The internet: search, read a page, find a photo.

Search goes to Atlas's own SearXNG (``compose/searxng``, internal only), not to
an engine's HTML endpoint. Asked directly, DuckDuckGo, Mojeek and Bing all
refused this host: 202 with a challenge, a captcha page, and a list of YouTube
pages for "grünes curry rezept". The same query through SearXNG answered 29
relevant results from DuckDuckGo and Google CSE, because SearXNG does the work a
browser would.

Pages are read through the importer's own fetcher (``ai_import.source``), so the
size limit and the ``http(s)``-only guard are the ones the household already
reviews recipes through. Photos come from Wikimedia Commons: no key, and a
licence-page URL beside every file. Commons answers 429 when asked in bursts, so
the request carries a descriptive user agent and one retry.
"""

from __future__ import annotations

import os
import time
import requests

from recipes.plugins.ai_import import source

HEADERS = dict(source.HEADERS)
# SearXNG on the shared `frontdoor` network; no published port, no route.
SEARCH_URL = os.environ.get('ATLAS_SEARCH_URL', 'http://searxng:8080/search')
# Wikimedia's user-agent policy asks for a client that names itself, and a
# Chrome string gets rate-limited: the same query answered 429 with the browser
# agent and 200 with this one.
COMMONS_AGENT = 'AtlasKitchenChat/1.0 (https://atlas.tail10ff53.ts.net)'
TIMEOUT = 20
MAX_SNIPPET = 300
COMMONS = 'https://commons.wikimedia.org/w/api.php'
IMAGE_TYPES = ('image/jpeg', 'image/png', 'image/webp')
MAX_IMAGE_BYTES = 12 * 1024 * 1024


class WebError(RuntimeError):
    """The search, the page or the picture did not arrive."""


def search(query: str, limit: int = 6) -> list[dict]:
    """What the household's own search answers, without ranking of our own."""
    query = (query or '').strip()
    if not query:
        raise WebError('Keine Suchanfrage.')
    params = {'q': query, 'format': 'json', 'language': 'de', 'safesearch': '0'}
    try:
        response = requests.get(SEARCH_URL, params=params, headers=HEADERS, timeout=TIMEOUT)
    except requests.exceptions.RequestException as exc:
        raise WebError(f'Die Suche war nicht erreichbar: {exc.__class__.__name__}') from exc
    if response.status_code != 200:
        raise WebError(f'Die Suche antwortete mit {response.status_code}')
    try:
        results = (response.json() or {}).get('results') or []
    except ValueError as exc:
        raise WebError('Die Suche antwortete nicht mit JSON') from exc
    out: list[dict] = []
    for entry in results[:max(1, min(int(limit or 6), 10))]:
        out.append({
            'titel': entry.get('title') or '',
            'url': entry.get('url') or '',
            'auszug': (entry.get('content') or '')[:MAX_SNIPPET],
            'quelle': ', '.join(entry.get('engines') or []),
        })
    return out


def page(url: str) -> dict:
    """One page as readable text, cut where a model stops reading usefully."""
    html = source.fetch_html(url)
    text = source.html_to_text(html)
    return {'url': url, 'text': text[:8000], 'zeichen': len(text)}


def find_images(query: str, limit: int = 5) -> list[dict]:
    """Photo candidates with their Commons page, so a licence can be read."""
    query = (query or '').strip()
    if not query:
        return []
    params = {
        'action': 'query', 'format': 'json', 'generator': 'search',
        'gsrsearch': f'{query} filetype:bitmap', 'gsrnamespace': 6,
        'gsrlimit': max(6, int(limit or 5) * 2),
        'prop': 'imageinfo', 'iiprop': 'url|mime|size', 'iiurlwidth': 1600,
    }
    data = None
    for attempt in range(2):
        try:
            response = requests.get(COMMONS, params=params,
                                    headers={**HEADERS, 'User-Agent': COMMONS_AGENT},
                                    timeout=TIMEOUT)
        except requests.exceptions.RequestException as exc:
            raise WebError(f'Die Bildsuche war nicht erreichbar: {exc.__class__.__name__}') from exc
        if response.status_code == 429 and attempt == 0:
            time.sleep(2)
            continue
        if response.status_code != 200:
            raise WebError(f'Die Bildsuche antwortete mit {response.status_code}')
        try:
            data = response.json()
        except ValueError as exc:
            raise WebError('Die Bildsuche antwortete nicht mit JSON') from exc
        break
    pages = (data.get('query') or {}).get('pages') or {}
    out: list[dict] = []
    for entry in pages.values():
        info = (entry.get('imageinfo') or [{}])[0]
        if (info.get('mime') or '') not in IMAGE_TYPES:
            continue
        if int(info.get('size') or 0) > MAX_IMAGE_BYTES:
            continue
        url = info.get('thumburl') or info.get('url') or ''
        if not url:
            continue
        out.append({
            'url': url,
            'titel': (entry.get('title') or '').replace('File:', ''),
            'seite': info.get('descriptionurl') or '',
        })
        if len(out) >= max(1, min(int(limit or 5), 8)):
            break
    return out
