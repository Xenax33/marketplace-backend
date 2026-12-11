import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from users.models import User
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_soft_delete_hides_row_from_default_manager(user):
    user.soft_delete()

    assert not User.objects.filter(pk=user.pk).exists()
    assert User.all_objects.filter(pk=user.pk).exists()


def test_soft_delete_updates_only_deleted_at_and_updated_at(user):
    with CaptureQueriesContext(connection) as context:
        user.soft_delete()

    [sql] = [
        query['sql']
        for query in context.captured_queries
        if query['sql'].startswith('UPDATE')
    ]
    assert '"deleted_at"' in sql
    assert '"updated_at"' in sql
    assert '"username"' not in sql


def test_delete_soft_deletes(user):
    user.delete()

    user.refresh_from_db()
    assert user.is_deleted


def test_queryset_delete_soft_deletes(user):
    User.objects.filter(pk=user.pk).delete()

    assert User.all_objects.get(pk=user.pk).is_deleted


def test_restore_makes_row_visible_again(user):
    user.soft_delete()

    user.restore()

    assert User.objects.filter(pk=user.pk).exists()


def test_queryset_restore(user):
    user.soft_delete()

    User.all_objects.filter(pk=user.pk).restore()

    assert User.objects.filter(pk=user.pk).exists()


def test_queryset_deleted_returns_only_soft_deleted_rows(user):
    deleted_user = UserFactory()
    deleted_user.soft_delete()

    deleted_users = list(User.all_objects.deleted())

    assert deleted_users == [deleted_user]
    assert user not in deleted_users


def test_queryset_hard_delete_removes_rows(user):
    User.all_objects.filter(pk=user.pk).hard_delete()

    assert not User.all_objects.filter(pk=user.pk).exists()


def test_hard_delete_removes_row(user):
    user.hard_delete()

    assert not User.all_objects.filter(pk=user.pk).exists()
