"""Serve only the two replay files, viewer and pinned libraries on loopback."""

import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shutil import copyfileobj
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web/compare"
DATA = ROOT / "results/compare"
VENDOR = WEB / "node_modules"
FILES = {
    "/": WEB / "index.html",
    "/compare.js": WEB / "compare.js",
    "/compare.css": WEB / "compare.css",
    "/scene.js": WEB / "scene.js",
    "/shapes.js": WEB / "shapes.js",
    "/chart.js": WEB / "chart.js",
    "/data/compare.json": DATA / "compare.json",
    "/data/model.mjb": DATA / "model.mjb",
    "/vendor/mujoco.js": VENDOR / "@mujoco/mujoco/mujoco.js",
    "/vendor/mujoco.wasm": VENDOR / "@mujoco/mujoco/mujoco.wasm",
    "/vendor/three.module.js": VENDOR / "three/build/three.module.js",
    "/vendor/three.core.js": VENDOR / "three/build/three.core.js",
    "/vendor/OrbitControls.js": VENDOR / "three/examples/jsm/controls/OrbitControls.js",
    "/vendor/d3.js": VENDOR / "d3/dist/d3.min.js",
    "/vendor/plot.js": VENDOR / "@observablehq/plot/dist/plot.umd.min.js",
}
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css",
    ".js": "text/javascript",
    ".json": "application/json",
    ".mjb": "application/octet-stream",
    ".wasm": "application/wasm",
}


class Replay(BaseHTTPRequestHandler):
    def do_GET(self):
        route = urlsplit(self.path).path
        if route == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        path = FILES.get(route)
        if not path or not path.is_file():
            self.send_error(404)
            return
        with path.open("rb") as stream:
            self.send_response(200)
            self.send_header("Content-Type", TYPES[path.suffix])
            self.send_header("Content-Length", str(path.stat().st_size))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.end_headers()
            copyfileobj(stream, self.wfile)


if __name__ == "__main__":
    for file in FILES.values():
        if not file.is_file():
            # Name only what is needed. Running the episodes again gives them new IDs.
            command = (
                "uv run --locked python scripts/compare_episodes.py"
                if file.parent == DATA
                else "npm ci --prefix web/compare --ignore-scripts"
            )
            raise SystemExit(f"Missing {file}. Run {command} first.")
    with ThreadingHTTPServer(("127.0.0.1", 8765), Replay) as server:
        print("Open http://127.0.0.1:8765/ (Ctrl+C to stop)", flush=True)
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()
