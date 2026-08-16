from django.test import TestCase

from froide.foirequest.tests.factories import make_world

from ..factories import PublicBodyFactory
from ..forms import MultiplePublicBodyForm, PublicBodyForm
from ..models import PublicBody


class PublicBodyFormTest(TestCase):
    def setUp(self):
        make_world()
        self.no_email_pb = PublicBodyFactory.create(email="", confirmed=True)

    def test_publicbody_form_accepts_no_email_body(self):
        form = PublicBodyForm(data={"publicbody": str(self.no_email_pb.pk)})
        self.assertTrue(form.is_valid())
        self.assertEqual(list(form.get_publicbodies()), [self.no_email_pb])

    def test_multiple_publicbody_form_accepts_no_email_body(self):
        form = MultiplePublicBodyForm(data={"publicbody": [str(self.no_email_pb.pk)]})
        self.assertTrue(form.is_valid())
        self.assertEqual(list(form.get_publicbodies()), [self.no_email_pb])

    def test_form_queryset_is_unfiltered(self):
        form = PublicBodyForm()
        self.assertTrue(
            form.fields["publicbody"].queryset.filter(pk=self.no_email_pb.pk).exists()
        )
        # still excludes unconfirmed bodies
        unconfirmed = PublicBodyFactory.create(confirmed=False)
        self.assertFalse(
            form.fields["publicbody"].queryset.filter(pk=unconfirmed.pk).exists()
        )
        self.assertTrue(PublicBody._default_manager.filter(pk=unconfirmed.pk).exists())
