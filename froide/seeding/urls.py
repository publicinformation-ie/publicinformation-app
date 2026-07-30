from django.urls import path

from .views import MyDraftsView, RequestCreateView, ResponseUploadView

urlpatterns = [
    path("", MyDraftsView.as_view(), name="seeding-drafts"),
    path("new/", RequestCreateView.as_view(), name="seeding-create_request"),
    path(
        "<int:pk>/response/",
        ResponseUploadView.as_view(),
        name="seeding-upload_response",
    ),
]
