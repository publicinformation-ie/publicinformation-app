from django.urls import path

from . import views

urlpatterns = [
    path("<str:token>/", views.emailconnect_webhook, name="emailconnect-webhook"),
]
