import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from core.serializers import BaseModelSerializer
from users.models import User

pytestmark = pytest.mark.django_db


class BioSerializer(BaseModelSerializer):
    class Meta:
        model = User
        fields = ('bio',)


def test_update_saves_only_validated_fields(user):
    serializer = BioSerializer(user, data={'bio': 'Hello'}, partial=True)
    serializer.is_valid(raise_exception=True)

    with CaptureQueriesContext(connection) as context:
        serializer.save()

    sql = context.captured_queries[0]['sql']
    assert '"bio"' in sql
    assert '"updated_at"' in sql
    assert '"username"' not in sql
    user.refresh_from_db()
    assert user.bio == 'Hello'
