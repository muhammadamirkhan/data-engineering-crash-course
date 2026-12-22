"""A small local campaigns API that behaves like a real paginated API.

GET /campaigns?page=1&per_page=50&updated_since=2026-11-01T00:00:00Z

Response:
    {"data": [...], "page": 1, "per_page": 50, "total": 237, "total_pages": 5}

- Records are generated from a fixed seed, so every start serves the same data.
- updated_since returns only records with updated_at strictly later than it.
- FAIL_FIRST=N makes the first N requests return 503, and RATE_LIMIT_FIRST=N
  makes them return 429 with Retry-After, to watch the loader's retries live.
"""

import json
import os
import random
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

TOTAL_CAMPAIGNS = int(os.getenv("TOTAL_CAMPAIGNS", "237"))
MAX_PER_PAGE = 100
CHANNELS = ["search", "social", "display", "email", "video"]
STATUSES = ["active", "paused", "ended"]


def build_campaigns(n: int) -> list[dict]:
    rng = random.Random(42)
    start = datetime(2026, 9, 1, tzinfo=timezone.utc)
    rows = []
    for i in range(1, n + 1):
        budget = round(rng.uniform(500, 20000), 2)
        rows.append(
            {
                "campaign_id": i,
                "name": f"Campaign {i:04d}",
                "channel": rng.choice(CHANNELS),
                "status": rng.choice(STATUSES),
                "budget": budget,
                "spend": round(budget * rng.uniform(0, 1.1), 2),
                "updated_at": (start + timedelta(minutes=rng.randint(0, 90 * 24 * 60)))
                .isoformat()
                .replace("+00:00", "Z"),
            }
        )
    rows.sort(key=lambda r: (r["updated_at"], r["campaign_id"]))
    return rows


CAMPAIGNS = build_campaigns(TOTAL_CAMPAIGNS)
FAILS = {"503": int(os.getenv("FAIL_FIRST", "0")), "429": int(os.getenv("RATE_LIMIT_FIRST", "0"))}


def parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: dict, headers: dict | None = None) -> None:
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:  # noqa: N802 (name required by http.server)
        url = urlparse(self.path)
        if url.path != "/campaigns":
            self._send(404, {"error": "not found"})
            return

        if FAILS["429"] > 0:
            FAILS["429"] -= 1
            self._send(429, {"error": "rate limited"}, {"Retry-After": "1"})
            return
        if FAILS["503"] > 0:
            FAILS["503"] -= 1
            self._send(503, {"error": "service unavailable"})
            return

        q = parse_qs(url.query)
        try:
            page = int(q.get("page", ["1"])[0])
            per_page = min(int(q.get("per_page", ["50"])[0]), MAX_PER_PAGE)
            since = parse_ts(q["updated_since"][0]) if "updated_since" in q else None
        except (ValueError, KeyError):
            self._send(400, {"error": "bad query parameters"})
            return
        if page < 1 or per_page < 1:
            self._send(400, {"error": "page and per_page must be >= 1"})
            return

        rows = [r for r in CAMPAIGNS if since is None or parse_ts(r["updated_at"]) > since]
        total = len(rows)
        total_pages = (total + per_page - 1) // per_page
        start = (page - 1) * per_page
        self._send(
            200,
            {
                "data": rows[start : start + per_page],
                "page": page,
                "per_page": per_page,
                "total": total,
                "total_pages": total_pages,
            },
        )

    def log_message(self, fmt: str, *args) -> None:
        print(f"[mock-api] {self.address_string()} {fmt % args}", flush=True)


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    print(f"[mock-api] serving {len(CAMPAIGNS)} campaigns on http://0.0.0.0:{port}/campaigns", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
