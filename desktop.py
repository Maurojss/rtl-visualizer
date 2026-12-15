#!/usr/bin/env python3
"""Desktop / one-click launcher for the RTL Visualizer.

Starts the FastAPI backend (which also serves the built React frontend) and
opens it as a native window when ``pywebview`` is installed, or in the default
browser otherwise.

    python desktop.py                 # native window if pywebview exists, else browser
    python desktop.py --browser       # force the default browser
    python desktop.py --port 8000     # fixed port
"""

from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    bundle = Path(getattr(sys, "_MEIPASS", ROOT))
    os.environ.setdefault("RTLV_REPO_ROOT", str(bundle))
    backend_dir = bundle / "backend"
else:
    backend_dir = ROOT / "backend"

if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

import uvicorn  # noqa: E402
from app.main import app  # noqa: E402


def _free_port(host: str) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def _wait_ready(url: str, timeout: float = 20.0) -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with opener.open(url + "api/health", timeout=1) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.15)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="RTL Visualizer desktop launcher")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0, help="0 picks a free port")
    parser.add_argument(
        "--browser", action="store_true", help="open in the default browser"
    )
    args = parser.parse_args()

    port = args.port or _free_port(args.host)
    url = f"http://{args.host}:{port}/"
    config = uvicorn.Config(
        app, host=args.host, port=port, log_level="warning", access_log=False
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    if not _wait_ready(url):
        print("O backend nao respondeu a tempo.", file=sys.stderr)
        return 1

    window = None
    if not args.browser:
        try:
            import webview  # type: ignore[import-not-found]

            window = webview.create_window(
                "RTL Visualizer", url, width=1440, height=900, min_size=(960, 640)
            )
        except Exception:
            window = None

    try:
        if window is not None:
            webview.start()  # blocks until the window is closed
        else:
            if not args.browser:
                print("pywebview nao instalado; abrindo no navegador padrao.")
            print(f"RTL Visualizer: {url}")
            webbrowser.open(url)
            while thread.is_alive():
                thread.join(timeout=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
