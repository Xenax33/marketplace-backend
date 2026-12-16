from drf_spectacular.generators import SchemaGenerator


class TestConversationSchema:
    def test_starting_a_conversation_documents_the_conversation_response(
        self,
    ):
        schema = SchemaGenerator().get_schema(request=None, public=True)

        created = schema['paths']['/api/chat/conversations/']['post'][
            'responses'
        ]['201']

        response_schema = created['content']['application/json']['schema']
        assert response_schema['$ref'].endswith('/Conversation')
