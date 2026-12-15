import pytest

from payments import gateway


class TestChargeCard:
    def test_test_card_is_charged(self):
        transaction_id = gateway.charge_card(gateway.TEST_CARD_NUMBER)

        assert transaction_id.startswith('mock_')

    def test_each_charge_gets_a_unique_transaction_id(self):
        first = gateway.charge_card(gateway.TEST_CARD_NUMBER)
        second = gateway.charge_card(gateway.TEST_CARD_NUMBER)

        assert first != second

    @pytest.mark.parametrize(
        'number', ['4000000000000002', '5555555555554444', '4242424242424241']
    )
    def test_any_other_card_is_declined(self, number):
        with pytest.raises(gateway.CardDeclinedError):
            gateway.charge_card(number)
