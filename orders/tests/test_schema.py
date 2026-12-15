from drf_spectacular.generators import SchemaGenerator


def component_refs(schema_property):
    options = schema_property.get('oneOf') or schema_property.get('allOf')
    return {option['$ref'].rsplit('/', 1)[-1] for option in options}


class TestOrderStatusHistorySchema:
    def test_from_status_allows_the_blank_first_entry(self):
        schemas = SchemaGenerator().get_schema(request=None, public=True)[
            'components'
        ]['schemas']

        from_status = schemas['OrderStatusHistory']['properties'][
            'from_status'
        ]

        assert component_refs(from_status) == {'OrderStatusEnum', 'BlankEnum'}
        assert schemas['BlankEnum']['enum'] == ['']

    def test_to_status_is_never_blank(self):
        schemas = SchemaGenerator().get_schema(request=None, public=True)[
            'components'
        ]['schemas']

        to_status = schemas['OrderStatusHistory']['properties']['to_status']

        assert component_refs(to_status) == {'OrderStatusEnum'}
