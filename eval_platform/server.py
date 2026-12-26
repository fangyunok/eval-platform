"""Loopback-only HTTP API. No CORS, file paths or external resources."""
import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .core import Invalid, MAX_BYTES, compare, parse

STATIC = Path(__file__).parent / "static"
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/mark.svg": ("mark.svg", "image/svg+xml")}


class Handler(BaseHTTPRequestHandler):
    def _send(self, data, status=200, mime="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; "
                         "form-action 'none'; object-src 'none'")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(data)

    def _local(self):
        hosts = {f"{host}:{self.server.server_port}" for host in ("127.0.0.1", "localhost")}
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        return host in hosts and (origin is None or origin == "http://" + host)

    def _serve(self):
        if not self._local():
            return self._send({"error": "仅接受本机同源请求"}, 403)
        url = urlsplit(self.path)
        store = self.server.store
        if self.command == "POST":
            if url.path != "/api/import":
                return self._send({"error": "未知地址"}, 404)
            content_type = self.headers.get_content_type()
            if content_type != "application/json" or "Transfer-Encoding" in self.headers:
                return self._send({"error": "只接受 application/json"}, 415)
            size = int(self.headers.get("Content-Length", "0"))
            if size <= 0 or size > MAX_BYTES:
                return self._send({"error": "每批需要不超过 8 MiB 的非空 JSON 数据"}, 413)
            return self._send({"imported": store.add(parse(self.rfile.read(size)))})
        if url.path in ASSETS:
            name, mime = ASSETS[url.path]
            return self._send((STATIC / name).read_bytes(), mime=mime)
        if url.path == "/api/runs":
            return self._send({"runs": store.runs()})
        if url.path not in ("/api/compare", "/api/run"):
            return self._send({"error": "未知地址"}, 404)
        query = parse_qs(url.query, max_num_fields=4)
        if any(len(values) != 1 for values in query.values()):
            raise Invalid("不能重复传递查询参数")
        args = {key: values[0] for key, values in query.items()}
        suite = args["suite"]
        if url.path == "/api/run":
            return self._send(store.source(suite, args["version"]))
        result = compare(store.get(suite, args["baseline"]),
                         store.get(suite, args["candidate"]), int(args.get("budget", "0")))
        self._send(result)

    def do_GET(self):
        self.connection.settimeout(20)
        try:
            self._serve()
        except Invalid as exc:
            self._send({"error": str(exc)}, 400)
        except (KeyError, ValueError):
            self._send({"error": "参数无效或不完整"}, 400)
        except sqlite3.Error:
            self._send({"error": "本地数据库暂时不可用"}, 503)
        except (ConnectionError, TimeoutError):
            self.close_connection = True

    do_POST = do_GET

    def log_message(self, *args):
        # Do not write dataset names to the access log.
        pass


def create_server(store, port):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.store = store
    return server
