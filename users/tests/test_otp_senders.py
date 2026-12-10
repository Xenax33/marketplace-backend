import logging

from users.otp_senders import ConsoleOTPSender


def test_console_sender_logs_code(caplog):
    with caplog.at_level(logging.INFO, logger='users.otp_senders'):
        ConsoleOTPSender().send('+14155550199', '123456')

    assert 'OTP for +14155550199: 123456' in caplog.text
