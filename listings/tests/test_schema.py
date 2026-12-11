from drf_spectacular.generators import SchemaGenerator


def test_my_listing_status_schema_differs_by_direction():
    schemas = SchemaGenerator().get_schema(request=None, public=True)[
        'components'
    ]['schemas']

    def status_ref(component):
        return schemas[component]['properties']['status']['$ref']

    assert status_ref('MyListing').endswith('/ListingStatusEnum')
    assert status_ref('MyListingRequest').endswith(
        '/ListingEditableStatusEnum'
    )
    assert schemas['ListingStatusEnum']['enum'] == [
        'active',
        'hidden',
        'sold_out',
    ]
    assert schemas['ListingEditableStatusEnum']['enum'] == ['active', 'hidden']
