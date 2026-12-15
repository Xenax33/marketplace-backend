import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from core.serializers import BaseModelSerializer

pytestmark = pytest.mark.django_db


class TestBaseModelSerializer:
    def test_update_saves_only_given_fields(self, user):
        with CaptureQueriesContext(connection) as context:
            BaseModelSerializer().update(user, {'bio': 'Hello'})

        [sql] = [query['sql'] for query in context.captured_queries]
        assert '"bio"' in sql
        assert '"updated_at"' in sql
        assert '"username"' not in sql
        user.refresh_from_db()
        assert user.bio == 'Hello'

    def test_update_with_no_fields_saves_only_updated_at(self, user):
        with CaptureQueriesContext(connection) as context:
            BaseModelSerializer().update(user, {})

        [sql] = [query['sql'] for query in context.captured_queries]
        assert '"updated_at"' in sql
        assert '"bio"' not in sql
