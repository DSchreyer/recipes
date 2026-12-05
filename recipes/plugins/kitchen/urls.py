from django.urls import path

from .views import CookedEntryView, CookedView, PickerView, PlanView, SuggestView

app_name = 'kitchen'

urlpatterns = [
    path('', PickerView.as_view(), name='picker'),
    path('plan/', PlanView.as_view(), name='plan'),
    path('gekocht/', CookedView.as_view(), name='cooked'),
    # Three dishes for the home screen, read by the Vue app.
    path('suggest/', SuggestView.as_view(), name='suggest'),
    # One entry of the history: rate, re-date, re-note, delete, cook again.
    path('gekocht/<int:pk>/', CookedEntryView.as_view(), name='cooked_entry'),
]
