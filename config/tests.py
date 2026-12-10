from django.urls import reverse


def test_schema_is_served(client):
    response = client.get(reverse('schema'))

    assert response.status_code == 200


def test_swagger_ui_is_served(client):
    response = client.get(reverse('swagger_ui'))

    assert response.status_code == 200
