"""Collect the apps' store and analytics metrics into Firestore for the
private /admin dashboard. Run daily by .github/workflows/metrics.yml.

    python3 scripts/metrics/collect.py            # collect and write
    python3 scripts/metrics/collect.py --dry-run  # collect and print, write nothing

Which apps: apps.json (key → name, Android package, iOS bundle ID, and
optionally a GA4 property ID). What it needs, all from the environment:

    METRICS_SERVICE_ACCOUNT_FILE  path to the Google service account's key
    PLAY_REPORTS_BUCKET           Play Console's reports bucket, pubsite_prod_rev_…
    FIRESTORE_PROJECT             default hallowed-gains-website
    ASC_KEY_ID, ASC_ISSUER_ID     App Store Connect team API key …
    ASC_PRIVATE_KEY               … and its .p8 contents
    ASC_VENDOR_NUMBER             for Sales and Trends

A source whose settings are missing is skipped, and a source that fails is
noted on the dashboard ("notes"), so one broken API never blanks the rest.
README.md → "Metrics dashboard" explains the setup.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import logic  # noqa: E402

# How many days each run collects and rewrites: the stores revise recent
# days, and reports arrive a day or two late, so a month is re-read daily.
DAYS = 35


def _note(notes: list[str], where: str, error: Exception) -> None:
    """Record a failure for the dashboard: where, and a short reason."""
    message = str(error).splitlines()[0][:200] if str(error) else type(error).__name__
    notes.append(f"{where}: {message}")
    print(f"warning: {where}: {message}", file=sys.stderr)


def collect(apps: dict, today: date) -> tuple[dict, dict, list[str]]:
    """Every source for every app: (daily documents, extras, notes)."""
    daily: dict = {}
    extras: dict = {key: {} for key in apps}
    notes: list[str] = []

    # -- Google: Play reports, vitals, reviews; GA4 ---------------------------
    account = os.environ.get("METRICS_SERVICE_ACCOUNT_FILE")
    bucket = os.environ.get("PLAY_REPORTS_BUCKET")
    http = None
    if account:
        from sources import google
        http = google.session(account)
    else:
        notes.append("Google sources skipped: METRICS_SERVICE_ACCOUNT_FILE is not set.")

    for key, app in apps.items():
        package = app.get("android")
        if http and package:
            if bucket:
                try:
                    installs, ratings, sales = google.play_reports(http, bucket, package, today)
                    logic.merge_series(daily, key, "android", installs)
                    logic.merge_series(daily, key, "android",
                                       {d: {"revenue": v} for d, v in sales.items()})
                    latest = max(ratings.items(), default=None)
                    if latest and "totalAverage" in latest[1]:
                        extras[key].setdefault("android", {})["rating"] = {
                            "average": latest[1]["totalAverage"], "date": latest[0]}
                except Exception as e:  # noqa: BLE001 - noted, and the rest carries on
                    _note(notes, f"{app['name']} · Play reports", e)
            try:
                logic.merge_series(daily, key, "android", google.play_vitals(http, package, DAYS))
            except Exception as e:  # noqa: BLE001
                _note(notes, f"{app['name']} · Play vitals", e)
            try:
                extras[key].setdefault("reviews", []).extend(google.play_reviews(http, package))
            except Exception as e:  # noqa: BLE001
                _note(notes, f"{app['name']} · Play reviews", e)
        if http and app.get("ga4Property"):
            try:
                series, monthly = google.ga4_active_users(http, str(app["ga4Property"]), DAYS)
                logic.merge_series(daily, key, "web", series)
                if monthly is not None:
                    extras[key].setdefault("web", {})["activeUsers28"] = monthly
            except Exception as e:  # noqa: BLE001
                _note(notes, f"{app['name']} · GA4", e)
    if http and not bucket:
        notes.append("Play installs, ratings and sales skipped: PLAY_REPORTS_BUCKET is not set.")

    # -- Apple: App Store Connect ----------------------------------------------
    key_id, issuer, private_key = (os.environ.get(n) for n in ("ASC_KEY_ID", "ASC_ISSUER_ID", "ASC_PRIVATE_KEY"))
    vendor = os.environ.get("ASC_VENDOR_NUMBER")
    if key_id and issuer and private_key:
        from sources import apple
        asc = apple.AppStoreConnect(key_id, issuer, private_key)
        app_ids: dict[str, str] = {}
        for key, app in apps.items():
            bundle = app.get("ios")
            if not bundle:
                continue
            try:
                app_id = asc.app_id(bundle)
            except Exception as e:  # noqa: BLE001
                _note(notes, f"{app['name']} · App Store Connect", e)
                continue
            if not app_id:
                notes.append(f"{app['name']}: no App Store Connect app for {bundle}.")
                continue
            app_ids[app_id] = key
            try:
                extras[key].setdefault("reviews", []).extend(asc.reviews(app_id))
            except Exception as e:  # noqa: BLE001
                _note(notes, f"{app['name']} · App Store reviews", e)
            try:
                rating = apple.itunes_rating(bundle)
                if rating:
                    extras[key].setdefault("ios", {})["rating"] = rating
            except Exception as e:  # noqa: BLE001
                _note(notes, f"{app['name']} · App Store rating", e)
            try:
                request_id, created = asc.ongoing_request(app_id)
                if created:
                    notes.append(f"{app['name']}: asked Apple for analytics reports; "
                                 "crashes and sessions appear in a day or two.")
                for name, columns in (apple.CRASHES_REPORT, apple.SESSIONS_REPORT):
                    logic.merge_series(daily, key, "ios", asc.analytics(request_id, name, columns, DAYS))
            except Exception as e:  # noqa: BLE001
                _note(notes, f"{app['name']} · App Store analytics", e)
        if vendor and app_ids:
            for day in logic.days_back(today, DAYS):
                try:
                    by_app = asc.sales_day(vendor, date.fromisoformat(day))
                except Exception as e:  # noqa: BLE001
                    _note(notes, f"App Store sales {day}", e)
                    break
                for app_id, key in app_ids.items():
                    sold = by_app.get(app_id) or {"downloads": 0, "proceeds": {}}
                    values = {"downloads": sold["downloads"]}
                    if sold["proceeds"]:
                        values["proceeds"] = sold["proceeds"]
                    logic.merge_series(daily, key, "ios", {day: values})
        elif not vendor:
            notes.append("App Store downloads and proceeds skipped: ASC_VENDOR_NUMBER is not set.")
    else:
        notes.append("Apple sources skipped: ASC_KEY_ID, ASC_ISSUER_ID and ASC_PRIVATE_KEY are not all set.")

    return daily, extras, notes


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="print the documents instead of writing them")
    parser.add_argument("--apps", default=str(HERE / "apps.json"))
    args = parser.parse_args(argv)

    apps = json.loads(Path(args.apps).read_text())
    today = datetime.now(timezone.utc).date()
    daily, extras, notes = collect(apps, today)
    window = set(logic.days_back(today, DAYS))
    daily = {d: doc for d, doc in daily.items() if d in window}
    latest = logic.build_latest(daily, apps, extras, today,
                                datetime.now(timezone.utc).isoformat(timespec="seconds"), notes)

    if args.dry_run:
        print(json.dumps({"latest": latest, "daily": daily}, indent=2, sort_keys=True))
        return 0

    account = os.environ.get("METRICS_SERVICE_ACCOUNT_FILE")
    if not account:
        print("error: METRICS_SERVICE_ACCOUNT_FILE is needed to write to Firestore", file=sys.stderr)
        return 2
    from sources import google
    http = google.session(account)
    project = os.environ.get("FIRESTORE_PROJECT", "hallowed-gains-website")
    for day, doc in sorted(daily.items()):
        google.write_document(http, project, f"metricsDaily/{day}", doc)
    google.write_document(http, project, "metrics/latest", latest)
    print(f"wrote {len(daily)} days and the summary to {project}; {len(notes)} note(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
