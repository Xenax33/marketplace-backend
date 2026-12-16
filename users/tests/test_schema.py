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
        properties = schema['components']['schemas'][component]['properties']
        operation = schema['paths'][path]['post']
        response_ref = operation['responses']['200']['content'][
            'application/json'
        ]['schema']['$ref']

        assert response_ref.endswith(f'/{component}')
        assert properties['email']['writeOnly'] is True
        assert properties['otp']['writeOnly'] is True
        assert properties['refresh']['readOnly'] is True
        assert properties['access']['readOnly'] is True

    def test_verify_endpoints_need_no_authentication(self, schema):
        for path in (
            '/api/users/auth/signup/verify/',
            '/api/users/auth/login/verify/',
        ):
            assert 'security' not in schema['paths'][path]['post']

    def test_no_separate_token_pair_component(self, schema):
        assert 'TokenPair' not in schema['components']['schemas']
