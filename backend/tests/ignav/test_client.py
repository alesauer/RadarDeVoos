import json

import pytest
import requests

from app.integrations.ignav import (
    IgnavAuthError,
    IgnavClient,
    IgnavNotConfiguredError,
    IgnavQuotaError,
    IgnavRateLimitError,
    IgnavResponseError,
    IgnavTimeoutError,
    IgnavUnavailableError,
    IgnavValidationError,
)

from .conftest import BASE


def test_missing_key_never_calls_api(mocked):
    client = IgnavClient("", base_url=BASE)
    assert not client.is_configured
    with pytest.raises(IgnavNotConfiguredError):
        client.search_airports("sao paulo")
    assert len(mocked.calls) == 0


def test_sends_key_header_and_params(mocked):
    mocked.get(f"{BASE}/airports", json=[{"code": "GRU", "name": "Guarulhos", "city": "São Paulo", "country": "BR"}])
    client = IgnavClient("secret-key", base_url=BASE + "/")
    assert client.search_airports("guarulhos", 5)[0]["code"] == "GRU"
    req = mocked.calls[0].request
    assert req.headers["X-Api-Key"] == "secret-key"
    assert "q=guarulhos" in req.url and "limit=5" in req.url


def test_post_sends_json_body(mocked):
    mocked.post(f"{BASE}/fares/one-way", json={"itineraries": []})
    IgnavClient("k", base_url=BASE).one_way({"origin": "GRU"})
    assert json.loads(mocked.calls[0].request.body) == {"origin": "GRU"}


def test_repr_hides_key():
    assert "secret" not in repr(IgnavClient("secret-key"))


@pytest.mark.parametrize(
    "status,exc",
    [
        (400, IgnavValidationError),
        (401, IgnavAuthError),
        (403, IgnavAuthError),
        (402, IgnavQuotaError),
        (424, IgnavUnavailableError),
        (500, IgnavUnavailableError),
        (503, IgnavUnavailableError),
    ],
)
def test_http_errors_are_mapped(mocked, status, exc):
    mocked.post(
        f"{BASE}/fares/one-way",
        status=status,
        json={"error": {"type": "x", "code": "some_code", "message": "provider detail", "field": "origin"}},
    )
    with pytest.raises(exc) as info:
        IgnavClient("k", base_url=BASE).one_way({})
    assert info.value.status_code == status
    assert info.value.code == "some_code"
    assert "provider detail" not in info.value.message  # detalhe do provedor não vai para o usuário


def test_rate_limit_reads_retry_after(mocked):
    mocked.get(f"{BASE}/airports", status=429, headers={"Retry-After": "30"}, json={})
    with pytest.raises(IgnavRateLimitError) as info:
        IgnavClient("k", base_url=BASE).search_airports("rio")
    assert info.value.retry_after == 30.0


def test_timeout(mocked):
    mocked.get(f"{BASE}/airports", body=requests.Timeout())
    with pytest.raises(IgnavTimeoutError):
        IgnavClient("k", base_url=BASE).search_airports("rio")


def test_connection_error(mocked):
    mocked.get(f"{BASE}/airports", body=requests.ConnectionError())
    with pytest.raises(IgnavUnavailableError):
        IgnavClient("k", base_url=BASE).search_airports("rio")


def test_invalid_json(mocked):
    mocked.get(f"{BASE}/airports", body="<html>oops</html>")
    with pytest.raises(IgnavResponseError):
        IgnavClient("k", base_url=BASE).search_airports("rio")


def test_logs_do_not_contain_key(mocked, caplog):
    mocked.get(f"{BASE}/airports", status=401, json={})
    caplog.set_level("DEBUG")
    with pytest.raises(IgnavAuthError):
        IgnavClient("super-secret-key", base_url=BASE).search_airports("rio")
    assert "op=airports" in caplog.text
    assert "super-secret-key" not in caplog.text


def test_uses_configured_timeout(mocked):
    mocked.get(f"{BASE}/airports", json=[])
    client = IgnavClient("k", base_url=BASE, timeout=7)
    client.search_airports("rio")
    assert mocked.calls[0].request.req_kwargs["timeout"] == 7
