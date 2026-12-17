"""Apple's side, through the App Store Connect API: daily downloads and
proceeds (Sales and Trends), crashes and sessions (Analytics Reports), and
reviews; plus the public iTunes lookup for the average rating.

Signs in with a team API key (ASC_KEY_ID, ASC_ISSUER_ID, ASC_PRIVATE_KEY);
sales reports also need the vendor number (ASC_VENDOR_NUMBER). README.md →
"Metrics dashboard" says where to find each.
"""

from __future__ import annotations

import gzip
import time
from datetime import date

import jwt
import requests

import logic

API = "https://api.appstoreconnect.apple.com/v1"

# Analytics Reports the dashboard reads, and the columns it sums. Apple names
# reports and columns in plain words; if a name differs from these, the
# collector notes it on the dashboard (it is matched case-insensitively).
CRASHES_REPORT = ("App Crashes", {"Crashes": "crashes"})
SESSIONS_REPORT = ("App Sessions Standard", {"Sessions": "sessions", "Unique Devices": "activeDevices"})


class AppStoreConnect:
    """A small App Store Connect API client: a fresh signed token per
    request (they last at most 20 minutes)."""

    def __init__(self, key_id: str, issuer_id: str, private_key: str):
        self.key_id, self.issuer_id, self.private_key = key_id, issuer_id, private_key

    def _token(self) -> str:
        now = int(time.time())
        return jwt.encode(
            {"iss": self.issuer_id, "iat": now, "exp": now + 15 * 60, "aud": "appstoreconnect-v1"},
            self.private_key, algorithm="ES256", headers={"kid": self.key_id, "typ": "JWT"},
        )

    def get(self, path: str, params: dict | None = None, raw: bool = False):
        url = path if path.startswith("http") else f"{API}{path}"
        headers = {"Authorization": f"Bearer {self._token()}"}
        if raw:
            headers["Accept"] = "application/a-gzip"
        response = requests.get(url, params=params, headers=headers, timeout=60)
        return response

    def json(self, path: str, params: dict | None = None) -> dict:
        response = self.get(path, params)
        response.raise_for_status()
        return response.json()

    def post(self, path: str, body: dict) -> dict:
        response = requests.post(f"{API}{path}", json=body, timeout=60,
                                 headers={"Authorization": f"Bearer {self._token()}"})
        response.raise_for_status()
        return response.json()

    # -- apps ----------------------------------------------------------------

    def app_id(self, bundle_id: str) -> str | None:
        """The App Store Connect app ID for a bundle ID (also an app not yet
        on the store, like one only on TestFlight)."""
        data = self.json("/apps", {"filter[bundleId]": bundle_id, "fields[apps]": "bundleId"}).get("data") or []
        return data[0]["id"] if data else None

    # -- Sales and Trends ------------------------------------------------------

    def sales_day(self, vendor: str, day: date) -> dict:
        """One day's summary sales report, by Apple app ID. A day with no
        sales at all has no report (404), which is an empty day."""
        response = self.get("/salesReports", {
            "filter[frequency]": "DAILY",
            "filter[reportDate]": day.isoformat(),
            "filter[reportSubType]": "SUMMARY",
            "filter[reportType]": "SALES",
            "filter[vendorNumber]": vendor,
            "filter[version]": "1_1",
        }, raw=True)
        if response.status_code == 404:
            return {}
        response.raise_for_status()
        return logic.parse_apple_sales(gzip.decompress(response.content).decode("utf-8"))

    # -- reviews -----------------------------------------------------------------

    def reviews(self, app_id: str) -> list[dict]:
        data = self.json(f"/apps/{app_id}/customerReviews", {"sort": "-createdDate", "limit": 20})
        return logic.parse_apple_reviews(data)

    # -- Analytics Reports -------------------------------------------------------

    def ongoing_request(self, app_id: str) -> tuple[str, bool]:
        """The app's ONGOING analytics report request, creating it if there
        is none. Returns (request id, created now). After creating one,
        Apple takes a day or two to produce the first reports."""
        data = self.json(f"/apps/{app_id}/analyticsReportRequests").get("data") or []
        for item in data:
            if (item.get("attributes") or {}).get("accessType") == "ONGOING":
                return item["id"], False
        created = self.post("/analyticsReportRequests", {"data": {
            "type": "analyticsReportRequests",
            "attributes": {"accessType": "ONGOING"},
            "relationships": {"app": {"data": {"type": "apps", "id": app_id}}},
        }})
        return created["data"]["id"], True

    def analytics(self, request_id: str, report_name: str, columns: dict[str, str], newest: int) -> dict:
        """The newest [newest] daily instances of one named report, summed
        by date with [columns]. Empty if the report doesn't exist yet."""
        reports = self.json(f"/analyticsReportRequests/{request_id}/reports").get("data") or []
        report = next((r for r in reports
                       if (r.get("attributes") or {}).get("name", "").lower() == report_name.lower()), None)
        if not report:
            return {}
        instances = self.json(f"/analyticsReports/{report['id']}/instances",
                              {"filter[granularity]": "DAILY", "limit": 200}).get("data") or []
        instances.sort(key=lambda i: (i.get("attributes") or {}).get("processingDate", ""), reverse=True)
        out: dict = {}
        for instance in instances[:newest]:
            segments = self.json(f"/analyticsReportInstances/{instance['id']}/segments").get("data") or []
            for segment in segments:
                url = (segment.get("attributes") or {}).get("url")
                if not url:
                    continue
                body = requests.get(url, timeout=120)
                body.raise_for_status()
                text = gzip.decompress(body.content).decode("utf-8")
                for day, values in logic.parse_apple_analytics(text, columns).items():
                    bucket = out.setdefault(day, {})
                    for k, v in values.items():
                        bucket[k] = bucket.get(k, 0) + v
        return out


def itunes_rating(bundle_id: str) -> dict:
    """The average rating and count in the US store (public, no sign-in)."""
    response = requests.get("https://itunes.apple.com/lookup",
                            params={"bundleId": bundle_id, "country": "us"}, timeout=30)
    response.raise_for_status()
    return logic.parse_itunes_lookup(response.json())
