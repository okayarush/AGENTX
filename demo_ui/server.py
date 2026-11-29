"""Standalone HTTP server for the AgentX Anticipatory Commerce Visual Demo.

Run from the repository root or inside ``demo_ui/``:
    python demo_ui/server.py
    python demo_ui/server.py --port 8765 --open
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

DEMO_DIR = Path(__file__).resolve().parent
if str(DEMO_DIR) not in sys.path:
    sys.path.insert(0, str(DEMO_DIR))

from telemetry import (  # noqa: E402
    SessionStore,
    compute_scoreboard_summary,
    load_catalogue_topology,
    load_scenarios,
)


class DemoAppState:
    """Holds cached bootstrap data and live streaming agent sessions."""

    def __init__(self) -> None:
        self.topology, self.catalogue_by_id = load_catalogue_topology()
        self.scoreboard = compute_scoreboard_summary()
        self.scenarios = load_scenarios()
        self.sessions = SessionStore(self.catalogue_by_id)


def make_handler(app_state: DemoAppState):
    """Build a request handler bound to ``app_state``."""

    class DemoHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Keep terminal output crisp while running demos.
            return

        def _send_json(self, status: int, payload: Any) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _send_bytes(self, status: int, content_type: str, raw: bytes, extra_headers: dict[str, str] | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length <= 0:
                return {}
            body = self.rfile.read(length).decode("utf-8")
            return json.loads(body) if body.strip() else {}

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/health":
                self._send_json(HTTPStatus.OK, {"ok": True})
                return

            if path == "/api/bootstrap":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "scoreboard": app_state.scoreboard,
                        "heroes": app_state.scenarios["heroes"],
                        "groups": app_state.scenarios["groups"],
                    },
                )
                return

            if path == "/api/catalogue":
                self._send_json(HTTPStatus.OK, app_state.topology)
                return

            if path == "/api/session/log":
                qs = parse_qs(parsed.query)
                sid = (qs.get("session_id") or [""])[0]
                sess = app_state.sessions.get(sid)
                if not sess:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "session not found"})
                    return
                ndjson = "\n".join(
                    json.dumps(row, ensure_ascii=False) for row in sess.trace_log
                ) + "\n"
                self._send_bytes(
                    HTTPStatus.OK,
                    "application/x-ndjson; charset=utf-8",
                    ndjson.encode("utf-8"),
                    {"Content-Disposition": f'attachment; filename="trace_{sid}.jsonl"'},
                )
                return

            # Static asset serving locked safely inside demo_ui/.
            rel = "index.html" if path == "/" else path.lstrip("/")
            file_path = (DEMO_DIR / rel).resolve()
            if DEMO_DIR not in file_path.parents and file_path != DEMO_DIR / "index.html":
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
                return
            if not file_path.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return

            mime, _ = mimetypes.guess_type(str(file_path))
            ctype = f"{mime or 'application/octet-stream'}; charset=utf-8"
            self._send_bytes(HTTPStatus.OK, ctype, file_path.read_bytes())

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json()
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid JSON"})
                return

            if path == "/api/session/start":
                req_id = str(body.get("request_id") or "custom-0001")
                max_wasted = int(body.get("max_wasted_searches", 2))
                target_id = body.get("target_id")
                sess = app_state.sessions.create(
                    request_id=req_id,
                    max_wasted_searches=max_wasted,
                    target_id=target_id,
                )
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "session_id": sess.session_id,
                        "request_id": sess.request_id,
                        "max_wasted_searches": sess.max_wasted_searches,
                        "max_total_searches": 1 + sess.max_wasted_searches,
                    },
                )
                return

            if path == "/api/session/step":
                sid = str(body.get("session_id") or "")
                sess = app_state.sessions.get(sid)
                if not sess:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "session not found"})
                    return
                word = str(body.get("word") or "")
                injected = bool(body.get("injected", False))
                result = sess.step(word, injected=injected)
                self._send_json(HTTPStatus.OK, result)
                return

            if path == "/api/session/finish":
                sid = str(body.get("session_id") or "")
                sess = app_state.sessions.get(sid)
                if not sess:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "session not found"})
                    return
                full_words = body.get("words")
                target_id = body.get("target_id")
                mutated = bool(body.get("mutated", False))
                result = sess.finish(
                    full_words=full_words,
                    target_id=target_id,
                    mutated=mutated,
                )
                self._send_json(HTTPStatus.OK, result)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "unknown endpoint"})

    return DemoHandler


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Launch the AgentX Anticipatory Commerce Forensic Radar Demo."
    )
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="Open the demo in a browser.")
    args = ap.parse_args()

    print("Loading 1,074-SKU topology, dev.jsonl scoreboard, and trap suites...")
    app_state = DemoAppState()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(app_state))
    url = f"http://{args.host}:{args.port}"
    print(f"AgentX PS1 Forensic Radar running at {url}  (100% local tools.search())")
    print("Press Ctrl+C to stop.")

    if args.open:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down demo server.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
