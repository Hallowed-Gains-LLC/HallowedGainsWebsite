"""Google's side: Play Console's bulk reports (installs, ratings, sales), the
Play Developer Reporting API (crash and ANR rates), the Android Publisher
API (reviews), the GA4 Data API (active users), and Firestore (where the
dashboard reads from).

All of it goes through one service account (METRICS_SERVICE_ACCOUNT_FILE);
README.md → "Metrics dashboard" lists what it must be granted where.
"""

from __future__ import annotations

import io
import urllib.parse
import zipfile
from datetime import date, timedelta

from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

import logic

SCOPES = [
    "https://www.googleapis.com/auth/androidpublisher",
    "https://www.googleapis.com/auth/playdeveloperreporting",
    "https://www.googleapis.com/auth/devstorage.read_only",
    "https://www.googleapis.com/auth/analytics.readonly",
    "https://www.googleapis.com/auth/datastore",
]


def session(service_account_file: str) -> AuthorizedSession:
    """An HTTP session that signs every request as the service account."""
    creds = service_account.Credentials.from_service_account_file(service_account_file, scopes=SCOPES)
    return AuthorizedSession(creds)


def _months(today: date) -> list[str]:
    """This month and last month as YYYYMM: the reports are monthly files,
    and a 30-day window spans two of them."""
    first = today.replace(day=1)
    previous = (first - timedelta(days=1)).replace(day=1)
    return [previous.strftime("%Y%m"), first.strftime("%Y%m")]


def _object(http: AuthorizedSession, bucket: str, name: str) -> bytes | None:
    """One object from the Play reports bucket, or None if it isn't there
    (a month with no data has no file)."""
    url = f"https://storage.googleapis.com/storage/v1/b/{bucket}/o/{urllib.parse.quote(name, safe='')}?alt=media"
    response = http.get(url, timeout=60)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.content


def play_reports(http: AuthorizedSession, bucket: str, package: str, today: date) -> tuple[dict, dict, dict]:
    """Installs, ratings and sales (by date) from Play Console's bucket for
    this month and last."""
    installs: dict = {}
    ratings: dict = {}
    sales: dict = {}
    for month in _months(today):
        raw = _object(http, bucket, f"stats/installs/installs_{package}_{month}_overview.csv")
        if raw:
            installs.update(logic.parse_play_installs(logic.decode_play_csv(raw)))
        raw = _object(http, bucket, f"stats/ratings/ratings_{package}_{month}_overview.csv")
        if raw:
            ratings.update(logic.parse_play_ratings(logic.decode_play_csv(raw)))
        raw = _object(http, bucket, f"sales/salesreport_{month}.zip")
        if raw:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                for member in z.namelist():
                    if member.endswith(".csv"):
                        sales.update(logic.parse_play_sales(logic.decode_play_csv(z.read(member)), package))
    return installs, ratings, sales


def _api_date(day: date) -> dict:
    return {"year": day.year, "month": day.month, "day": day.day}


def play_vitals(http: AuthorizedSession, package: str, days: int) -> dict:
    """Daily crash and ANR rates for the last [days] days the Reporting API
    has finished (it says how fresh its data is; asking past that fails)."""
    base = f"https://playdeveloperreporting.googleapis.com/v1beta1/apps/{package}"
    out: dict = {}
    for metric_set, names in (
        ("crashRateMetricSet", {"crashRate": "crashRate"}),
        ("anrRateMetricSet", {"anrRate": "anrRate"}),
    ):
        info = http.get(f"{base}/{metric_set}", timeout=60)
        info.raise_for_status()
        fresh = next(
            (f.get("latestEndTime") for f in (info.json().get("freshnessInfo") or {}).get("freshnesses", [])
             if f.get("aggregationPeriod") == "DAILY"),
            None,
        )
        if not fresh:
            continue
        end = date(int(fresh["year"]), int(fresh["month"]), int(fresh["day"]))
        start = end - timedelta(days=days)
        body = {
            "timelineSpec": {
                "aggregationPeriod": "DAILY",
                "startTime": {**_api_date(start), "timeZone": {"id": "America/Los_Angeles"}},
                "endTime": {**_api_date(end), "timeZone": {"id": "America/Los_Angeles"}},
            },
            "metrics": list(names),
        }
        response = http.post(f"{base}/{metric_set}:query", json=body, timeout=60)
        response.raise_for_status()
        for day, values in logic.parse_play_vitals(response.json(), names).items():
            out.setdefault(day, {}).update(values)
    return out


def play_reviews(http: AuthorizedSession, package: str) -> list[dict]:
    """The newest reviews with text (the API keeps only the last week's)."""
    url = f"https://androidpublisher.googleapis.com/androidpublisher/v3/applications/{package}/reviews"
    response = http.get(url, params={"maxResults": 50}, timeout=60)
    response.raise_for_status()
    return logic.parse_play_reviews(response.json())


def ga4_active_users(http: AuthorizedSession, property_id: str, days: int) -> tuple[dict, int | None]:
    """Daily active users for the last [days] days, and the 28-day active
    users as of yesterday (the monthly number)."""
    url = f"https://analyticsdata.googleapis.com/v1beta/properties/{property_id}:runReport"
    daily = http.post(url, json={
        "dateRanges": [{"startDate": f"{days}daysAgo", "endDate": "yesterday"}],
        "dimensions": [{"name": "date"}],
        "metrics": [{"name": "activeUsers"}],
    }, timeout=60)
    daily.raise_for_status()
    monthly = http.post(url, json={
        "dateRanges": [{"startDate": "yesterday", "endDate": "yesterday"}],
        "metrics": [{"name": "active28DayUsers"}],
    }, timeout=60)
    monthly.raise_for_status()
    return logic.parse_ga4_daily(daily.json()), logic.parse_ga4_total(monthly.json())


def write_document(http: AuthorizedSession, project: str, path: str, data: dict) -> None:
    """Create or replace one Firestore document (e.g. "metrics/latest").
    The service account writes with Admin rights, past the security
    rules, which let only the signed-in owner read."""
    url = f"https://firestore.googleapis.com/v1/projects/{project}/databases/(default)/documents/{path}"
    response = http.patch(url, json=logic.firestore_document(data), timeout=60)
    response.raise_for_status()
