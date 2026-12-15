import pytest


@pytest.fixture(autouse=True)
def _reset_throttles():
    from app.main import signup_throttle, throttle
    throttle.fails.clear()
    signup_throttle.fails.clear()
    yield
