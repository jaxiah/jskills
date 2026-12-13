"""Loopback-only, one batch per server. No file, generation or publishing API."""

from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import sqlite3
from urllib.parse import unquote

from cards import check, parse
import review

WEB = Path(__file__).resolve().parents[1] / "web"
MEDIA = {
    ".png": "image/png",
    ".gif": "image/gif",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
}
MAX_REQUEST = 2 * 1024 * 1024
POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src blob:; font-src 'self'; connect-src 'self'; base-uri 'none'; "
    "object-src 'none'; form-action 'none'; frame-ancestors 'none'"
)


class Resources:
    def __init__(self, root):
        self.root = root
        self.assets = {}
        self.index = None

    def resolve(self, file, name):
        name = unquote(name).replace("\\", "/")
        check(":" not in name and not name.startswith("//"), "只支持 vault 内的图片")
        check(Path(name).suffix.lower() in MEDIA, "图片类型不支持")
        if name.startswith(("./", "../")):
            paths = [self.root / Path(file).parent / name]
        elif "/" in name:
            paths = [self.root / name.lstrip("/")]
            if not name.startswith("/"):
                paths.append(self.root / Path(file).parent / name)
        else:
            if self.index is None:
                index = {}
                for path in self.root.rglob("*"):
                    if path.suffix.lower() in MEDIA and path.is_file():
                        index.setdefault(path.name.casefold(), []).append(path)
                self.index = index
            paths = self.index.get(name.casefold(), [])
        candidates = set()
        for path in paths:
            actual = path.resolve()
            if actual.is_file():
                check(actual.is_relative_to(self.root), "图片路径越界")
                candidates.add(actual)
        check(candidates, "未找到图片或路径越界")
        check(
            len(candidates) == 1,
            "同名图片不唯一 " + ", ".join(str(p.relative_to(self.root)) for p in candidates),
        )
        actual = candidates.pop()
        check(actual.suffix.lower() in MEDIA, "图片类型不支持")
        key = review.digest(str(actual))
        self.assets[key] = actual
        return key

    def read(self, key):
        path = self.assets[key]
        actual = path.resolve(strict=True)
        check(actual == path and actual.is_relative_to(self.root), "图片链接已改变")
        return MEDIA[actual.suffix.lower()], actual.read_bytes()

    @lru_cache(maxsize=256)
    def render(self, file, anchor, kind, text):
        parts = parse(text, anchor, kind)
        parts["images"] = {}
        pattern = r"!\[\[([^|\]\n]+)(?:\|[^\]\n]*)?\]\]|!\[[^\]\n]*\]\((<[^>\n]+>|[^\s\n]+?)(?:\s+\"[^\"]*\")?\)"
        for match in re.finditer(pattern, text):
            name = (match[1] or match[2]).strip("<>")
            try:
                result = dict(key=self.resolve(file, name))
            except (OSError, ValueError, RuntimeError) as exc:
                result = dict(error=str(exc))
            parts["images"][unquote(name)] = result
        return parts


def view(s):
    active = review.pending(s)
    latest = s["rounds"][-1]["items"] if s["rounds"] else []
    items = {item["id"]: item for item in latest}
    data = {k: s[k] for k in ("batch", "name", "rev", "common", "commonRev", "goal")}
    data.update(
        number=len(s["rounds"]),
        pending=len(active),
        cancel=bool(latest) and all(item["state"] == "ready" for item in latest),
        cards=[],
    )
    for c in s["cards"]:
        item = items.get(c["id"], {})
        previous = c["original"]
        for v in c["versions"]:
            v["diff"] = review.changes(previous, v["text"])
            previous = v["text"]
        for v in c["candidates"]:
            v["diff"] = review.changes(review.current(c), v["text"])
        data["cards"].append(
            dict(
                c,
                state=review.status(c, active),
                changed=item.get("changed", False),
                task=item.get("state"),
            )
        )
    return data


def api(server, p):
    check(isinstance(p, dict) and p.get("batch") == server.batch, "批次错误")
    action = p["action"]
    if action not in ("view", "scope", "render"):
        check(isinstance(p.get("op"), str) and p["op"], "缺少操作 ID")
        for k in ("text", "comment", "draft"):
            if k in p:
                check(isinstance(p[k], str), "需要文本")
        return review.mutate(server.directory, p)
    with review.transaction(server.directory) as db:
        if action == "view" and db.execute("SELECT rev FROM session").fetchone()[0] == p.get("rev"):
            return {}
        state = review.load(db)
    if action == "view":
        return view(state)
    if action == "scope":
        return review.preview_round(state, p.get("expand", False))
    c = review.card(state, p["id"])
    check(c, "未知卡片")
    # Only render text already in the session. Unsaved browser edits have
    # to be persisted as a draft before they can reference a local asset.
    text = p["text"]
    check(
        text
        in [c["original"], review.current(c)]
        + [v["text"] for v in c["versions"] + c["candidates"]],
        "请先保存并刷新此稿",
    )
    return server.resources.render(c["file"], c["anchor"], c["kind"], text)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, code, content_type, body):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", POLICY)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def valid(self, private=True):
        return self.headers.get("Host") == self.server.host and (
            not private or self.headers.get("X-Review") == self.server.token
        )

    def do_GET(self):
        if not self.valid(False):
            return self.send_error(403)
        if self.path in self.server.static:
            path = self.server.static[self.path]
            mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            if path.suffix == ".js":
                mime = "text/javascript"
            return self.send(200, mime, path.read_bytes())
        if self.path.startswith("/image/") and self.valid():
            try:
                return self.send(200, *self.server.resources.read(self.path[7:]))
            except (KeyError, ValueError, OSError, RuntimeError):
                pass
        self.send_error(404)

    def do_POST(self):
        if (
            self.path != "/api"
            or not self.valid()
            or self.headers.get("Origin") != "http://" + self.server.host
            or self.headers.get_content_type() != "application/json"
        ):
            # Drain small, already-sent bodies before closing the connection.
            length = self.headers.get("Content-Length", "0")
            if length.isdecimal() and len(length) <= 7 and int(length) <= MAX_REQUEST:
                self.rfile.read(int(length))
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_REQUEST:
                return self.send_error(413)
            result = api(self.server, json.loads(self.rfile.read(size)))
            self.send(200, "application/json", review.encode(result).encode())
        except (KeyError, ValueError, TypeError, sqlite3.Error, OSError, RecursionError) as exc:
            self.send(409, "application/json", review.encode(dict(error=str(exc))).encode())


def build_server(directory, port):
    with review.transaction(directory) as db:
        state = review.load(db)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.directory = directory
    server.host = "127.0.0.1:" + str(server.server_port)
    server.batch = state["batch"]
    server.token = review.uid()
    server.resources = Resources(Path(state["vault"]))
    server.static = {"/": WEB / "index.html"}
    names = ["app.js", "render.js", "style.css"]
    files = json.loads((WEB / "vendor-v1/manifest.json").read_text(encoding="utf-8"))["files"]
    for name in names + ["vendor-v1/" + key for key in files]:
        server.static["/" + name] = WEB / name
    return server


def serve(directory, port, emit):
    with build_server(directory, port) as server:
        emit(dict(batch=server.batch, url=f"http://{server.host}/#{server.batch}.{server.token}"))
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
