"""The photo stack: many photos in, drafts out.

The model is replaced. What runs for real is the grouping (one draft per photo
or one draft for the whole stack), the image encoding, the space switch, the
credit check and the shape of the answer -- the parts that decide whether a
household gets nine drafts or a stack of ten that vanished.
"""

import json
from unittest.mock import patch

import pytest
from cookbook.models import AiProvider, Food, Keyword, Recipe, Unit
from django_scopes import scopes_disabled
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db

URL = '/api/plugins/ai-import/photo-batch/'

# a 1x1 png, the smallest thing that is really an image
PNG = bytes.fromhex(
    '89504e470d0a1a0a0000000d4948445200000001000000010806000000'
    '1f15c4890000000d49444154789c63f8cfc0f01f0005000100ff5a5c55'
    '0000000049454e44ae426082')

ANSWER = {
    'name': 'Omas Apfelkuchen',
    'description': 'Vom Karteikärtchen.',
    'servings': 8,
    'working_time': 70,
    'waiting_time': 0,
    'steps': [
        {'name': 'Teig', 'instruction': 'Mehl, Butter und Zucker verkneten.',
         'ingredients': [{'amount': 300, 'unit': 'g', 'food': 'Mehl'}]},
    ],
    'tags': [],
}


class FakeMessage:
    def __init__(self, content):
        self.content = content


class FakeChoice:
    def __init__(self, content):
        self.message = FakeMessage(content)


class FakeCompletion:
    def __init__(self, content):
        self.choices = [FakeChoice(content)]


def _answer(payload=None):
    return FakeCompletion(json.dumps(payload or ANSWER, ensure_ascii=False))


def _provider(space, url='http://litellm:4000/v1'):
    return AiProvider.objects.create(name='Atlas', space=space, api_key='k',
                                     model_name='atlas-recipe-global', url=url)


@pytest.fixture
def client_for(space_1):
    from cookbook.models import UserSpace
    from cookbook.tests.factories import UserFactory
    from django_scopes import scope

    with scopes_disabled():
        user = UserFactory.create()
        UserSpace.objects.create(user=user, space=space_1, active=True)
        token = Token.objects.create(user=user)
    client = APIClient()
    client.force_authenticate(user)
    client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
    client.user = user

    def chain(request):
        request.space = space_1
        with scopes_disabled():
            with scope(space=space_1):
                return client.handler._get_response(request)

    client.handler._middleware_chain = chain
    client.handler._view_middleware = []
    client.handler._template_response_middleware = []
    client.handler._exception_middleware = []
    return client


@pytest.fixture(autouse=True)
def _allowed_url(settings):
    settings.AI_ALLOWED_URLS = ['http://litellm:4000/v1']


def _photo(name='karte.png'):
    from django.core.files.uploadedfile import SimpleUploadedFile
    return SimpleUploadedFile(name, PNG, content_type='image/png')


def test_ten_photos_are_ten_drafts(client_for, space_1):
    provider = _provider(space_1)
    files = [_photo(f'karte-{i}.png') for i in range(1, 4)]

    with patch('recipes.plugins.ai_import.views.litellm.completion', return_value=_answer()) as completion:
        response = client_for.post(URL, {'files': files, 'mode': 'each',
                                         'ai_provider_id': provider.pk}, format='multipart')

    assert response.status_code == 200, getattr(response, 'data', None)
    body = response.data
    assert len(body['drafts']) == 3
    assert body['errors'] == []
    assert [d['photo'] for d in body['drafts']] == ['karte-1.png', 'karte-2.png', 'karte-3.png']
    assert body['drafts'][0]['recipe']['name'] == 'Omas Apfelkuchen'
    assert completion.call_count == 3


def test_one_photo_is_never_saved_by_itself(client_for, space_1):
    """A draft, not a recipe: the household decides, the stack does not."""
    provider = _provider(space_1)
    with scopes_disabled():
        before = Recipe.objects.count()
    with patch('recipes.plugins.ai_import.views.litellm.completion', return_value=_answer()):
        response = client_for.post(URL, {'files': [_photo()], 'mode': 'each',
                                         'ai_provider_id': provider.pk}, format='multipart')
    assert response.status_code == 200
    with scopes_disabled():
        assert Recipe.objects.count() == before


def test_all_photos_one_recipe_is_one_request(client_for, space_1):
    """Front and back of a card belong in the same request, or the model
    cannot know the two halves describe one cake."""
    provider = _provider(space_1)
    files = [_photo('vorne.png'), _photo('hinten.png')]

    with patch('recipes.plugins.ai_import.views.litellm.completion', return_value=_answer()) as completion:
        response = client_for.post(URL, {'files': files, 'mode': 'one',
                                         'ai_provider_id': provider.pk}, format='multipart')

    assert response.status_code == 200
    assert len(response.data['drafts']) == 1
    assert response.data['drafts'][0]['photos'] == ['vorne.png', 'hinten.png']
    assert completion.call_count == 1
    parts = completion.call_args.kwargs['messages'][1]['content']
    assert sum(1 for p in parts if p['type'] == 'image_url') == 2
    assert parts[1]['image_url']['url'].startswith('data:image/png;base64,')


def test_one_bad_photo_leaves_the_other_drafts_standing(client_for, space_1):
    provider = _provider(space_1)
    files = [_photo('lesbar.png'), SimpleUploadedFileStub()]

    with patch('recipes.plugins.ai_import.views.litellm.completion', return_value=_answer()):
        response = client_for.post(URL, {'files': files, 'mode': 'each',
                                         'ai_provider_id': provider.pk}, format='multipart')

    assert response.status_code == 200
    assert len(response.data['drafts']) == 1
    assert response.data['errors'][0]['photo'] == 'urlaub.pdf'


def SimpleUploadedFileStub():
    from django.core.files.uploadedfile import SimpleUploadedFile
    return SimpleUploadedFile('urlaub.pdf', b'%PDF-1.4', content_type='application/pdf')


def test_a_stack_of_twelve_is_the_limit(client_for, space_1):
    provider = _provider(space_1)
    files = [_photo(f'{i}.png') for i in range(13)]
    response = client_for.post(URL, {'files': files, 'mode': 'each',
                                     'ai_provider_id': provider.pk}, format='multipart')
    assert response.status_code == 400
    assert 'Zu viele Fotos' in str(response.data['msg'])


def test_the_batch_leaves_no_foods_behind_on_a_broken_answer(client_for, space_1):
    provider = _provider(space_1)
    with scopes_disabled():
        before = Food.objects.count()
    bad = FakeCompletion('kein json')
    with patch('recipes.plugins.ai_import.views.litellm.completion', return_value=bad):
        response = client_for.post(URL, {'files': [_photo()], 'mode': 'each',
                                         'ai_provider_id': provider.pk}, format='multipart')
    assert response.status_code == 200
    assert response.data['drafts'] == []
    assert response.data['errors']
    with scopes_disabled():
        assert Food.objects.count() == before


def test_the_household_vocabulary_reaches_the_model(client_for, space_1):
    """The batch is held to the same vocabulary as the other imports; a photo
    is not a licence to invent a Food."""
    provider = _provider(space_1)
    with scopes_disabled():
        Keyword.objects.create(name='Herkunft', space=space_1)
        Keyword.objects.create(name='Herkunft::Österreich', space=space_1)
    with patch('recipes.plugins.ai_import.views.litellm.completion', return_value=_answer()) as completion:
        client_for.post(URL, {'files': [_photo()], 'mode': 'each',
                              'ai_provider_id': provider.pk}, format='multipart')
    text = completion.call_args.kwargs['messages'][1]['content'][0]['text']
    assert 'Herkunft::Österreich' in text
    assert completion.call_args.kwargs['response_format'] == {'type': 'json_object'}


def test_a_draft_never_carries_an_empty_unit(client_for, space_1):
    """The save is the last click, so an empty unit name is a stack of drafts
    that all fail there. Measured 2026-12-05: ``unit.name: ''`` is a 400."""
    provider = _provider(space_1)
    answer = dict(ANSWER)
    answer['steps'] = [{'name': 'Würzen',
                        'instruction': 'Salz und Pfeffer darüber.',
                        'ingredients': [{'amount': 0, 'unit': '', 'food': 'Salz'}]}]
    with patch('recipes.plugins.ai_import.views.litellm.completion', return_value=_answer(answer)):
        response = client_for.post(URL, {'files': [_photo()], 'mode': 'each',
                                         'ai_provider_id': provider.pk}, format='multipart')
    assert response.status_code == 200
    ingredient = response.data['drafts'][0]['recipe']['steps'][0]['ingredients'][0]
    assert ingredient['unit']['name'] == 'Stück'


def test_the_prompt_forbids_an_empty_unit():
    """The rule and the fallback have to agree, or the model keeps writing
    blanks the fallback then silently rewrites."""
    from recipes.plugins.ai_import import prompt
    assert 'nie leer' in prompt.RULES
    assert 'notfalls ""' not in prompt.RULES
