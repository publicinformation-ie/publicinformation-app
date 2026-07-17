from django.urls import path

from . import views

urlpatterns = [
    path("", views.emailconnect_webhook, name="emailconnect-webhook"),
]
