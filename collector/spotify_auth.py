"""스포티파이 로그인 도구 (한 번만 실행): python -m collector.spotify_auth

refresh token은 화면에만 출력하며 파일에 저장하지 않는다.
"""
import base64
import json
import os
import sys
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

HOST, PORT = "127.0.0.1", 5001
REDIRECT_URI = f"http://{HOST}:{PORT}/callback"
AUTH_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"


def authorize_url(client_id: str) -> str:
    q = urllib.parse.urlencode({"response_type": "code", "client_id": client_id,
                                "redirect_uri": REDIRECT_URI, "scope": ""})
    return f"{AUTH_URL}?{q}"


def exchange_code(client_id, client_secret, code, opener=urllib.request.urlopen) -> str:
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
    body = urllib.parse.urlencode({"grant_type": "authorization_code", "code": code,
                                   "redirect_uri": REDIRECT_URI}).encode("utf-8")
    req = urllib.request.Request(TOKEN_URL, data=body, headers={
        "Authorization": "Basic " + basic,
        "Content-Type": "application/x-www-form-urlencoded"})
    with opener(req, timeout=12) as resp:
        return json.loads(resp.read().decode("utf-8"))["refresh_token"]


def wait_for_code() -> str | None:
    """콜백을 한 번만 받아 code를 돌려준다."""
    result = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result["code"] = (q.get("code") or [None])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("로그인 완료. 이 창을 닫고 터미널을 확인하세요.".encode("utf-8"))

        def log_message(self, *a):
            pass

    with HTTPServer((HOST, PORT), Handler) as srv:
        srv.handle_request()
    return result.get("code")


def main() -> int:
    cid = os.environ.get("SPOTIFY_CLIENT_ID")
    sec = os.environ.get("SPOTIFY_CLIENT_SECRET")
    if not cid or not sec:
        print("환경변수 SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET을 먼저 설정하세요.")
        return 1
    print("아래 주소를 브라우저에서 열어 로그인하세요.")
    print(authorize_url(cid))
    code = wait_for_code()
    if not code:
        print("로그인 코드를 받지 못했습니다.")
        return 1
    try:
        token = exchange_code(cid, sec, code)
    except Exception as e:
        print(f"토큰 교환 실패: {type(e).__name__}")
        return 1
    print("\n로그인 성공. 아래 값을 복사해 두세요(파일에는 저장하지 않았습니다).")
    print(token)
    print("\n이 값을 깃허브 비밀 설정 SPOTIFY_REFRESH_TOKEN에 넣으세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
