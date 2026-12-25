from django.db import connection

import pytest

from ..models import Application


@pytest.mark.django_db
def test_application_insert_without_registration_source():
    """
    Code that predates the column can still insert applications after the
    migration has run, e.g. while a deploy is in progress.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            INSERT INTO {Application._meta.db_table} (
                client_id, redirect_uris, post_logout_redirect_uris, client_type,
                authorization_grant_type, client_secret, hash_client_secret, name,
                skip_authorization, algorithm, allowed_origins, description,
                homepage, image_url, auto_approve_scopes
            ) VALUES (
                'old-code', '', '', 'public', 'authorization-code', '', true,
                'Old code', false, '', '', '', '', '', ''
            ) RETURNING registration_source
            """  # noqa: S608
        )
        assert cursor.fetchone() == ("manual",)
