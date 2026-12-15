import pathlib
import re

from users.tests.factories import UserFactory

FACTORY_RANGE_START = 1000
SHARED_PREFIX = re.compile(r'\+1415555(\d{4})')
BACKEND_ROOT = pathlib.Path(__file__).resolve().parents[2]


def hand_written_suffixes():
    for path in BACKEND_ROOT.glob('*/tests/*.py'):
        if path.name == 'factories.py':
            continue
        for match in SHARED_PREFIX.finditer(path.read_text()):
            yield path.relative_to(BACKEND_ROOT), int(match.group(1))


class TestPhoneNumberRanges:
    def test_factory_numbers_start_above_the_hand_written_range(self):
        UserFactory.reset_sequence(0)

        first = UserFactory.build()

        assert str(first.phone_number) == f'+1415555{FACTORY_RANGE_START}'

    def test_hand_written_numbers_stay_below_the_factory_range(self):
        clashing = [
            (str(path), suffix)
            for path, suffix in hand_written_suffixes()
            if suffix >= FACTORY_RANGE_START
        ]

        assert clashing == []
