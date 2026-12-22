URL = "http://api.test/campaigns"


def campaign(i: int, **overrides) -> dict:
    record = {
        "campaign_id": i,
        "name": f"Campaign {i:04d}",
        "channel": "search",
        "status": "active",
        "budget": 1000.0,
        "spend": 250.0,
        "updated_at": f"2026-11-01T00:{i:02d}:00Z",
    }
    record.update(overrides)
    return record


def page_body(records, page, per_page, total) -> dict:
    return {
        "data": records,
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": (total + per_page - 1) // per_page,
    }
