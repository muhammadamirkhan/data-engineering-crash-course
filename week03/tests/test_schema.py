"""Task 4: a renamed required field stops the run instead of loading NULLs."""

import pytest
import requests
import responses

import ingest_campaigns
from ingest_campaigns import SchemaError, fetch_all, validate_records
from helpers import URL, campaign, page_body


def renamed(i: int) -> dict:
    record = campaign(i)
    record["campaignId"] = record.pop("campaign_id")  # the upstream rename
    return record


@responses.activate
def test_renamed_campaign_id_fails_loudly():
    responses.get(URL, json=page_body([campaign(1), renamed(2)], 1, 50, 2))

    with requests.Session() as s, pytest.raises(SchemaError) as err:
        fetch_all(s, URL, sleep=lambda _: None)

    message = str(err.value)
    assert "campaign_id" in message      # what is missing
    assert "campaignId" in message       # what showed up instead
    assert "record 1" in message         # where


def test_null_required_field_also_fails():
    with pytest.raises(SchemaError, match="campaign_id"):
        validate_records([campaign(1, campaign_id=None)], page=1)


def test_extra_fields_alone_are_fine():
    validate_records([campaign(1, new_optional_field="x")], page=1)


@responses.activate
def test_nothing_is_written_when_schema_breaks(monkeypatch):
    """The rename is on page 2: page 1 was valid, but still nothing is loaded."""
    responses.get(URL, json=page_body([campaign(1)], 1, 1, 2))
    responses.get(URL, json=page_body([renamed(2)], 2, 1, 2))

    writes = []
    monkeypatch.setattr(ingest_campaigns, "ensure_tables", lambda conn: None)
    monkeypatch.setattr(ingest_campaigns, "get_high_water_mark", lambda conn, source: None)
    monkeypatch.setattr(ingest_campaigns, "load", lambda conn, records, source: writes.append(records))

    with requests.Session() as s, pytest.raises(SchemaError):
        ingest_campaigns.ingest(s, conn=None, api_url=URL, per_page=1, sleep=lambda _: None)

    assert writes == []
