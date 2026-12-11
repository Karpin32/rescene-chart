import base64
import contextlib
import io
import json
import os
import tempfile
import unittest
from urllib.parse import parse_qs, urlparse

from collector import spotify_auth
from collector.http import Client
from collector.sources import ParseError
from collector.sources import spotify

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "spotify_kr_daily.json")
SECRETS = ("REFRESH-XYZ-123", "SECRET-ABC-456", "ID-QRS-789")


def make_client(status=200, body=b'{"access_token": "TOK"}', calls=None):
    def transport(url, headers, timeout, data=None):
        if calls is not None:
            calls.append((url, headers, data))
        return status, body
    d = tempfile.mkdtemp()
    return Client(os.path.join(d, "state.json"), transport=transport,
                  sleep=lambda s: None, dev=False)


class SpotifyTest(unittest.TestCase):
    def test_access_token_uses_refresh_grant(self):
        calls = []
        c = make_client(calls=calls)
        tok = spotify.access_token(c, "ID-QRS-789", "SECRET-ABC-456", "REFRESH-XYZ-123")
        self.assertEqual(tok, "TOK")
        url, headers, data = calls[0]
        self.assertEqual(url, spotify.TOKEN_URL)
        form = parse_qs(data.decode())
        self.assertEqual(form["grant_type"], ["refresh_token"])
        self.assertEqual(form["refresh_token"], ["REFRESH-XYZ-123"])
        expect = "Basic " + base64.b64encode(b"ID-QRS-789:SECRET-ABC-456").decode()
        self.assertEqual(headers["Authorization"], expect)

    def test_access_token_401_raises_auth_error(self):
        for status in (400, 401):
            c = make_client(status=status, body=b"")
            with self.assertRaises(spotify.AuthError):
                spotify.access_token(c, "i", "s", "r")

    def test_chart_401_raises_auth_error(self):
        c = make_client(status=401, body=b"")
        with self.assertRaises(spotify.AuthError):
            spotify.fetch_chart(c, "TOK")

    def test_parse_real_chart(self):
        with open(FIX, encoding="utf-8") as f:
            snap = spotify.parse_chart(json.load(f))
        self.assertEqual(snap["chart"], "spotify_kr_daily")
        self.assertEqual(snap["rank_time"], "2026-12-09T00:00+09:00")
        es = snap["entries"]
        self.assertEqual(len(es), 200)
        self.assertEqual(es[0]["rank"], 1)
        self.assertEqual(es[0]["title"], "체포하겠어")
        self.assertTrue(es[0]["artist_ids"])
        self.assertTrue(all(e["artist_ids"] for e in es))
        with_ = es[5]
        self.assertEqual(with_["rank"], 6)
        self.assertEqual(with_["title"], "With")
        self.assertEqual(with_["song_id"], "6GNvsmhrkdPp5skYLq42nY")
        self.assertIn("5deOsjuFTKrNMJW3rKuL8S", with_["artist_ids"])

    def test_new_entry_and_change_rules(self):
        with open(FIX, encoding="utf-8") as f:
            data = json.load(f)
        for st, prev, change, new in (
                ("MOVED_UP", 10, 9, False), ("MOVED_DOWN", 1, 0, False),
                ("NO_CHANGE", 1, 0, False), ("RE_ENTRY", -1, None, False),
                ("NEW_ENTRY", -1, None, True)):
            d = {"displayChart": data["displayChart"], "entries": [{
                "chartEntryData": {"currentRank": 1, "previousRank": prev, "entryStatus": st},
                "trackMetadata": {"trackName": "t", "trackUri": "spotify:track:X1",
                                  "artists": [{"name": "a", "spotifyUri": "spotify:artist:A1"}]}}]}
            e = spotify.parse_chart(d)["entries"][0]
            self.assertEqual(e["rank_change"], change, st)
            self.assertEqual(e["is_new"], new, st)
            self.assertEqual(e["artist_ids"], ["A1"])

    def test_rank_must_start_at_one(self):
        with open(FIX, encoding="utf-8") as f:
            data = json.load(f)
        data["entries"] = data["entries"][1:3]
        with self.assertRaises(ParseError):
            spotify.parse_chart(data)

    def test_parse_errors(self):
        with open(FIX, encoding="utf-8") as f:
            good = json.load(f)
        bad = json.loads(json.dumps(good))
        bad["entries"] = []
        with self.assertRaises(ParseError):
            spotify.parse_chart(bad)
        bad = json.loads(json.dumps(good))
        bad["entries"][1]["chartEntryData"]["currentRank"] = 1
        with self.assertRaises(ParseError):
            spotify.parse_chart(bad)
        with self.assertRaises(ParseError):
            spotify.parse_chart({})

    def test_secrets_never_logged(self):
        for status in (400, 401, 500, 404):
            c = make_client(status=status, body=b"")
            try:
                spotify.access_token(c, "ID-QRS-789", "SECRET-ABC-456", "REFRESH-XYZ-123")
            except Exception as e:
                text = str(e) + repr(e)
                for s in SECRETS:
                    self.assertNotIn(s, text)
                if status in (400, 401):
                    self.assertIsInstance(e, spotify.AuthError)
                    self.assertIn(str(status), str(e))
            else:
                self.fail("예외가 나야 함")


class AuthToolTest(unittest.TestCase):
    def test_authorize_url(self):
        u = spotify_auth.authorize_url("CID")
        self.assertTrue(u.startswith("https://accounts.spotify.com/authorize?"))
        q = parse_qs(urlparse(u).query, keep_blank_values=True)
        self.assertEqual(q["response_type"], ["code"])
        self.assertEqual(q["client_id"], ["CID"])
        self.assertEqual(q["redirect_uri"], ["http://127.0.0.1:5001/callback"])
        self.assertEqual(q["scope"], [""])

    def test_exchange_code(self):
        calls = []

        def opener(req, timeout=12):
            calls.append(req)

            class R:
                def __enter__(s): return s
                def __exit__(s, *a): return False
                def read(s): return b'{"refresh_token": "RT1", "access_token": "A"}'
            return R()
        rt = spotify_auth.exchange_code("CID", "CSEC", "CODE1", opener=opener)
        self.assertEqual(rt, "RT1")
        form = parse_qs(calls[0].data.decode())
        self.assertEqual(form["grant_type"], ["authorization_code"])
        self.assertEqual(form["code"], ["CODE1"])
        self.assertEqual(form["redirect_uri"], ["http://127.0.0.1:5001/callback"])

    def test_main_without_env_exits_1(self):
        old = {k: os.environ.pop(k, None) for k in ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET")}
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):  # 안내 문구가 테스트 출력에 섞이지 않게
                self.assertEqual(spotify_auth.main(), 1)
            self.assertIn("SPOTIFY_CLIENT_ID", out.getvalue())
        finally:
            for k, v in old.items():
                if v is not None:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
