"""Task 1: the loop reads every page, stops on the last one, and checks the total."""

import pytest
import requests
import responses
from responses import matchers

from ingest_campaigns import ApiError, fetch_all
from helpers import URL, campaign, page_body


def mock_pages(total: int, per_page: int) -> None:
    records = [campaign(i) for i in range(1, total + 1)]
    pages = max(1, (total + per_page - 1) // per_page)
    for p in range(1, pages + 1):
        chunk = records[(p - 1) * per_page : p * per_page]
        responses.get(
            URL,
            json=page_body(chunk, p, per_page, total),
            match=[matchers.query_param_matcher({"page": str(p), "per_page": str(per_page)})],
        )


@responses.activate
def test_reads_every_page_and_stops_on_the_last():
    mock_pages(total=5, per_page=2)  # pages of 2, 2, 1

    with requests.Session() as s:
        records, total, pages = fetch_all(s, URL, per_page=2, sleep=lambda _: None)

    assert len(responses.calls) == 3  # page 4 is never requested
    assert pages == 3
    assert total == 5
    assert [r["campaign_id"] for r in records] == [1, 2, 3, 4, 5]


@responses.activate
def test_empty_result_makes_one_call():
    responses.get(URL, json=page_body([], 1, 50, 0))

    with requests.Session() as s:
        records, total, _ = fetch_all(s, URL, sleep=lambda _: None)

    assert records == [] and total == 0
    assert len(responses.calls) == 1


@responses.activate
def test_count_mismatch_with_api_total_raises():
    # API claims 3 records but serves only 2 on its single page
    body = page_body([campaign(1), campaign(2)], 1, 50, 3)
    body["total_pages"] = 1
    responses.get(URL, json=body)

    with requests.Session() as s, pytest.raises(ApiError, match="Fetched 2 records but the API reported a total of 3"):
        fetch_all(s, URL, sleep=lambda _: None)


@responses.activate
def test_high_water_mark_is_sent_as_updated_since():
    from datetime import datetime, timezone

    hwm = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
    responses.get(
        URL,
        json=page_body([], 1, 50, 0),
        match=[matchers.query_param_matcher(
            {"page": "1", "per_page": "50", "updated_since": "2026-11-01T12:00:00+00:00"}
        )],
    )

    with requests.Session() as s:
        fetch_all(s, URL, updated_since=hwm, sleep=lambda _: None)
    assert len(responses.calls) == 1
