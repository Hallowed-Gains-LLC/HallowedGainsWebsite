"""Tests for the collector's pure logic (scripts/metrics/logic.py).

    python3 -m unittest discover -s scripts/metrics/tests -t scripts/metrics

The samples copy each report's real header names, so a parser that drifts
from them fails here first.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import logic  # noqa: E402

PLAY_INSTALLS = (
    "Date,Package Name,Daily Device Installs,Daily Device Uninstalls,Daily Device Upgrades,"
    "Total User Installs,Daily User Installs,Daily User Uninstalls,Active Device Installs,"
    "Install events,Update events,Uninstall events\n"
    "2026-11-30,com.example,5,1,3,\"1,204\",4,1,812,6,3,1\n"
    "2026-12-01,com.example,7,0,2,\"1,210\",6,0,818,7,2,0\n"
)

APPLE_SALES = "\t".join([
    "Provider", "Provider Country", "SKU", "Developer", "Title", "Version", "Product Type Identifier",
    "Units", "Developer Proceeds", "Begin Date", "End Date", "Customer Currency", "Country Code",
    "Currency of Proceeds", "Apple Identifier", "Customer Price", "Promo Code", "Parent Identifier",
]) + "\n" + "\n".join("\t".join(r) for r in [
    ["APPLE", "US", "IB", "HG", "Idle Bible", "1.0", "1F", "3", "2.79", "12/01/2026", "12/01/2026",
     "USD", "US", "USD", "111", "3.99", "", ""],
    ["APPLE", "US", "IB", "HG", "Idle Bible", "1.0", "7F", "10", "0", "12/01/2026", "12/01/2026",
     "USD", "US", "USD", "111", "0", "", ""],
    ["APPLE", "CA", "IB", "HG", "Idle Bible", "1.0", "1F", "1", "3.50", "12/01/2026", "12/01/2026",
     "CAD", "CA", "CAD", "111", "4.99", "", ""],
    ["APPLE", "US", "IB.tip", "HG", "Tip", "", "IA1", "2", "0.70", "12/01/2026", "12/01/2026",
     "USD", "US", "USD", "999", "0.99", "", "IB"],
    ["APPLE", "US", "ASWTP", "HG", "A Simple Way to Pray", "2.0", "1F", "12", "0", "12/01/2026",
     "12/01/2026", "USD", "US", "USD", "222", "0", "", ""],
])


class PlayTest(unittest.TestCase):
    def test_installs_by_date_with_thousands_separators(self):
        out = logic.parse_play_installs(PLAY_INSTALLS)
        self.assertEqual(out["2026-12-01"], {"installs": 6, "uninstalls": 0, "totalInstalls": 1210, "activeDevices": 818})
        self.assertEqual(out["2026-11-30"]["totalInstalls"], 1204)

    def test_utf16_reports_decode(self):
        self.assertEqual(logic.decode_play_csv(PLAY_INSTALLS.encode("utf-16")), PLAY_INSTALLS)
        self.assertEqual(logic.decode_play_csv(PLAY_INSTALLS.encode("utf-8-sig")), PLAY_INSTALLS)

    def test_ratings(self):
        text = "Date,Package Name,Daily Average Rating,Total Average Rating\n2026-12-01,com.example,NA,4.82\n"
        self.assertEqual(logic.parse_play_ratings(text), {"2026-12-01": {"totalAverage": 4.82}})

    def test_sales_only_this_package_and_charged(self):
        text = (
            "Order Number,Order Charged Date,Financial Status,Product ID,Currency of Sale,Charged Amount\n"
            "GPA.1,2026-12-01,Charged,com.idlebible.idle_bible,USD,3.99\n"
            "GPA.2,2026-12-01,Charged,com.idlebible.idle_bible,USD,3.99\n"
            "GPA.3,2026-12-01,Refund,com.idlebible.idle_bible,USD,3.99\n"
            "GPA.4,2026-12-01,Charged,com.other,USD,9.99\n"
            "GPA.5,2026-12-02,Charged,com.idlebible.idle_bible,EUR,3.49\n"
        )
        self.assertEqual(logic.parse_play_sales(text, "com.idlebible.idle_bible"),
                         {"2026-12-01": {"USD": 7.98}, "2026-12-02": {"EUR": 3.49}})

    def test_vitals(self):
        response = {"rows": [
            {"startTime": {"year": 2026, "month": 12, "day": 1},
             "metrics": [{"metric": "crashRate", "decimalValue": {"value": "0.0042"}},
                         {"metric": "somethingElse", "decimalValue": {"value": "1"}}]},
        ]}
        self.assertEqual(logic.parse_play_vitals(response, {"crashRate": "crashRate"}),
                         {"2026-12-01": {"crashRate": 0.0042}})

    def test_reviews_keep_no_names_and_need_text(self):
        response = {"reviews": [
            {"authorName": "Somebody", "comments": [{"userComment": {
                "text": " Lovely app ", "starRating": 5, "lastModified": {"seconds": "1764547200"}}}]},
            {"authorName": "Nobody", "comments": [{"userComment": {"starRating": 1, "lastModified": {"seconds": "1"}}}]},
        ]}
        reviews = logic.parse_play_reviews(response)
        self.assertEqual(reviews, [{"store": "android", "rating": 5, "text": "Lovely app", "date": "2025-12-01"}])


class AppleTest(unittest.TestCase):
    def test_sales_downloads_and_proceeds_by_app(self):
        out = logic.parse_apple_sales(APPLE_SALES)
        # 3 + 1 first downloads (updates don't count); proceeds per currency,
        # including the tip, filed under its parent app by SKU.
        self.assertEqual(out["111"], {"downloads": 4, "proceeds": {"USD": 9.77, "CAD": 3.5}})
        self.assertEqual(out["222"], {"downloads": 12, "proceeds": {}})
        self.assertNotIn("999", out)

    def test_analytics_sums_rows_per_date(self):
        text = ("Date\tApp Name\tApp Version\tDevice\tCrashes\n"
                "2026-12-01\tX\t1.0\tiPhone\t2\n2026-12-01\tX\t1.1\tiPad\t1\n2026-12-02\tX\t1.1\tiPhone\t0\n")
        self.assertEqual(logic.parse_apple_analytics(text, {"Crashes": "crashes"}),
                         {"2026-12-01": {"crashes": 3}, "2026-12-02": {"crashes": 0}})

    def test_reviews(self):
        response = {"data": [{"attributes": {"rating": 4, "title": " Good ", "body": "Helpful.",
                                             "reviewerNickname": "x", "createdDate": "2026-11-30T10:00:00-08:00"}}]}
        self.assertEqual(logic.parse_apple_reviews(response),
                         [{"store": "ios", "rating": 4, "title": "Good", "text": "Helpful.", "date": "2026-11-30"}])

    def test_itunes_lookup(self):
        self.assertEqual(logic.parse_itunes_lookup({"results": [{"averageUserRating": 4.9, "userRatingCount": 31}]}),
                         {"average": 4.9, "count": 31})
        self.assertEqual(logic.parse_itunes_lookup({"results": []}), {})


class GA4Test(unittest.TestCase):
    def test_daily_and_total(self):
        daily = {"rows": [{"dimensionValues": [{"value": "20261201"}], "metricValues": [{"value": "153"}]}]}
        self.assertEqual(logic.parse_ga4_daily(daily), {"2026-12-01": {"activeUsers": 153}})
        self.assertEqual(logic.parse_ga4_total({"rows": [{"metricValues": [{"value": "2310"}]}]}), 2310)
        self.assertIsNone(logic.parse_ga4_total({}))


class ShapeTest(unittest.TestCase):
    def setUp(self):
        self.daily = {}
        today = date(2026, 12, 3)
        self.today = today
        for n, day in enumerate(logic.days_back(today, 10)):
            logic.merge_series(self.daily, "ib", "android", {day: {"installs": 2, "activeDevices": 800 + n}})
            logic.merge_series(self.daily, "ib", "android", {day: {"revenue": {"USD": 3.99}}})
            logic.merge_series(self.daily, "ib", "web", {day: {"activeUsers": 100 + n}})

    def test_days_back_excludes_today(self):
        self.assertEqual(logic.days_back(date(2026, 12, 3), 2), ["2026-12-01", "2026-12-02"])

    def test_summary_sums_counts_and_takes_latest_gauges(self):
        android = logic.summarize_platform(self.daily, "ib", "android", self.today)
        self.assertEqual(android["installs7"], 14)
        self.assertEqual(android["installs30"], 20)
        self.assertEqual(android["activeDevicesLatest"], {"date": "2026-12-02", "value": 809})
        self.assertEqual(android["revenue30"], {"USD": 39.9})

    def test_daily_active_users_are_never_summed(self):
        web = logic.summarize_platform(self.daily, "ib", "web", self.today)
        self.assertNotIn("activeUsers7", web)
        self.assertEqual(web["activeUsersLatest"]["value"], 109)

    def test_latest_document(self):
        apps = {"ib": {"name": "Idle Bible"}, "none": {"name": "Nothing yet"}}
        extras = {"ib": {"android": {"rating": {"average": 4.8}},
                         "reviews": [{"date": "2026-11-01", "text": "a"}, {"date": "2026-12-01", "text": "b"}]}}
        doc = logic.build_latest(self.daily, apps, extras, self.today, "2026-12-03T10:00:00+00:00", ["a note"])
        self.assertEqual(doc["apps"]["ib"]["android"]["rating"], {"average": 4.8})
        self.assertEqual([r["text"] for r in doc["apps"]["ib"]["reviews"]], ["b", "a"])
        self.assertEqual(doc["apps"]["none"], {"name": "Nothing yet"})
        self.assertEqual(doc["notes"], ["a note"])


class FirestoreEncodingTest(unittest.TestCase):
    def test_values(self):
        doc = logic.firestore_document({"n": 3, "x": 0.5, "s": "a", "b": True, "z": None,
                                        "l": [1], "m": {"USD": 3.99}})
        f = doc["fields"]
        self.assertEqual(f["n"], {"integerValue": "3"})
        self.assertEqual(f["x"], {"doubleValue": 0.5})
        self.assertEqual(f["b"], {"booleanValue": True})
        self.assertEqual(f["z"], {"nullValue": None})
        self.assertEqual(f["l"], {"arrayValue": {"values": [{"integerValue": "1"}]}})
        self.assertEqual(f["m"], {"mapValue": {"fields": {"USD": {"doubleValue": 3.99}}}})

    def test_unknown_types_are_refused(self):
        with self.assertRaises(TypeError):
            logic.to_firestore(object())


if __name__ == "__main__":
    unittest.main()
