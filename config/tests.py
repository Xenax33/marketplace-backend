from django.urls import reverse


class TestApiDocs:
    def test_schema_is_served(self, client):
        response = client.get(reverse('schema'))

        assert response.status_code == 200
        assert response.content.startswith(b'openapi:')

    def test_swagger_ui_is_served(self, client):
        response = client.get(reverse('swagger_ui'))

        assert response.status_code == 200
        assert b'swagger-ui' in response.content
