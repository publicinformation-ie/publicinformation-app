from django.urls import path

from .views import PracticeRequestView

urlpatterns = [
    path("", PracticeRequestView.as_view(), name="practice-make_request"),
]
