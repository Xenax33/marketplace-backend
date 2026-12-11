from drf_spectacular.generators import SchemaGenerator


def test_my_product_status_schema_differs_by_direction():
    schemas = SchemaGenerator().get_schema(request=None, public=True)[
        'components'
    ]['schemas']

    def status_ref(component):
        return schemas[component]['properties']['status']['$ref']

    assert status_ref('MyProduct').endswith('/ProductStatusEnum')
    assert status_ref('MyProductRequest').endswith(
        '/ProductEditableStatusEnum'
    )
    assert schemas['ProductStatusEnum']['enum'] == [
        'active',
        'hidden',
        'sold_out',
    ]
    assert schemas['ProductEditableStatusEnum']['enum'] == ['active', 'hidden']
