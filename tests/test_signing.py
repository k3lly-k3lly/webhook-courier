import time

from courier.signing import sign, verify

SECRET = "whsec_test"
BODY = b'{"amount": 10}'


def test_correct_signature_is_accepted():
    now = int(time.time())
    assert verify(SECRET, now, BODY, sign(SECRET, now, BODY))


def test_changed_body_is_rejected():
    now = int(time.time())
    assert not verify(SECRET, now, b'{"amount": 9999}', sign(SECRET, now, BODY))


def test_wrong_secret_is_rejected():
    now = int(time.time())
    assert not verify(SECRET, now, BODY, sign("whsec_other", now, BODY))


def test_old_message_is_rejected():
    old = int(time.time()) - 3600
    assert not verify(SECRET, old, BODY, sign(SECRET, old, BODY))
