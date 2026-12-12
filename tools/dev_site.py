"""개발용 사이트 서버: `/`는 site/, `/data/…`는 --data 폴더를 보낸다."""
import argparse
import functools
import http.server
import pathlib
import urllib.parse

SITE_DIR = pathlib.Path(__file__).resolve().parent.parent / "site"


class Handler(http.server.SimpleHTTPRequestHandler):
    data_dir = None

    def translate_path(self, path):
        clean = urllib.parse.unquote(path.split("?", 1)[0].split("#", 1)[0])
        if clean.startswith("/data/"):
            base = self.data_dir
            rest = clean[len("/data/"):]
        else:
            base = SITE_DIR
            rest = clean.lstrip("/")
        target = (base / rest).resolve()
        if base.resolve() not in (target, *target.parents):
            return str(base / "__forbidden__")
        return str(target)

    def end_headers(self):
        # 로컬 확인용이라 화면 코드도 데이터도 브라우저가 옛 사본을 쓰지 않게 한다
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True, help="data 브랜치 작업 폴더")
    p.add_argument("--port", type=int, default=8080)
    a = p.parse_args()
    Handler.data_dir = pathlib.Path(a.data).resolve()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"http://localhost:{a.port}/  (data: {Handler.data_dir})")
    srv.serve_forever()


if __name__ == "__main__":
    main()
