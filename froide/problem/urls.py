from django.urls import path

from .views import redaction_request_done, report_problem, report_redaction_request

urlpatterns = [
    path("report/message/<int:message_pk>/", report_problem, name="problem-report"),
    path(
        "redaction-request/<int:message_pk>/",
        report_redaction_request,
        name="problem-redaction_request",
    ),
    path(
        "redaction-request/<int:message_pk>/done/",
        redaction_request_done,
        name="problem-redaction_request_done",
    ),
]
