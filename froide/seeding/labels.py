from django.utils.translation import gettext_lazy as _

# Single source of truth for how a seeded, off-platform request describes
# itself. MessageKind.IMPORT's upstream label ("automatically imported") is
# accurate but reads as a system artefact; the public page has to say plainly
# that no correspondence passed through this platform.
OFF_PLATFORM_KIND_LABEL = _("correspondence made outside publicinformation.ie")

OFF_PLATFORM_NOTICE_HEADING = _("This request was not made through this site")

OFF_PLATFORM_NOTICE_BODY = _(
    "This FOI request was submitted to the public body outside "
    "publicinformation.ie, and the response was received by email. The "
    "correspondence and records shown here were supplied by the requester and "
    "published on their behalf. No message on this page was sent or received "
    "by publicinformation.ie."
)
