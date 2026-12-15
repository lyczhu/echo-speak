import pytest

from app.adapters.errors import ProviderError, to_provider_error


@pytest.mark.parametrize("status,retryable", [(503, True), (429, True), (401, False), (400, False)])
def test_http_status_decides_retry(status, retryable):
    err = to_provider_error("asr", {"status": status, "message": "x"})
    assert isinstance(err, ProviderError)
    assert err.retryable is retryable


def test_business_code_is_never_retryable():
    err = to_provider_error("tencent-soe", {"code": 4008, "message": "no audio in 15s"})
    assert err.code == "4008"
    assert err.retryable is False
