"""Pure logic for the metrics collector: parsing the stores' reports and
shaping what the /admin dashboard reads.

Nothing here touches the network or the clock (dates are passed in), so all
of it is unit-tested in tests/test_logic.py. The fetching lives in
sources/; collect.py wires the two together.

Shapes written to Firestore (see README.md → "Metrics dashboard"):

  metricsDaily/{YYYY-MM-DD}
    { "date": "2026-12-01",
      "apps": { "<app key>": {
          "android": { "installs", "uninstalls", "activeDevices",
                       "crashRate", "anrRate", "revenue": {CUR: amount} },
          "ios":     { "downloads", "proceeds": {CUR: amount},
                       "crashes", "sessions", "activeDevices" },
          "web":     { "activeUsers" } } } }

  metrics/latest
    { "updatedAt", "notes": [...], "apps": { "<app key>": {
        "name", "android": {...summary}, "ios": {...summary},
        "web": {...summary}, "reviews": [...] } } }

A value the source didn't report is simply absent, never 0, so the page can
tell "no data" from "nothing happened".
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable

# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------


def _number(text: str | None) -> float | None:
    """A report cell as a number, or None for blank or unparseable cells.

    Reports format numbers with thousands separators ("1,234") and
    sometimes leave a cell empty for "no data".
    """
    if text is None:
        return None
    cleaned = text.strip().replace(",", "")
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _int(text: str | None) -> int | None:
    value = _number(text)
    return None if value is None else int(round(value))


def decode_play_csv(raw: bytes) -> str:
    """Play Console's bulk reports are UTF-16 (with a byte-order mark);
    older or re-saved ones can be UTF-8. Decode either."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("utf-16")


def _rows(text: str, delimiter: str | None = None) -> list[dict[str, str]]:
    """CSV or TSV text as a list of row dicts (keys stripped). The delimiter
    is sniffed between comma and tab when not given."""
    if delimiter is None:
        first = text.split("\n", 1)[0]
        delimiter = "\t" if first.count("\t") > first.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    return [{(k or "").strip(): (v or "").strip() for k, v in row.items()} for row in reader]


# --------------------------------------------------------------------------
# Google Play
# --------------------------------------------------------------------------


def parse_play_installs(text: str) -> dict[str, dict]:
    """Play's installs overview report (stats/installs/…_overview.csv), by
    date: daily user installs and uninstalls, total user installs, and
    active device installs (devices that have the app now)."""
    out: dict[str, dict] = {}
    for row in _rows(text):
        day = row.get("Date")
        if not day:
            continue
        entry = {
            "installs": _int(row.get("Daily User Installs")),
            "uninstalls": _int(row.get("Daily User Uninstalls")),
            "totalInstalls": _int(row.get("Total User Installs")),
            "activeDevices": _int(row.get("Active Device Installs")),
        }
        out[day] = {k: v for k, v in entry.items() if v is not None}
    return out


def parse_play_ratings(text: str) -> dict[str, dict]:
    """Play's ratings overview report (stats/ratings/…_overview.csv), by
    date: that day's average and the all-time average."""
    out: dict[str, dict] = {}
    for row in _rows(text):
        day = row.get("Date")
        if not day:
            continue
        entry = {
            "dailyAverage": _number(row.get("Daily Average Rating")),
            "totalAverage": _number(row.get("Total Average Rating")),
        }
        out[day] = {k: v for k, v in entry.items() if v is not None}
    return out


def parse_play_sales(text: str, package: str) -> dict[str, dict[str, float]]:
    """Play's monthly sales report (sales/salesreport_YYYYMM.csv): money
    charged for [package], by order date and currency. Refunds and
    cancellations ("Financial Status" other than Charged) are left out."""
    out: dict[str, dict[str, float]] = {}
    for row in _rows(text):
        if row.get("Product ID") != package:
            continue
        if row.get("Financial Status", "Charged") not in ("Charged", ""):
            continue
        day = row.get("Order Charged Date")
        currency = row.get("Currency of Sale")
        amount = _number(row.get("Charged Amount"))
        if not day or not currency or amount is None:
            continue
        by_currency = out.setdefault(day, {})
        by_currency[currency] = round(by_currency.get(currency, 0.0) + amount, 2)
    return out


def parse_play_vitals(response: dict, names: dict[str, str]) -> dict[str, dict]:
    """A Play Developer Reporting API metric-set query response, by date.
    [names] maps the API's metric names to ours, e.g.
    {"crashRate": "crashRate", "anrRate": "anrRate"}."""
    out: dict[str, dict] = {}
    for row in response.get("rows", []):
        start = row.get("startTime") or {}
        try:
            day = date(int(start["year"]), int(start["month"]), int(start["day"])).isoformat()
        except (KeyError, ValueError, TypeError):
            continue
        for metric in row.get("metrics", []):
            ours = names.get(metric.get("metric", ""))
            value = _number((metric.get("decimalValue") or {}).get("value"))
            if ours and value is not None:
                out.setdefault(day, {})[ours] = value
    return out


def parse_play_reviews(response: dict, limit: int = 10) -> list[dict]:
    """The Android Publisher API's reviews (the last week's, with text):
    rating, text and date, newest first. No reviewer names are kept."""
    reviews = []
    for review in response.get("reviews", []):
        comment = ((review.get("comments") or [{}])[0]).get("userComment") or {}
        seconds = (comment.get("lastModified") or {}).get("seconds")
        if not comment.get("text") or seconds is None:
            continue
        reviews.append({
            "store": "android",
            "rating": comment.get("starRating"),
            "text": comment["text"].strip(),
            "date": _date_from_epoch(int(seconds)),
        })
    reviews.sort(key=lambda r: r["date"], reverse=True)
    return reviews[:limit]


def _date_from_epoch(seconds: int) -> str:
    return (date(1970, 1, 1) + timedelta(seconds=seconds)).isoformat()


# --------------------------------------------------------------------------
# Apple
# --------------------------------------------------------------------------

# Product Type Identifiers in Apple's Sales and Trends reports. A first-time
# download is 1 / 1F / 1T / F1 (iPhone, universal, iPad, Mac); 3x are
# re-downloads and 7x updates, which are not new downloads.
APPLE_DOWNLOAD_TYPES = {"1", "1F", "1T", "F1"}


def parse_apple_sales(text: str) -> dict[str, dict]:
    """One day's Sales and Trends summary report (tab-separated), by Apple
    app ID: new downloads, and proceeds by currency. Proceeds are summed
    from every row for that app, including in-app purchases, whose rows
    name the app as their Parent Identifier's app."""
    out: dict[str, dict] = {}
    rows = _rows(text, delimiter="\t")
    # In-app purchase rows carry their app's SKU in Parent Identifier, not
    # its Apple ID: map SKUs to app IDs from the app rows first.
    sku_to_app = {r.get("SKU"): r.get("Apple Identifier") for r in rows if not r.get("Parent Identifier")}
    for row in rows:
        app_id = row.get("Apple Identifier")
        parent = row.get("Parent Identifier")
        if parent:
            app_id = sku_to_app.get(parent, app_id)
        if not app_id:
            continue
        entry = out.setdefault(app_id, {"downloads": 0, "proceeds": {}})
        units = _int(row.get("Units")) or 0
        if row.get("Product Type Identifier") in APPLE_DOWNLOAD_TYPES:
            entry["downloads"] += units
        per_unit = _number(row.get("Developer Proceeds")) or 0.0
        currency = row.get("Currency of Proceeds")
        if per_unit and currency:
            entry["proceeds"][currency] = round(entry["proceeds"].get(currency, 0.0) + per_unit * units, 2)
    return out


def parse_apple_analytics(text: str, columns: dict[str, str]) -> dict[str, dict]:
    """An App Store Connect Analytics report segment (CSV or TSV), summed by
    date. [columns] maps a report column to our name, e.g.
    {"Crashes": "crashes"} or {"Sessions": "sessions",
    "Unique Devices": "activeDevices"}. Rows are split by app version,
    device and so on, so the counts are summed per date."""
    out: dict[str, dict] = {}
    for row in _rows(text):
        day = row.get("Date")
        if not day:
            continue
        totals = out.setdefault(day, {})
        for column, ours in columns.items():
            value = _int(row.get(column))
            if value is not None:
                totals[ours] = totals.get(ours, 0) + value
    return out


def parse_apple_reviews(response: dict, limit: int = 10) -> list[dict]:
    """App Store Connect customer reviews: rating, title, text and date,
    newest first. No reviewer nicknames are kept."""
    reviews = []
    for item in response.get("data", []):
        attrs = item.get("attributes") or {}
        created = (attrs.get("createdDate") or "")[:10]
        body = (attrs.get("body") or "").strip()
        if not created:
            continue
        reviews.append({
            "store": "ios",
            "rating": attrs.get("rating"),
            "title": (attrs.get("title") or "").strip(),
            "text": body,
            "date": created,
        })
    reviews.sort(key=lambda r: r["date"], reverse=True)
    return reviews[:limit]


def parse_itunes_lookup(response: dict) -> dict:
    """The public iTunes lookup (US store): average rating and count."""
    results = response.get("results") or []
    if not results:
        return {}
    first = results[0]
    out = {
        "average": first.get("averageUserRating"),
        "count": first.get("userRatingCount"),
    }
    return {k: v for k, v in out.items() if v is not None}


# --------------------------------------------------------------------------
# GA4 (Google Analytics Data API)
# --------------------------------------------------------------------------


def parse_ga4_daily(response: dict) -> dict[str, dict]:
    """A runReport response with dimension "date" (YYYYMMDD) and metric
    "activeUsers", by ISO date."""
    out: dict[str, dict] = {}
    for row in response.get("rows", []):
        raw = (row.get("dimensionValues") or [{}])[0].get("value", "")
        value = _int((row.get("metricValues") or [{}])[0].get("value"))
        if len(raw) == 8 and value is not None:
            out[f"{raw[:4]}-{raw[4:6]}-{raw[6:]}"] = {"activeUsers": value}
    return out


def parse_ga4_total(response: dict) -> int | None:
    """A runReport response with no dimensions: its single metric value."""
    rows = response.get("rows") or []
    if not rows:
        return None
    return _int((rows[0].get("metricValues") or [{}])[0].get("value"))


# --------------------------------------------------------------------------
# Shaping the documents
# --------------------------------------------------------------------------


def merge_series(target: dict[str, dict], app: str, platform: str, series: dict[str, dict]) -> None:
    """Merge one source's by-date values into the daily documents:
    target[date]["apps"][app][platform] gets series[date]'s fields."""
    for day, values in series.items():
        if not values:
            continue
        doc = target.setdefault(day, {"date": day, "apps": {}})
        doc["apps"].setdefault(app, {}).setdefault(platform, {}).update(values)


def days_back(today: date, count: int) -> list[str]:
    """The [count] ISO dates before [today], oldest first (today excluded:
    the stores report whole days, a day or two late)."""
    return [(today - timedelta(days=n)).isoformat() for n in range(count, 0, -1)]


def _sum(days: Iterable[dict], field: str) -> int | float | None:
    values = [d[field] for d in days if isinstance(d.get(field), (int, float))]
    return sum(values) if values else None


def _sum_money(days: Iterable[dict], field: str) -> dict[str, float]:
    total: dict[str, float] = {}
    for d in days:
        for currency, amount in (d.get(field) or {}).items():
            total[currency] = round(total.get(currency, 0.0) + amount, 2)
    return total


def _latest(days: list[tuple[str, dict]], field: str) -> tuple[str, float] | None:
    """The most recent (date, value) for [field] in date-ordered [days]."""
    for day, values in reversed(days):
        if isinstance(values.get(field), (int, float)):
            return day, values[field]
    return None


@dataclass
class Window:
    """The days a summary covers: the latest reported day and the 7 and 30
    days up to it."""
    today: date

    def last(self, n: int) -> set[str]:
        return set(days_back(self.today, n))


def summarize_platform(daily: dict[str, dict], app: str, platform: str, today: date) -> dict:
    """One app's one platform over the daily documents: 7- and 30-day sums
    of the counts, the latest value of the gauges (active devices, crash and
    ANR rates), and 30-day money."""
    window = Window(today)
    rows = sorted(
        (day, doc["apps"][app][platform])
        for day, doc in daily.items()
        if platform in doc.get("apps", {}).get(app, {})
    )
    last7 = [v for d, v in rows if d in window.last(7)]
    last30 = [v for d, v in rows if d in window.last(30)]
    out: dict = {}
    # Counts add up over a window; daily active users do not (the same
    # person is counted every day), so they are reported as the latest day only.
    for field in ("installs", "uninstalls", "downloads", "crashes", "sessions"):
        week, month = _sum(last7, field), _sum(last30, field)
        if week is not None:
            out[f"{field}7"] = week
        if month is not None:
            out[f"{field}30"] = month
    for field in ("activeDevices", "crashRate", "anrRate", "totalInstalls", "activeUsers"):
        latest = _latest(rows, field)
        if latest:
            out[f"{field}Latest"] = {"date": latest[0], "value": latest[1]}
    for field in ("revenue", "proceeds"):
        money = _sum_money(last30, field)
        if money:
            out[f"{field}30"] = money
    return out


def build_latest(daily: dict[str, dict], apps: dict[str, dict], extras: dict[str, dict],
                 today: date, updated_at: str, notes: list[str]) -> dict:
    """The metrics/latest document: per app and platform summaries, plus
    each app's [extras] (ratings and reviews, which have no daily series)."""
    out_apps = {}
    for key, app in apps.items():
        entry: dict = {"name": app["name"]}
        for platform in ("android", "ios", "web"):
            summary = summarize_platform(daily, key, platform, today)
            extra = (extras.get(key) or {}).get(platform) or {}
            if summary or extra:
                entry[platform] = {**summary, **extra}
        reviews = (extras.get(key) or {}).get("reviews") or []
        if reviews:
            entry["reviews"] = sorted(reviews, key=lambda r: r["date"], reverse=True)[:12]
        out_apps[key] = entry
    return {"updatedAt": updated_at, "notes": notes, "apps": out_apps}


# --------------------------------------------------------------------------
# Firestore's REST value encoding
# --------------------------------------------------------------------------


def to_firestore(value) -> dict:
    """A JSON-like Python value as a Firestore REST `Value`."""
    if value is None:
        return {"nullValue": None}
    if isinstance(value, bool):
        return {"booleanValue": value}
    if isinstance(value, int):
        return {"integerValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    if isinstance(value, str):
        return {"stringValue": value}
    if isinstance(value, (list, tuple)):
        return {"arrayValue": {"values": [to_firestore(v) for v in value]}}
    if isinstance(value, dict):
        return {"mapValue": {"fields": {str(k): to_firestore(v) for k, v in value.items()}}}
    raise TypeError(f"can't store {type(value).__name__} in Firestore")


def firestore_document(data: dict) -> dict:
    """A Python dict as a Firestore REST document body."""
    return {"fields": {k: to_firestore(v) for k, v in data.items()}}
