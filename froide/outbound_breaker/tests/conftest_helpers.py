from froide.account.factories import UserFactory
from froide.foirequest.tests.factories import FoiMessageFactory, FoiRequestFactory


def make_message(user=None, public_body=None, **kw):
    user = user or UserFactory()
    req_kw = {"user": user}
    if public_body is not None:
        req_kw["public_body"] = public_body
    req = FoiRequestFactory(**req_kw)
    return FoiMessageFactory(
        request=req, sent=False, is_response=False, sender_user=user, **kw
    )
