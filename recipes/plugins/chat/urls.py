from django.urls import path

from .views import SessionView, TurnView

app_name = 'chat'

urlpatterns = [
    # One turn: the question in, the answer and its cards out.
    path('turn/', TurnView.as_view(), name='turn'),
    # The conversation, for a reload on the phone.
    path('session/', SessionView.as_view(), name='session'),
]
