"""관리자 알림. 토큰·저장소가 있으면 깃허브 이슈, 없으면 alerts.json 기록.

열린 알림은 alerts_state.json에 key -> 이슈 번호로 기억해 같은 key를 두 번 열지 않는다.
"""
import json
import urllib.request

from .store import Store
from .timeutil import fmt, now_kst

API = "https://api.github.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"


def _default_transport(method, url, headers, body):
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class Alerts:
    def __init__(self, store: Store, token, repo, transport=None, clock=now_kst):
        self.store = store
        self.token = token or None
        self.repo = repo or None
        self.transport = transport or _default_transport
        self.clock = clock

    # ---- 상태 ----
    def _state(self) -> dict:
        s = self.store.read_json("alerts_state.json", {})
        return s if isinstance(s, dict) else {}

    def _save(self, s: dict) -> None:
        self.store.write_json("alerts_state.json", s)

    def _error(self, msg: str) -> None:
        if self.token:
            msg = msg.replace(self.token, "***")
        s = self._state()
        s["_last_error"] = msg
        self._save(s)

    def _local(self) -> bool:
        return not (self.token and self.repo)

    def _log(self, action, key, title) -> None:
        log = self.store.read_json("alerts.json", [])
        if not isinstance(log, list):
            log = []
        log.append({"time": fmt(self.clock()), "action": action, "key": key, "title": title})
        self.store.write_json("alerts.json", log)

    # ---- 깃허브 ----
    def _call(self, method, path, payload):
        headers = {"Authorization": f"Bearer {self.token}",
                   "Accept": "application/vnd.github+json",
                   "Content-Type": "application/json",
                   "User-Agent": UA}
        body = json.dumps(payload).encode("utf-8")
        try:
            status, data = self.transport(method, f"{API}/repos/{self.repo}{path}", headers, body)
        except Exception as e:  # 알림 실패가 수집을 멈추면 안 된다
            self._error(f"{method} {path}: {type(e).__name__}")
            return None
        if not (200 <= status < 300):
            self._error(f"{method} {path}: HTTP {status}")
            return None
        try:
            return json.loads(data) if data else {}
        except ValueError:
            return {}

    def _open(self, key, title, body, permanent=False) -> None:
        s = self._state()
        if key in s:
            return
        if self._local():
            self._log("open", key, title)
            num = 0
        else:
            res = self._call("POST", "/issues", {"title": title, "body": body})
            if res is None:
                return
            num = res.get("number")
            if not isinstance(num, int):
                self._error("POST /issues: 번호 없음")
                return
        s = self._state()
        s[key] = num
        s.pop("_last_error", None)
        self._save(s)

    def _close(self, key, title) -> None:
        s = self._state()
        if key not in s:
            return
        if self._local():
            self._log("close", key, title)
        else:
            num = s[key]
            if self._call("POST", f"/issues/{num}/comments",
                          {"body": f"회복되었습니다. ({fmt(self.clock())})"}) is None:
                return
            if self._call("PATCH", f"/issues/{num}", {"state": "closed"}) is None:
                return
        s = self._state()
        s.pop(key, None)
        s.pop("_last_error", None)
        self._save(s)

    def sync(self, wanted: list) -> None:
        for w in wanted:
            if w.get("open"):
                self._open(w["key"], w["title"], w.get("body", ""))
            else:
                self._close(w["key"], w["title"])

    def auth_problem(self, key: str, title: str, body: str) -> None:
        """로그인 문제 알림. key마다 한 번만 열고, 회복하면 auth_recovered가 닫는다."""
        self._open(key, title, body)

    def auth_recovered(self, key: str, title: str) -> None:
        self._close(key, title)

    def unregistered(self, song_id: str, title: str) -> None:
        """등록 안 된 곡 발견 알림. 곡마다 한 번만 열고 자동으로 닫지 않는다."""
        self._open(f"unregistered-{song_id}", f"[미등록 곡] {title} ({song_id})",
                   f"차트에서 등록되지 않은 곡을 발견했습니다: {title} (id {song_id})")
