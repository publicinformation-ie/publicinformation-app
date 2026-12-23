from django.db.models import signals
from django.dispatch import receiver

from froide.foirequest.models import FoiAttachment, FoiMessage, FoiRequest

from .client import is_ingest_configured
from .tasks import queue_request_index_update

# Set in pre_save when a save moves content away from a request, and used in
# post_save, so the old request is queued after the move is written.
OLD_REQUEST_ATTR = "_search_gateway_old_request_id"


def _may_move(instance, field, raw, update_fields):
    if raw or instance.pk is None or not is_ingest_configured():
        return False
    return update_fields is None or bool({field, field + "_id"} & set(update_fields))


def _queue_old_request(instance):
    queue_request_index_update(instance.__dict__.pop(OLD_REQUEST_ATTR, None))


@receiver(
    signals.post_save,
    sender=FoiRequest,
    dispatch_uid="search_gateway_foirequest_saved",
)
def foirequest_saved(instance, raw=False, **kwargs):
    if raw:
        return
    queue_request_index_update(instance.pk)


@receiver(
    signals.post_delete,
    sender=FoiRequest,
    dispatch_uid="search_gateway_foirequest_deleted",
)
def foirequest_deleted(instance, **kwargs):
    queue_request_index_update(instance.pk)


@receiver(
    signals.pre_save,
    sender=FoiMessage,
    dispatch_uid="search_gateway_foimessage_pre_save",
)
def foimessage_pre_save(instance, raw=False, update_fields=None, **kwargs):
    if not _may_move(instance, "request", raw, update_fields):
        return
    # _base_manager also sees drafts.
    old_id = (
        FoiMessage._base_manager.filter(pk=instance.pk)
        .values_list("request_id", flat=True)
        .first()
    )
    if old_id != instance.request_id:
        setattr(instance, OLD_REQUEST_ATTR, old_id)


@receiver(
    signals.post_save,
    sender=FoiMessage,
    dispatch_uid="search_gateway_foimessage_saved",
)
def foimessage_saved(instance, raw=False, **kwargs):
    if raw:
        return
    queue_request_index_update(instance.request_id)
    _queue_old_request(instance)


@receiver(
    signals.post_delete,
    sender=FoiMessage,
    dispatch_uid="search_gateway_foimessage_deleted",
)
def foimessage_deleted(instance, **kwargs):
    queue_request_index_update(instance.request_id)


@receiver(
    signals.pre_save,
    sender=FoiAttachment,
    dispatch_uid="search_gateway_foiattachment_pre_save",
)
def foiattachment_pre_save(instance, raw=False, update_fields=None, **kwargs):
    if not _may_move(instance, "belongs_to", raw, update_fields):
        return
    old = (
        FoiAttachment._base_manager.filter(pk=instance.pk)
        .values_list("belongs_to_id", "belongs_to__request_id")
        .first()
    )
    if old is None or old[0] == instance.belongs_to_id:
        return
    if old[1] != instance.belongs_to.request_id:
        setattr(instance, OLD_REQUEST_ATTR, old[1])


@receiver(
    signals.post_save,
    sender=FoiAttachment,
    dispatch_uid="search_gateway_foiattachment_saved",
)
def foiattachment_saved(instance, raw=False, **kwargs):
    if raw:
        return
    request_id = instance.belongs_to.request_id
    queue_request_index_update(request_id)
    _queue_old_request(instance)


@receiver(
    signals.post_delete,
    sender=FoiAttachment,
    dispatch_uid="search_gateway_foiattachment_deleted",
)
def foiattachment_deleted(instance, **kwargs):
    try:
        request_id = instance.belongs_to.request_id
    except FoiMessage.DoesNotExist:
        return
    queue_request_index_update(request_id)
