import pytest
from drf_spectacular.generators import SchemaGenerator


@pytest.fixture(scope='module')
def schema():
    return SchemaGenerator().get_schema(request=None, public=True)


class TestOTPVerifySchema:
    @pytest.mark.parametrize(
        ('path', 'component'),
        [
            ('/api/users/auth/signup/verify/', 'SignupVerify'),
            ('/api/users/auth/login/verify/', 'LoginVerify'),
        ],
    )
    def test_documents_code_in_and_token_pair_out(
        self, schema, path, component
    ):
        schemas = schema['components']['schemas']
        operation = schema['paths'][path]['post']

        def ref(content):
            return content['application/json']['schema']['$ref']

        assert ref(operation['requestBody']['content']).endswith(
            f'/{component}Request'
        )
        assert ref(operation['responses']['200']['content']).endswith(
            f'/{component}'
        )
        assert set(schemas[f'{component}Request']['properties']) == {
            'email',
            'otp',
        }
        assert set(schemas[component]['properties']) == {'refresh', 'access'}

    def test_verify_endpoints_need_no_authentication(self, schema):
        for path in (
            '/api/users/auth/signup/verify/',
            '/api/users/auth/login/verify/',
        ):
            assert 'security' not in schema['paths'][path]['post']

    def test_no_separate_token_pair_component(self, schema):
        assert 'TokenPair' not in schema['components']['schemas']
