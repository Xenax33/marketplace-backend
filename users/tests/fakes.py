class FakeOTPSender:
    outbox = []

    def send(self, phone_number, code):
        self.outbox.append((str(phone_number), code))
