from drf_spectacular.generators import SchemaGenerator


class TestWishlistSchema:
    def test_documents_the_wishlist_paths_and_item(self):
        schema = SchemaGenerator().get_schema(request=None, public=True)

        paths = schema['paths']
        created = paths['/api/wishlist/']['post']['responses']['201']
        item = schema['components']['schemas']['WishlistItem']
        reason = item['properties']['unavailable_reason']

        assert created['content']['application/json']['schema'][
            '$ref'
        ].endswith('/WishlistItem')
        assert set(paths['/api/wishlist/{product_pk}/']) == {'delete'}
        assert any(
            option.get('$ref', '').endswith('/WishlistUnavailableReasonEnum')
            for option in reason['oneOf']
        )

    def test_products_document_is_wishlisted(self):
        schema = SchemaGenerator().get_schema(request=None, public=True)

        for component in ('ProductList', 'ProductDetail'):
            field = schema['components']['schemas'][component]['properties'][
                'is_wishlisted'
            ]
            assert field == {'type': 'boolean', 'readOnly': True}
