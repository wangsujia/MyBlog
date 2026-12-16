#!/usr/bin/env python3
"""
Local Blog Preview + Medium-Style Writing & Publishing Studio Server.
Serves:
  - /               -> Built static blog (dist/internal or dist/public)
  - /studio         -> Local Writing & Publishing Studio (New / Edit / Preview / Push)
  - /api/*          -> JSON API for local studio operations (bound to 127.0.0.1 only)
"""

from __future__ import annotations

import base64
import http.server
import json
import mimetypes
import socketserver
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, Dict

from build import CONFIG_PATH, CONTENT_DIR, ROOT_DIR, STATIC_DIR, build_target, render_markdown
from workflow import (
    create_post,
    create_translation_pair,
    delete_post,
    get_git_status,
    get_post,
    list_all_posts,
    load_config,
    publish_site,
    run_checks,
    save_post,
    save_uploaded_image,
    setup_git_repo,
)

STUDIO_DIR = STATIC_DIR / "studio"


def snapshot_mtimes() -> Dict[str, float]:
    state: Dict[str, float] = {}
    for p in (CONFIG_PATH, ROOT_DIR / "build.py"):
        if p.exists():
            state[str(p)] = p.stat().st_mtime
    for folder in (CONTENT_DIR, STATIC_DIR):
        if folder.exists():
            for f in folder.rglob("*"):
                if f.is_file() and "studio" not in f.parts:
                    state[str(f)] = f.stat().st_mtime
    return state


def watch_loop(target: str, stop_event: threading.Event) -> None:
    last = snapshot_mtimes()
    while not stop_event.is_set():
        time.sleep(0.9)
        current = snapshot_mtimes()
        if current != last:
            last = current
            try:
                cfg = load_config()
                build_target(cfg, target)
                print("[watch] Detected change -> rebuilt site.")
            except Exception as exc:
                print(f"[watch] Build error: {exc}")


class ReusableTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def make_handler(out_dir: Path):
    class StudioHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            # Keep terminal clean; print concise logs for API calls only
            if self.path.startswith("/api/"):
                print(f"[studio] {self.command} {self.path}")

        def _send_json(self, payload: Dict[str, Any], status: int = 200) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _send_file(self, file_path: Path) -> None:
            if not file_path.exists() or not file_path.is_file():
                self.send_error(404, "Not Found")
                return
            mime, _ = mimetypes.guess_type(str(file_path))
            data = file_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8" if (mime or "").startswith("text/") else (mime or "application/octet-stream"))
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = urllib.parse.unquote(parsed.path)
            qs = urllib.parse.parse_qs(parsed.query)

            # Studio Entry
            if path in ("/studio", "/studio/"):
                return self._send_file(STUDIO_DIR / "studio.html")

            # Studio static assets
            if path.startswith("/static/studio/"):
                rel = path.removeprefix("/static/studio/")
                target = (STUDIO_DIR / rel).resolve()
                if str(target).startswith(str(STUDIO_DIR.resolve())):
                    return self._send_file(target)
                return self.send_error(403)

            # API GET endpoints
            try:
                if path == "/api/posts":
                    return self._send_json({"posts": list_all_posts(include_body=False)})
                if path == "/api/post":
                    fname = (qs.get("file") or [""])[0]
                    return self._send_json(get_post(fname))
                if path == "/api/status":
                    posts = list_all_posts(include_body=False)
                    stats = {
                        "total": len(posts),
                        "published_public": sum(1 for p in posts if not p["draft"] and p["visibility"] == "public"),
                        "published_internal": sum(1 for p in posts if not p["draft"] and p["visibility"] == "internal"),
                        "drafts": sum(1 for p in posts if p["draft"]),
                    }
                    return self._send_json({"git": get_git_status(), "stats": stats})
            except Exception as exc:
                return self._send_json({"error": str(exc)}, status=400)

            # Static built blog files
            rel_path = path.lstrip("/")
            if not rel_path or rel_path.endswith("/"):
                rel_path += "index.html"
            candidate = (out_dir / rel_path).resolve()
            if not str(candidate).startswith(str(out_dir.resolve())):
                return self.send_error(403)
            if candidate.is_dir():
                candidate = candidate / "index.html"
            return self._send_file(candidate)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json_body()
                if path == "/api/posts":
                    rec = create_post(
                        title=body.get("title", ""),
                        subtitle=body.get("subtitle", ""),
                        slug=body.get("slug", ""),
                        date=body.get("date", ""),
                        lang=body.get("lang", "zh"),
                        visibility=body.get("visibility", "public"),
                        tags=body.get("tags") or ["Engineering"],
                        translation_key=body.get("translation_key", ""),
                        draft=bool(body.get("draft", True)),
                    )
                    return self._send_json(rec, status=201)

                if path == "/api/preview":
                    html_out, _ = render_markdown(body.get("markdown", ""))
                    return self._send_json({"html": html_out})

                if path == "/api/upload-image":
                    data_b64 = body.get("data_base64", "")
                    fname = body.get("filename", "image.png")
                    info = save_uploaded_image(fname, base64.b64decode(data_b64))
                    return self._send_json(info, status=201)

                if path == "/api/pair-translation":
                    pair = create_translation_pair(body.get("filename", ""))
                    return self._send_json(pair, status=201)

                if path == "/api/check":
                    return self._send_json(run_checks(build_first=True))

                if path == "/api/bind-remote":
                    url = str(body.get("url", "")).strip()
                    logs = setup_git_repo(remote_url=url)
                    return self._send_json({"ok": True, "logs": logs})

                if path == "/api/publish":
                    res = publish_site(
                        target=body.get("target", "all"),
                        message=body.get("message", ""),
                        dry_run=bool(body.get("dry_run", False)),
                    )
                    return self._send_json(res)

                if path == "/api/shutdown":
                    self._send_json({"ok": True, "message": "Studio server shutting down."})
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                    return

                return self._send_json({"error": f"Unknown API endpoint: {path}"}, status=404)
            except Exception as exc:
                return self._send_json({"error": str(exc)}, status=400)

        def do_PUT(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/api/post":
                return self._send_json({"error": "Not found"}, status=404)
            try:
                body = self._read_json_body()
                saved = save_post(body.get("filename", ""), body.get("meta") or {}, body.get("body_md", ""))
                return self._send_json(saved)
            except Exception as exc:
                return self._send_json({"error": str(exc)}, status=400)

        def do_DELETE(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            if parsed.path != "/api/post":
                return self._send_json({"error": "Not found"}, status=404)
            try:
                fname = (qs.get("file") or [""])[0]
                delete_post(fname)
                return self._send_json({"ok": True})
            except Exception as exc:
                return self._send_json({"error": str(exc)}, status=400)

    return StudioHandler


def run_studio_server(target: str = "internal", host: str = "127.0.0.1", port: int = 8000) -> None:
    cfg = load_config()
    out_dir = build_target(cfg, target)
    # Also ensure the sibling target is built
    other = "public" if target == "internal" else "internal"
    build_target(cfg, other)

    stop_event = threading.Event()
    watcher = threading.Thread(target=watch_loop, args=(target, stop_event), daemon=True)
    watcher.start()

    handler = make_handler(out_dir)
    with ReusableTCPServer((host, port), handler) as httpd:
        print("=" * 64)
        print(f"  Ink & Systems 本地预览 + 写作发布工作台已启动")
        print(f"  博客预览 ({target}): http://{host}:{port}/")
        print(f"  写作工作台 (Studio): http://{host}:{port}/studio")
        print("  按 Ctrl+C 停止服务")
        print("=" * 64)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n[studio] 已停止服务。")
        finally:
            stop_event.set()
