import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from reviews.tests.factories import ReviewFactory

pytestmark = pytest.mark.django_db

REVIEW_CHANGELIST = reverse('admin:reviews_review_changelist')


def count_queries(client, url):
    with CaptureQueriesContext(connection) as context:
        client.get(url)
    return len(context.captured_queries)


class TestReviewAdmin:
    def test_columns_are_real_fields_with_id_first(self, admin_client):
        review = ReviewFactory()

        response = admin_client.get(REVIEW_CHANGELIST)

        assert response.context['cl'].list_display == [
            'action_checkbox',
            'id',
            'order',
            'rating',
            'created_at',
            'is_deleted',
        ]
        assert (
            reverse('admin:reviews_review_change', args=[review.pk])
            in response.content.decode()
        )

    def test_changelist_has_no_n_plus_one(self, admin_client):
        ReviewFactory()
        queries_with_one = count_queries(admin_client, REVIEW_CHANGELIST)

        ReviewFactory.create_batch(5)

        assert count_queries(admin_client, REVIEW_CHANGELIST) == (
            queries_with_one
        )
