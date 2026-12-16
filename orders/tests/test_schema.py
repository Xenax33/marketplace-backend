from drf_spectacular.generators import SchemaGenerator


class OrderSchemaTest:
    def component_refs(self, schema_property):
        options = schema_property.get('oneOf') or schema_property.get('allOf')
        return {option['$ref'].rsplit('/', 1)[-1] for option in options}


class TestOrderStatusHistorySchema(OrderSchemaTest):
    def test_from_status_allows_the_blank_first_entry(self):
        schemas = SchemaGenerator().get_schema(request=None, public=True)[
            'components'
        ]['schemas']

        from_status = schemas['OrderStatusHistory']['properties'][
            'from_status'
        ]

        assert self.component_refs(from_status) == {
            'OrderStatusEnum',
            'BlankEnum',
        }
        assert schemas['BlankEnum']['enum'] == ['']

    def test_to_status_is_never_blank(self):
        schemas = SchemaGenerator().get_schema(request=None, public=True)[
            'components'
        ]['schemas']

        to_status = schemas['OrderStatusHistory']['properties']['to_status']

        assert self.component_refs(to_status) == {'OrderStatusEnum'}
