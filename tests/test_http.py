import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
import socket
import urllib.error
from unittest import mock

from collector.timeutil import KST
from collector.http import (BlockedError, CapReached, Client, FetchError,
                            SITE_OF, fail_kind)

MELON = "https://m.app.melon.com/chart/x"


class Fake:
    def __init__(self, responses=None):
        self.responses = list(responses or [])
        self.calls = []

    def __call__(self, url, headers, timeout, data=None):
        self.calls.append((url, dict(headers), timeout, data))
        r = self.responses.pop(0) if self.responses else (200, b"{}")
        if isinstance(r, Exception):
            raise r
        return r


class Env:
    def __init__(self):
        self.now = datetime(2026, 12, 10, 22, 0, 0, tzinfo=KST)
        self.sleeps = []

    def clock(self):
        return self.now

    def sleep(self, s):
        self.sleeps.append(s)
        self.now += timedelta(seconds=s)


class HttpTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "state.json")
        self.env = Env()

    def client(self, transport, dev=False):
        return Client(self.path, transport=transport, sleep=self.env.sleep,
                      clock=self.env.clock, dev=dev)

    def test_fail_kind(self):
        self.assertEqual(fail_kind(socket.timeout("timed out")), "timeout")
        self.assertEqual(fail_kind(urllib.error.URLError(socket.timeout("timed out"))), "timeout")
        self.assertEqual(fail_kind(urllib.error.URLError(ConnectionRefusedError())), "refused")
        self.assertEqual(fail_kind(ConnectionResetError()), "reset")
        self.assertEqual(fail_kind(urllib.error.URLError(socket.gaierror(-2, "Name or service not known"))), "dns")
        self.assertEqual(fail_kind(urllib.error.URLError("<urlopen error timed out>")), "timeout")
        self.assertEqual(fail_kind(OSError("x")), "OSError")

    def test_connection_failure_kind_kept(self):
        t = Fake([socket.timeout("t"), socket.timeout("t"), socket.timeout("t")])
        with self.assertRaises(FetchError) as cm:
            self.client(t).get(MELON)
        self.assertEqual(cm.exception.kind, "timeout")
        self.assertIsNone(cm.exception.status)

    def test_403_raises_blocked_without_retry(self):
        t = Fake([(403, b"")])
        with self.assertRaises(BlockedError) as cm:
            self.client(t).get(MELON)
        self.assertEqual(cm.exception.status, 403)
        self.assertEqual(len(t.calls), 1)

    def test_429_blocked(self):
        t = Fake([(429, b"")])
        with self.assertRaises(BlockedError):
            self.client(t).get(MELON)
        self.assertEqual(len(t.calls), 1)

    def test_timeout_retried_twice_then_fetch_error(self):
        t = Fake([socket.timeout(), socket.timeout(), socket.timeout()])
        with self.assertRaises(FetchError) as cm:
            self.client(t).get(MELON)
        self.assertIsNone(cm.exception.status)
        self.assertEqual(len(t.calls), 3)
        self.assertIn(5, self.env.sleeps)
        self.assertIn(15, self.env.sleeps)

    def test_5xx_retry_then_success(self):
        t = Fake([(503, b""), (200, b"ok")])
        self.assertEqual(self.client(t).get(MELON), b"ok")
        self.assertEqual(len(t.calls), 2)

    def test_urlerror_retried(self):
        t = Fake([urllib.error.URLError("x"), (200, b"ok")])
        self.assertEqual(self.client(t).get(MELON), b"ok")

    def test_404_fetch_error_no_retry(self):
        t = Fake([(404, b"")])
        with self.assertRaises(FetchError) as cm:
            self.client(t).get(MELON)
        self.assertEqual(cm.exception.status, 404)
        self.assertEqual(len(t.calls), 1)

    def test_dev_cap_20_per_hour(self):
        t = Fake()
        c = self.client(t, dev=True)
        for _ in range(20):
            c.get(MELON)
        with self.assertRaises(CapReached):
            c.get(MELON)
        self.assertEqual(len(t.calls), 20)

    def test_remaining_counts_down_and_stops_at_zero(self):
        t = Fake()
        c = self.client(t, dev=True)
        self.assertEqual(c.remaining("melon"), 20)
        c.get(MELON)
        c.get(MELON)
        self.assertEqual(c.remaining("melon"), 18)
        self.assertEqual(c.remaining("bugs"), 20)
        for _ in range(18):
            c.get(MELON)
        self.assertEqual(c.remaining("melon"), 0)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"melon": {"hour": c._hour_key(), "count": 99}}, f)
        self.assertEqual(c.remaining("melon"), 0)  # 0 미만으로 내려가지 않는다

    def test_retries_count_toward_cap(self):
        t = Fake([(500, b""), (200, b"ok")])
        c = self.client(t)
        c.get("https://apis.naver.com/x")
        self.assertEqual(c.requests_this_hour("vibe"), 2)

    def test_cap_counter_persists_across_clients(self):
        t = Fake()
        self.client(t).get(MELON)
        c2 = self.client(t)
        self.assertEqual(c2.requests_this_hour("melon"), 1)
        c2.get(MELON)
        self.assertEqual(self.client(t).requests_this_hour("melon"), 2)

    def test_cap_resets_next_hour(self):
        t = Fake()
        c = self.client(t, dev=True)
        for _ in range(20):
            c.get(MELON)
        self.env.now = datetime(2026, 12, 10, 23, 0, 1, tzinfo=KST)
        c.get(MELON)
        self.assertEqual(c.requests_this_hour("melon"), 1)

    def test_corrupt_state_treated_as_empty(self):
        with open(self.path, "w") as f:
            f.write("{not json")
        c = self.client(Fake())
        self.assertEqual(c.requests_this_hour("melon"), 0)
        c.get(MELON)
        with open(self.path) as f:
            self.assertEqual(json.load(f)["melon"]["hour"], "2026-12-10T22")

    def test_min_spacing_same_site(self):
        c = self.client(Fake())
        c.get(MELON)
        self.assertEqual(self.env.sleeps, [])
        c.get(MELON)
        self.assertEqual(len(self.env.sleeps), 1)
        self.assertAlmostEqual(self.env.sleeps[0], 0.5)  # 멜론은 0.5초
        c.get("https://music.bugs.co.kr/chart")
        c.get("https://music.bugs.co.kr/chart")
        self.assertAlmostEqual(self.env.sleeps[-1], 1.0)  # 다른 사이트는 1초

    def test_no_spacing_for_other_site(self):
        c = self.client(Fake())
        c.get(MELON)
        c.get("https://music.bugs.co.kr/chart")
        self.assertEqual(self.env.sleeps, [])

    def test_post_form_and_headers(self):
        t = Fake([(200, b"tok")])
        out = self.client(t).post_form("https://accounts.spotify.com/api/token",
                                       {"a": "b c"}, {"X-A": "1"})
        self.assertEqual(out, b"tok")
        url, headers, timeout, data = t.calls[0]
        self.assertEqual(data, b"a=b+c")
        self.assertEqual(headers["Content-Type"],
                         "application/x-www-form-urlencoded")
        self.assertEqual(headers["X-A"], "1")
        self.assertIn("User-Agent", headers)
        self.assertEqual(timeout, 12)

    def test_get_json_with_headers(self):
        t = Fake([(200, '{"a": "한"}'.encode("utf-8"))])
        r = self.client(t).get_json("https://apis.naver.com/x",
                                    {"Accept": "application/json"})
        self.assertEqual(r, {"a": "한"})
        self.assertEqual(t.calls[0][1]["Accept"], "application/json")

    def test_error_message_has_no_headers_or_form_data(self):
        t = Fake([(401, b"")])
        with self.assertRaises(FetchError) as cm:
            self.client(t).post_form("https://accounts.spotify.com/api/token",
                                     {"secret": "S3CRET"},
                                     {"Authorization": "Bearer TOK"})
        self.assertNotIn("S3CRET", str(cm.exception))
        self.assertNotIn("TOK", str(cm.exception))

    def test_unknown_host_fails_before_network(self):
        t = Fake()
        with self.assertRaises(ValueError):
            self.client(t).get("https://evil.example.com/")
        self.assertEqual(t.calls, [])

    def test_site_of_hosts(self):
        self.assertEqual(SITE_OF("https://m.app.melon.com/chart/x"), "melon")
        self.assertEqual(SITE_OF("https://www.melon.com/x"), "melon")
        self.assertEqual(SITE_OF("https://m2.melon.com/x"), "melon")
        self.assertEqual(SITE_OF("https://music.bugs.co.kr/chart"), "bugs")
        self.assertEqual(SITE_OF("https://m.bugs.co.kr/x"), "bugs")
        self.assertEqual(SITE_OF("https://apis.naver.com/x"), "vibe")
        self.assertEqual(SITE_OF("https://app.genie.co.kr/x"), "genie")
        self.assertEqual(SITE_OF("https://www.music-flo.com/x"), "flo")
        self.assertEqual(SITE_OF("https://rss.marketingtools.apple.com/x"), "apple")
        self.assertEqual(SITE_OF("https://accounts.spotify.com/x"), "spotify")
        self.assertEqual(SITE_OF("https://charts-spotify-com-service.spotify.com/x"), "spotify")


class DefaultTransportTest(unittest.TestCase):
    """실측(2026-12-11 깃허브): 구간 하나가 끝나지 않고 멈춤 → 응답 전체 받기에 시간 상한."""

    def _run(self, chunks, clock_steps):
        from unittest import mock
        from collector import http

        class Resp:
            status = 200
            def __init__(self):
                self.left = list(chunks)
            def read(self, n=-1):
                return self.left.pop(0) if self.left else b""
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        ticks = iter(clock_steps)
        with mock.patch.object(http.urllib.request, "urlopen", return_value=Resp()), \
                mock.patch.object(http.time, "monotonic", side_effect=lambda: next(ticks)):
            return http._default_transport("https://x.melon.com/a", {}, 12)

    def test_reads_all_chunks(self):
        self.assertEqual(self._run([b"ab", b"cd"], [0, 1, 2, 3]), (200, b"abcd"))

    def test_total_deadline_raises_timeout(self):
        from collector.http import TOTAL_TIMEOUT
        with self.assertRaises(socket.timeout):
            self._run([b"a"] * 100, [0] + [TOTAL_TIMEOUT + 1] * 100)

    def test_report_connection_reuse_preserves_gap_and_counts(self):
        from collector import http
        env = Env()
        connection = mock.MagicMock()
        responses = []
        for _ in range(2):
            response = mock.MagicMock(status=200)
            response.__enter__.return_value = response
            response.read.side_effect = [b"{}", b""]
            responses.append(response)
        connection.getresponse.side_effect = responses
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(http.urllib.request, "getproxies", return_value={}), \
                mock.patch.object(http.http.client, "HTTPSConnection", return_value=connection) as connect:
            c = Client(os.path.join(tmp, "state.json"), sleep=env.sleep, clock=env.clock)
            for sid in ("1", "2"):
                self.assertEqual(c.get_json("https://m2.melon.com/m6/chart/song/chartReport.json?songId=" + sid), {})
            self.assertEqual(connect.call_count, 1)
            self.assertEqual(connection.request.call_count, 2)
            self.assertEqual(c.requests_this_hour("melon"), 2)
            self.assertEqual(env.sleeps, [0.5])
            c.close()
            connection.close.assert_called_once()

    def test_report_connection_closes_on_block(self):
        from collector import http
        env = Env()
        connection = mock.MagicMock()
        response = mock.MagicMock(status=429)
        response.__enter__.return_value = response
        connection.getresponse.return_value = response
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(http.urllib.request, "getproxies", return_value={}), \
                mock.patch.object(http.http.client, "HTTPSConnection", return_value=connection):
            c = Client(os.path.join(tmp, "state.json"), sleep=env.sleep, clock=env.clock)
            with self.assertRaises(BlockedError):
                c.get("https://m2.melon.com/m6/chart/song/chartReport.json?songId=1")
            self.assertEqual(c.requests_this_hour("melon"), 1)
            connection.request.assert_called_once()
            connection.close.assert_called_once()

    def test_report_connection_reopens_after_disconnect(self):
        from collector import http
        env = Env()
        first, second = mock.MagicMock(), mock.MagicMock()
        first.getresponse.side_effect = http.http.client.RemoteDisconnected()
        response = mock.MagicMock(status=200)
        response.__enter__.return_value = response
        response.read.side_effect = [b"{}", b""]
        second.getresponse.return_value = response
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(http.urllib.request, "getproxies", return_value={}), \
                mock.patch.object(http.http.client, "HTTPSConnection", side_effect=[first, second]) as connect:
            c = Client(os.path.join(tmp, "state.json"), sleep=env.sleep, clock=env.clock)
            self.assertEqual(c.get_json("https://m2.melon.com/m6/chart/song/chartReport.json?songId=1"), {})
            self.assertEqual(c.requests_this_hour("melon"), 2)
            self.assertEqual(connect.call_count, 2)
            self.assertIn(5, env.sleeps)
            first.close.assert_called_once()
            c.close()


if __name__ == "__main__":
    unittest.main()
