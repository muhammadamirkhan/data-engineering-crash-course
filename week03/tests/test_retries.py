"""Task 3: retries with exponential backoff, proven with mocked responses."""

import pytest
import requests
import responses

from ingest_campaigns import ApiError, backoff_delay, get_with_retries
from helpers import URL


@pytest.fixture
def sleeps():
    """Collects the waits instead of really sleeping, so tests run instantly."""
    calls = []
    return calls


def call(sleeps, **kwargs):
    with requests.Session() as s:
        return get_with_retries(s, URL, {"page": 1}, sleep=sleeps.append, **kwargs)


@responses.activate
def test_429_is_retried_then_succeeds(sleeps):
    responses.get(URL, status=429)
    responses.get(URL, status=429)
    responses.get(URL, json={"ok": True}, status=200)

    assert call(sleeps) == {"ok": True}
    assert len(responses.calls) == 3
    assert sleeps == [1.0, 2.0]  # exponential: 1s, then 2s


@responses.activate
@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_5xx_is_retried_then_succeeds(sleeps, status):
    responses.get(URL, status=status)
    responses.get(URL, json={"ok": True}, status=200)

    assert call(sleeps) == {"ok": True}
    assert len(responses.calls) == 2
    assert sleeps == [1.0]


@responses.activate
def test_retry_after_header_is_respected(sleeps):
    responses.get(URL, status=429, headers={"Retry-After": "7"})
    responses.get(URL, json={"ok": True}, status=200)

    call(sleeps)
    assert sleeps == [7.0]


@responses.activate
def test_gives_up_after_max_retries(sleeps):
    for _ in range(4):
        responses.get(URL, status=503)

    with pytest.raises(ApiError, match="Gave up after 3 retries: HTTP 503"):
        call(sleeps, max_retries=3)
    assert len(responses.calls) == 4  # first try + 3 retries
    assert sleeps == [1.0, 2.0, 4.0]


@responses.activate
@pytest.mark.parametrize("status", [400, 401, 403, 404, 422])
def test_other_4xx_fails_immediately(sleeps, status):
    responses.get(URL, status=status, json={"error": "nope"})

    with pytest.raises(ApiError, match=f"HTTP {status} .* not retryable"):
        call(sleeps)
    assert len(responses.calls) == 1  # no retry at all
    assert sleeps == []


@responses.activate
def test_connection_error_is_retried(sleeps):
    responses.get(URL, body=requests.ConnectionError("connection reset"))
    responses.get(URL, json={"ok": True}, status=200)

    assert call(sleeps) == {"ok": True}
    assert sleeps == [1.0]


def test_backoff_is_capped():
    assert [backoff_delay(a, 1.0, 30.0, None) for a in range(7)] == [1, 2, 4, 8, 16, 30, 30]
