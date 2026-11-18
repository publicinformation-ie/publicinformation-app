from unittest import mock

from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from froide.account.factories import UserFactory
from froide.outbound_breaker.models import BreakerState

URL = "admin:outbound_breaker_breakerstate_changelist"


class AdminPermTest(TestCase):
    def setUp(self):
        self.state = BreakerState.get()
        self.staff = UserFactory(is_staff=True)
        self.staff.user_permissions.add(
            *Permission.objects.filter(
                content_type__app_label="outbound_breaker",
                codename__in=["view_breakerstate", "change_breakerstate"],
            )
        )
        self.su = UserFactory(is_staff=True, is_superuser=True)

    def _post(self, action):
        data = {
            "action": action,
            "_selected_action": [self.state.pk],
            "confirm": "yes",
        }
        return self.client.post(reverse(URL), data)

    def test_staff_cannot_see_or_run_actions(self):
        self.client.force_login(self.staff)
        resp = self.client.get(reverse(URL))
        self.assertNotContains(resp, "release_all")
        self.assertNotContains(resp, "discard_all_and_ban")
        for action, task in (
            ("release_all", "release_held_messages"),
            ("discard_all_and_ban", "discard_and_ban"),
        ):
            with mock.patch(f"froide.outbound_breaker.admin.{task}") as t:
                self._post(action)
            t.delay.assert_not_called()

    def test_superuser_can_run_both(self):
        self.client.force_login(self.su)
        for action, task in (
            ("release_all", "release_held_messages"),
            ("discard_all_and_ban", "discard_and_ban"),
        ):
            with mock.patch(f"froide.outbound_breaker.admin.{task}") as t:
                self._post(action)
            t.delay.assert_called_once()
