from django.apps import AppConfig


# Tandoor's loader resolves the plugin's app class as ``sorted(dir(module))[1]``
# (see kitchen/apps.py). Keep this module to a single import and this class.
class ChatConfig(AppConfig):
    name = 'recipes.plugins.chat'
    verbose_name = 'Kitchen Chat'
    VERSION = '1.0.0'
    website = ''
    github = ''
    base_url = 'api/plugins/chat/'
    nav_main = ''
    nav_dropdown = ''
    api_router_name = ''
