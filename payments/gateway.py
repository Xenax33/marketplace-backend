import uuid

TEST_CARD_NUMBER = '4242424242424242'


class CardDeclinedError(Exception):
    pass


def charge_card(card_number):
    if card_number != TEST_CARD_NUMBER:
        raise CardDeclinedError
    return f'mock_{uuid.uuid4().hex}'
