#!/usr/bin/env python3
"""Serve the blueprint, keep the latest design, and save one page screenshot."""
import json
import os
import shutil
import subprocess
import tempfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(ROOT, "project.json")
PORT = 8765
CHROME = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
    shutil.which("chromium-browser") or "",
)


def chrome():
    for path in CHROME:
        if path and os.path.exists(path):
            return path
    return ""


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def end_headers(self):
        if self.path.split("?", 1)[0] in ("/", "/index.html", "/project.json"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def read_json(self, limit):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > limit:
            self.send_error(400)
            return None
        try:
            return json.loads(self.rfile.read(length))
        except json.JSONDecodeError:
            self.send_error(400)
            return None

    def do_PUT(self):
        if self.path.split("?", 1)[0] != "/project.json":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > 2_000_000:
            self.send_error(400)
            return
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            self.send_error(400)
            return
        if not isinstance(data, dict) or not (isinstance(data.get("pages"), list) or isinstance(data.get("secs"), list)):
            self.send_error(400)
            return
        tmp = STORE + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(raw)
        os.replace(tmp, STORE)
        self.send_response(204)
        self.end_headers()

    def do_POST(self):
        if self.path.split("?", 1)[0] != "/screenshot":
            self.send_error(404)
            return
        data = self.read_json(2_000_000)
        if data is None:
            return
        html = data.get("html") if isinstance(data, dict) else None
        try:
            height = int(data.get("height") or 0)
        except (TypeError, ValueError):
            height = 0
        browser = chrome()
        if not isinstance(html, str) or not html or height < 400 or height > 20000 or not browser:
            self.send_error(400)
            return
        with tempfile.TemporaryDirectory() as folder:
            page = os.path.join(folder, "page.html")
            shot = os.path.join(folder, "page.png")
            with open(page, "w", encoding="utf-8") as fh:
                fh.write(html)
            try:
                subprocess.run(
                    [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--window-size=1280,{height}", f"--screenshot={shot}", "file://" + page],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=40,
                )
                with open(shot, "rb") as fh:
                    png = fh.read()
            except (OSError, subprocess.SubprocessError):
                self.send_error(500)
                return
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(png)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(png)

    def log_message(self, fmt, *args):
        if args and (str(args[0]).startswith("PUT") or str(args[0]).startswith("POST")):
            super().log_message(fmt, *args)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
