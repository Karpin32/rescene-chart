"""요청 간격·재시도·차단 감지·시간당 상한이 있는 HTTP 클라이언트."""
import json
import http.client
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from urllib.parse import urlparse

from .timeutil import now_kst

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
TIMEOUT = 12
TOTAL_TIMEOUT = 30  # 응답 하나를 다 받는 데 쓰는 최대 시간(초). 조금씩 계속 오는 응답에 멈추지 않게.
MIN_GAP = 1.0
# 사이트별 요청 간격(초). 멜론은 30·40·50분 100곡 예측을 빨리 올리려고 0.5초 (2026-12-12 결정)
GAPS = {"melon": 0.5}
RETRY_DELAYS = (5, 15)
# 멜론 시간당 상한 450 계산 메모 (2026-12-11 결정, 30·40·50분 TOP100 100곡 조회 추가):
#   기존 최대          약 94 + 재확인 35
#   100곡 배치         3회(:30·:40·:50) x 약 95
#   이용자수 그래프    최대 약 9 (:05·:10 각 1+재확인, :15 1회, 시간당 재확인 상한 6)
#   TOP100 5분 그래프  12
#   예측 빈 곡 다시 받기 3회 x 최대 10
#   정각 구간 이용자수 미리 확인 최대 4, TOP100 다시 확인 최대 5
#   합계 약 490
CAPS = {"melon": 500, "bugs": 10, "flo": 6, "genie": 12, "vibe": 4,
        "apple": 40, "spotify": 6, "itunes": 40}
DEV_CAP = 20
POLLS_KEY = "_polls"  # http_state.json 안 이번 시간 재확인 횟수
GRAPH_POLLS_KEY = "_graph_polls"  # 같은 파일의 이용자수 그래프 재확인 횟수(별도 상한)

_HOSTS = {
    "melon.com": "melon", "www.melon.com": "melon", "m2.melon.com": "melon",
    "m.app.melon.com": "melon",
    "music.bugs.co.kr": "bugs", "m.bugs.co.kr": "bugs",
    "www.music-flo.com": "flo",
    "app.genie.co.kr": "genie",
    "apis.naver.com": "vibe",
    "rss.marketingtools.apple.com": "apple",
    "itunes.apple.com": "itunes",
    "accounts.spotify.com": "spotify",
    "charts-spotify-com-service.spotify.com": "spotify",
}


class BlockedError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class FetchError(Exception):
    def __init__(self, message, status=None, kind=None):
        super().__init__(message)
        self.status = status
        self.kind = kind  # 연결 실패 종류: timeout·refused·reset·dns·ssl 또는 예외 이름 (HTTP 오류면 None)


def fail_kind(e: BaseException) -> str:
    """연결 실패 예외를 짧은 종류 이름으로. 막힘(응답 없음)과 거부·끊김·이름 풀이 실패를 구분하려는 것."""
    import ssl
    inner = e.reason if isinstance(e, urllib.error.URLError) and isinstance(e.reason, BaseException) else e
    if isinstance(inner, (socket.timeout, TimeoutError)):
        return "timeout"
    if isinstance(inner, ConnectionRefusedError):
        return "refused"
    if isinstance(inner, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
        return "reset"
    if isinstance(inner, socket.gaierror):
        return "dns"
    if isinstance(inner, ssl.SSLError):
        return "ssl"
    if isinstance(e, urllib.error.URLError) and "timed out" in str(e.reason):
        return "timeout"
    return type(inner).__name__


class CapReached(Exception):
    pass


def SITE_OF(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if host in _HOSTS:
        return _HOSTS[host]
    if host.endswith(".melon.com"):
        return "melon"
    if host.endswith(".spotify.com"):
        return "spotify"
    raise ValueError(f"알 수 없는 호스트: {host!r}")


def _read_response(resp):
    deadline = time.monotonic() + TOTAL_TIMEOUT
    chunks = []
    while True:
        if time.monotonic() > deadline:
            raise socket.timeout(f"응답 전체 받기 {TOTAL_TIMEOUT}초 초과")
        b = resp.read(65536)
        if not b:
            return b"".join(chunks)
        chunks.append(b)


def _default_transport(url, headers, timeout, data=None):
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, _read_response(resp)
    except urllib.error.HTTPError as e:
        return e.code, b""


class _ReportTransport:
    """한 구간의 멜론 곡별 리포트 요청에서 HTTPS 연결을 재사용한다."""

    def __init__(self):
        self.connection = None

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def __call__(self, url, headers, timeout, data=None):
        parts = urlparse(url)
        if (data is not None or parts.scheme != "https" or parts.netloc != "m2.melon.com"
                or parts.path != "/m6/chart/song/chartReport.json"
                or (urllib.request.getproxies().get("https") and not urllib.request.proxy_bypass(parts.hostname))):
            return _default_transport(url, headers, timeout, data)

        if self.connection is None:
            self.connection = http.client.HTTPSConnection(parts.hostname, timeout=timeout)
        path = parts.path + ("?" + parts.query if parts.query else "")
        try:
            self.connection.request("GET", path, headers=headers)
            with self.connection.getresponse() as resp:
                status = resp.status
                if 200 <= status < 300:
                    return status, _read_response(resp)
                location = resp.getheader("Location")
            self.close()
            if status in (301, 302, 303, 307, 308) and location:
                return _default_transport(urllib.parse.urljoin(url, location), headers, timeout)
            return status, b""
        except (OSError, http.client.HTTPException) as exc:
            self.close()
            if isinstance(exc, OSError):
                raise
            raise ConnectionError(str(exc)) from exc


class Client:
    def __init__(self, state_path, transport=None, sleep=time.sleep,
                 clock=now_kst, dev=None):
        self.state_path = state_path
        self._report_transport = _ReportTransport() if transport is None else None
        self.transport = transport if transport is not None else self._report_transport
        self.sleep = sleep
        self.clock = clock
        self.dev = (os.environ.get("COLLECTOR_DEV") == "1") if dev is None else dev
        self._last = {}

    def close(self):
        if self._report_transport is not None:
            self._report_transport.close()

    # --- 상한 상태 ---
    def _hour_key(self):
        return self.clock().strftime("%Y-%m-%dT%H")

    def _load(self):
        try:
            with open(self.state_path, encoding="utf-8") as f:
                state = json.load(f)
            return state if isinstance(state, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self, state):
        d = os.path.dirname(self.state_path)
        if d:
            os.makedirs(d, exist_ok=True)
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f)
        os.replace(tmp, self.state_path)

    def requests_this_hour(self, site):
        rec = self._load().get(site)
        if not isinstance(rec, dict) or rec.get("hour") != self._hour_key():
            return 0
        count = rec.get("count")
        return count if isinstance(count, int) else 0

    def _cap(self, site):
        return DEV_CAP if self.dev else CAPS[site]

    def remaining(self, site: str) -> int:
        """이번 시간에 더 보낼 수 있는 요청 수 (0 미만이면 0)."""
        return max(0, self._cap(site) - self.requests_this_hour(site))

    # --- 재확인(같은 구간 안 다시 받기) 횟수: 사이트 이름과 겹치지 않는 키로 같은 파일에 둔다 ---
    def _polls_in(self, key: str) -> int:
        rec = self._load().get(key)
        if not isinstance(rec, dict) or rec.get("hour") != self._hour_key():
            return 0
        count = rec.get("count")
        return count if isinstance(count, int) else 0

    def _count_in(self, key: str, cap=None) -> None:
        state = self._load()
        hour = self._hour_key()
        rec = state.get(key)
        count = rec.get("count") if isinstance(rec, dict) and rec.get("hour") == hour else 0
        count = count if isinstance(count, int) else 0
        if cap is not None and count >= cap:
            raise CapReached(f"{key} 시간당 상한 도달")
        state[key] = {"hour": hour, "count": count + 1}
        self._save(state)

    def polls_this_hour(self) -> int:
        return self._polls_in(POLLS_KEY)

    def count_poll(self) -> None:
        self._count_in(POLLS_KEY)

    def graph_polls_this_hour(self) -> int:
        return self._polls_in(GRAPH_POLLS_KEY)

    def count_graph_poll(self) -> None:
        self._count_in(GRAPH_POLLS_KEY)

    def _count(self, site):
        self._count_in(site, self._cap(site))

    # --- 요청 ---
    def _request(self, url, headers, data):
        site = SITE_OF(url)
        hdrs = {"User-Agent": UA}
        if headers:
            hdrs.update(headers)
        body = None
        if data is not None:
            body = urllib.parse.urlencode(data).encode("utf-8")
            hdrs["Content-Type"] = "application/x-www-form-urlencoded"

        last_err = None
        for attempt in range(len(RETRY_DELAYS) + 1):
            if attempt:
                self.sleep(RETRY_DELAYS[attempt - 1])
            last = self._last.get(site)
            if last is not None:
                remaining = GAPS.get(site, MIN_GAP) - (self.clock().timestamp() - last)
                if remaining > 0:
                    self.sleep(remaining)
            self._count(site)
            self._last[site] = self.clock().timestamp()
            try:
                status, content = self.transport(url, hdrs, TIMEOUT, data=body)
            except (socket.timeout, TimeoutError, urllib.error.URLError,
                    ConnectionError, OSError) as e:
                kind = fail_kind(e)
                last_err = FetchError(f"{url} 요청 실패: {kind}", kind=kind)
                continue
            if status in (403, 429):
                raise BlockedError(f"{url} 차단됨 (HTTP {status})", status)
            if 200 <= status < 300:
                return content
            if status >= 500:
                last_err = FetchError(f"{url} 서버 오류 HTTP {status}", status)
                continue
            raise FetchError(f"{url} HTTP {status}", status)
        raise last_err

    def get(self, url, headers=None):
        return self._request(url, headers, None)

    def get_json(self, url, headers=None):
        return json.loads(self.get(url, headers).decode("utf-8"))

    def post_form(self, url, data, headers=None):
        return self._request(url, headers, data)
