import json
import os
import tempfile
import unittest
from unittest import mock
from datetime import datetime, timedelta

from collector.alerts import Alerts
from collector.status import Status
from collector.store import Store
from collector.timeutil import KST


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 10, 12, 0, tzinfo=KST)

    def __call__(self):
        return self.t

    def advance(self, minutes):
        self.t += timedelta(minutes=minutes)


class FakeTransport:
    def __init__(self, status=201):
        self.calls = []
        self.status = status

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, headers, body))
        return self.status, json.dumps({"number": 7}).encode()

    def creates(self):
        return [c for c in self.calls if c[0] == "POST" and c[1].endswith("/issues")]

    def closes(self):
        return [c for c in self.calls if c[0] == "PATCH"]


class StatusAlertsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(self.tmp.name)
        self.clock = Clock()
        self.status = Status(self.store, clock=self.clock)

    def test_blocked_site_cannot_request_for_60_min(self):
        self.status.blocked("melon", "403")
        self.assertFalse(self.status.can_request("melon"))
        self.assertTrue(self.status.can_request("bugs"))
        self.clock.advance(59)
        self.assertFalse(self.status.can_request("melon"))
        self.clock.advance(2)
        self.assertTrue(self.status.can_request("melon"))

    def test_report_statuses_are_saved_once_per_changed_minute(self):
        with mock.patch.object(self.store, "write_json", wraps=self.store.write_json) as write:
            self.status.ok_many("melon", "melon_reports")
            self.status.ok_many("melon", "melon_reports")
            self.assertEqual(write.call_count, 1)
            self.clock.advance(1)
            self.status.ok_many("melon", "melon_reports")
            self.assertEqual(write.call_count, 2)
            self.status.fail("melon_reports", "timeout")
            self.status.ok_many("melon", "melon_reports")
            self.assertEqual(write.call_count, 4)
        self.assertEqual(self.store.read_json("status.json", {})["melon_reports"]["consecutive_failures"], 0)

    def test_alert_opened_once_for_prolonged_failure(self):
        tr = FakeTransport()
        alerts = Alerts(self.store, "tok", "o/r", transport=tr)
        for _ in range(7):
            self.status.fail("melon", "timeout")
            self.clock.advance(5)
        self.status.fail("melon", "timeout")
        wanted = self.status.alerts_needed()
        self.assertTrue(wanted[0]["open"])
        alerts.sync(wanted)
        alerts.sync(self.status.alerts_needed())
        self.assertEqual(len(tr.creates()), 1)
        h = tr.creates()[0][2]
        self.assertEqual(h["Authorization"], "Bearer tok")
        self.assertEqual(h["Accept"], "application/vnd.github+json")

    def test_short_failure_does_not_open(self):
        self.status.fail("melon", "x")
        self.clock.advance(10)
        self.status.fail("melon", "x")
        self.assertFalse(self.status.alerts_needed()[0]["open"])

    def test_single_failure_of_hourly_source_does_not_open(self):
        # 애플처럼 한 시간에 한 번 확인하는 출처: :10에 한 번 실패 -> :40에는 알림 없음
        self.clock.t = datetime(2026, 12, 10, 12, 10, tzinfo=KST)
        self.status.fail("apple_kr", "FetchError 500")
        self.clock.advance(30)
        self.assertFalse(self.status.alerts_needed()[0]["open"])
        self.clock.advance(30)  # 다음 확인(13:10)도 실패 -> 연속 2회라 열림
        self.status.fail("apple_kr", "FetchError 500")
        self.assertTrue(self.status.alerts_needed()[0]["open"])

    def test_alert_closed_on_recovery(self):
        tr = FakeTransport()
        alerts = Alerts(self.store, "tok", "o/r", transport=tr)
        self.status.fail("melon", "x")
        self.status.fail("melon", "x")
        self.clock.advance(31)
        alerts.sync(self.status.alerts_needed())
        self.status.ok("melon")
        alerts.sync(self.status.alerts_needed())
        alerts.sync(self.status.alerts_needed())
        self.assertEqual(len(tr.closes()), 1)
        self.assertEqual(len(tr.creates()), 1)
        self.assertTrue(any(c[1].endswith("/issues/7/comments") for c in tr.calls))
        self.assertEqual(json.loads(tr.closes()[0][3])["state"], "closed")
        alerts.sync(self.status.alerts_needed())
        self.assertEqual(len(tr.closes()), 1)

    def test_no_token_writes_alerts_json(self):
        alerts = Alerts(self.store, None, None)
        self.status.blocked("melon", "403")
        alerts.sync(self.status.alerts_needed())
        alerts.sync(self.status.alerts_needed())
        log = self.store.read_json("alerts.json", [])
        self.assertEqual([e["action"] for e in log], ["open"])
        self.assertEqual(log[0]["key"], "source-melon")
        self.status.ok("melon")
        alerts.sync(self.status.alerts_needed())
        log = self.store.read_json("alerts.json", [])
        self.assertEqual([e["action"] for e in log], ["open", "close"])

    def test_unregistered_alert_once_per_song(self):
        tr = FakeTransport()
        alerts = Alerts(self.store, "tok", "o/r", transport=tr)
        alerts.unregistered("123", "Song")
        alerts.unregistered("123", "Song")
        alerts.unregistered("456", "Other")
        self.assertEqual(len(tr.creates()), 2)
        alerts.sync([])
        self.assertEqual(tr.closes(), [])

    def test_summary_daily_key_delayed_after_90_min(self):
        self.status.ok("vibe_today")
        self.status.ok("bugs")
        self.clock.advance(60)
        s = self.status.summary()
        self.assertEqual(s["vibe_today"]["status"], "ok")
        self.assertEqual(s["bugs"]["status"], "delayed")
        self.clock.advance(40)
        self.assertEqual(self.status.summary()["vibe_today"]["status"], "delayed")

    def test_summary_hourly_keys_use_80_minutes(self):
        self.status.ok("melon_realtime")
        self.status.ok("melon")
        self.clock.advance(21)
        s = self.status.summary()
        self.assertEqual(s["melon_realtime"]["status"], "ok")
        self.assertEqual(s["melon"]["status"], "delayed")
        self.clock.advance(14)
        self.assertEqual(self.status.summary()["melon_realtime"]["status"], "ok")
        self.clock.advance(46)
        self.assertEqual(self.status.summary()["melon_realtime"]["status"], "delayed")

    def test_summary_delayed_after_20_min(self):
        self.status.ok("melon")
        self.status.ok("bugs")
        self.assertEqual(self.status.summary()["melon"]["status"], "ok")
        self.clock.advance(21)
        self.status.ok("bugs")
        s = self.status.summary()
        self.assertEqual(s["melon"]["status"], "delayed")
        self.assertEqual(s["bugs"]["status"], "ok")
        self.assertIn("last_success", s["melon"])
        self.status.blocked("melon", "429")
        self.assertEqual(self.status.summary()["melon"]["status"], "blocked")

    def test_api_error_swallowed_and_retried(self):
        tr = FakeTransport(status=500)
        alerts = Alerts(self.store, "secret-tok", "o/r", transport=tr)
        alerts.unregistered("1", "t")
        st = self.store.read_json("alerts_state.json", {})
        self.assertIn("_last_error", st)
        self.assertNotIn("secret-tok", json.dumps(st))
        self.assertNotIn("unregistered-1", st)
        alerts.unregistered("1", "t")
        self.assertEqual(len(tr.creates()), 2)

    def test_network_error_swallowed(self):
        def boom(*a):
            raise OSError("down")
        alerts = Alerts(self.store, "tok", "o/r", transport=boom)
        alerts.unregistered("1", "t")
        self.assertIn("_last_error", self.store.read_json("alerts_state.json", {}))


if __name__ == "__main__":
    unittest.main()
