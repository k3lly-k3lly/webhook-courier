from courier.config import settings
from courier.retry import delay_seconds


def test_wait_doubles_with_jitter():
    for attempts, longest in [(1, 10), (2, 20), (3, 40), (4, 80)]:
        for _ in range(100):
            assert longest / 2 <= delay_seconds(attempts) <= longest


def test_wait_never_passes_the_maximum():
    assert delay_seconds(50) <= settings.retry_max_seconds
